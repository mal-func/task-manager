from contextlib import asynccontextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import MemoryNode, MemorySession, User
from .engine import ACTIVE_MODES, duration_metrics, unassigned_intervals, validate_transition, utc
from .models import (
    FocusGroup, FocusGroupMembership, TrackingCorrection,
    TrackingSegment, TrackingSessionState, UserTrackingState,
)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


@asynccontextmanager
async def _transaction(db: AsyncSession):
    """Commit the request-scoped transaction, including auth dependency reads."""
    try:
        yield
        await db.commit()
    except Exception:
        await db.rollback()
        raise


async def _lock_user(db: AsyncSession, user_id: str, now: datetime) -> UserTrackingState:
    # Lock before initialization to serialize first-use and all subsequent transitions.
    await db.scalar(select(User.id).where(User.id == user_id).with_for_update())
    # Use a locking/current read before deciding whether the state row exists.
    # A request may already have established a REPEATABLE READ snapshot while loading
    # its authenticated User; a plain db.get() here could then miss another request's
    # committed initialization and attempt a duplicate insert.
    state = await db.scalar(
        select(UserTrackingState)
        .where(UserTrackingState.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if state is None:
        state = UserTrackingState(user_id=user_id, tracking_started_at=None, revision=0)
        db.add(state)
        await db.flush()
    return state


async def _existing_event(db, owner_id, idempotency_key):
    if not idempotency_key:
        return None
    from app.domains.events.repository import get_by_idempotency_key

    prior = await get_by_idempotency_key(db, owner_id, idempotency_key)
    if prior is not None:
        return prior
    # Authentication may already have established a REPEATABLE READ snapshot.
    # The repository's plain SELECT can therefore miss an event committed while
    # this request waited for the per-user lock. Use a locking/current read as the
    # fallback; it reads the same canonical domain_events store, not a local log.
    try:
        from app.domains.events.models import DomainEvent
    except ImportError:
        # Tracking's isolated tests install a recorder/repository contract stub.
        return None
    return await db.scalar(
        select(DomainEvent)
        .where(
            DomainEvent.owner_id == owner_id,
            DomainEvent.idempotency_key == idempotency_key,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _is_replay(prior, *, event_type, entity_type, entity_id=None, session_id=None):
    if prior is None:
        return False
    matches = (
        prior.event_type == event_type
        and prior.entity_type == entity_type
        and (entity_id is None or prior.entity_id == entity_id)
        and (session_id is None or prior.session_id == session_id)
    )
    if not matches:
        raise ValueError("Idempotency key was already used for a different operation.")
    return True


async def _event(db, owner_id, event_type, entity_id, occurred_at, session_id=None,
                 metadata=None, idempotency_key=None):
    from app.domains.events.recorder import record_event

    node_id = (metadata or {}).get("nodeId")
    if session_id and node_id is None:
        session = await db.get(MemorySession, session_id)
        node_id = session.node_id if session else None
    await record_event(
        db,
        owner_id=owner_id,
        event_type=event_type,
        entity_type="session" if session_id else "focus_group",
        entity_id=entity_id,
        occurred_at=occurred_at,
        session_id=session_id,
        node_id=node_id,
        metadata=metadata or {},
        idempotency_key=idempotency_key,
    )


async def _owned_session(db, user_id: str, session_id: str):
    row = await db.execute(select(MemorySession, TrackingSessionState).join(
        TrackingSessionState, TrackingSessionState.session_id == MemorySession.id
    ).where(MemorySession.id == session_id, MemorySession.owner_id == user_id))
    pair = row.first()
    if not pair:
        raise LookupError("Session not found.")
    return pair[0], pair[1]


async def _close_segment(db, owner_id, session_id, at, *, required=False):
    latest = await db.scalar(select(TrackingSegment).where(
        TrackingSegment.owner_id == owner_id, TrackingSegment.session_id == session_id
    ).order_by(TrackingSegment.started_at.desc()).limit(1))
    if latest and latest.ended_at and utc(at) < utc(latest.ended_at):
        raise ValueError("Transition timestamp would overlap this session history.")
    open_segments = list((await db.scalars(select(TrackingSegment).where(
        TrackingSegment.owner_id == owner_id,
        TrackingSegment.session_id == session_id,
        TrackingSegment.ended_at.is_(None),
    ).with_for_update())).all())
    if len(open_segments) > 1:
        raise ValueError("Session history contains more than one open segment.")
    if required and not open_segments:
        raise ValueError("An active session must have exactly one open segment.")
    if not required and open_segments:
        raise ValueError("A paused session cannot have an open segment.")
    if open_segments:
        segment = open_segments[0]
        if utc(at) < utc(segment.started_at):
            raise ValueError("Transition timestamp precedes the open segment.")
        segment.ended_at = at


async def _open_segment(db, owner_id, session_id, mode, at):
    existing = await db.scalar(select(TrackingSegment.id).where(
        TrackingSegment.owner_id == owner_id,
        TrackingSegment.session_id == session_id,
        TrackingSegment.ended_at.is_(None),
    ).with_for_update())
    if existing:
        raise ValueError("A session cannot have more than one open segment.")
    db.add(TrackingSegment(id=str(uuid4()), owner_id=owner_id,
        session_id=session_id, mode=mode, started_at=at))


async def start_session(db: AsyncSession, user: User, payload, at=None, idempotency_key=None):
    at = utc(at or now_utc())
    async with _transaction(db):
        state = await _lock_user(db, user.id, at)
        if payload.persistent_background and payload.mode != "background":
            raise ValueError("Persistent tracking is only valid for Background sessions.")
        if state.tracking_started_at is None:
            state.tracking_started_at = at
        prior = await _existing_event(db, user.id, idempotency_key)
        if _is_replay(
            prior, event_type="session_started", entity_type="session",
            session_id=prior.session_id if prior else None,
        ):
            return prior.session_id
        if payload.node_id:
            node = await db.scalar(select(MemoryNode).where(
                MemoryNode.id == payload.node_id, MemoryNode.owner_id == user.id))
            if node is None:
                raise LookupError("Tracking target not found.")
            title = payload.title or node.title
        else:
            title = payload.title or "Unclassified activity"
        if payload.focus_group_id:
            if payload.mode != "focus":
                raise ValueError("Only Focus sessions can start in a focus group.")
            group = await db.scalar(select(FocusGroup).where(
                FocusGroup.id == payload.focus_group_id, FocusGroup.owner_id == user.id,
                FocusGroup.ended_at.is_(None)))
            if group is None:
                raise LookupError("Focus group not found.")
            if at < utc(group.started_at):
                raise ValueError("Session cannot join a focus group before it starts.")
        session = MemorySession(
            id=str(uuid4()), owner_id=user.id, node_id=payload.node_id,
            title=title.strip(), started_at=at, ended_at=None, timer_state="completed",
            state_started_at=None, accumulated_seconds=0, break_seconds=0,
        )
        db.add(session)
        await db.flush()
        db.add(TrackingSessionState(
            session_id=session.id, owner_id=user.id, status=payload.mode,
            current_state_since=at, focus_group_id=payload.focus_group_id,
            persistent_background=payload.persistent_background,
        ))
        await _open_segment(db, user.id, session.id, payload.mode, at)
        if payload.focus_group_id:
            db.add(FocusGroupMembership(
                id=str(uuid4()), owner_id=user.id, focus_group_id=payload.focus_group_id,
                session_id=session.id, joined_at=at,
            ))
            state.current_focus_group_id = payload.focus_group_id
        await _event(db, user.id, "session_started", session.id, at, session.id,
            {
                "mode": payload.mode,
                "nodeId": payload.node_id,
                "focusGroupId": payload.focus_group_id,
            }, idempotency_key)
        state.revision += 1
    return session.id


async def transition(db: AsyncSession, user: User, session_id: str, action: str,
                     mode=None, at=None, idempotency_key=None):
    at = utc(at or now_utc())
    async with _transaction(db):
        state = await _lock_user(db, user.id, at)
        session, projection = await _owned_session(db, user.id, session_id)
        event_type = {
            "pause": "session_paused", "resume": "session_resumed",
            "set-mode": "session_mode_changed", "complete": "session_completed",
            "stop": "session_stopped",
        }.get(action)
        if event_type is None:
            raise ValueError(f"Unknown tracking action: {action}.")
        prior = await _existing_event(db, user.id, idempotency_key)
        if _is_replay(
            prior, event_type=event_type, entity_type="session",
            entity_id=session.id, session_id=session.id,
        ):
            return session.id
        next_status = validate_transition(projection.status, action, mode)
        await _close_segment(db, user.id, session.id, at, required=projection.status in ACTIVE_MODES)
        if next_status in ACTIVE_MODES:
            await _open_segment(db, user.id, session.id, next_status, at)
        previous = projection.status
        previous_focus_group_id = projection.focus_group_id
        projection.status = next_status
        projection.current_state_since = at if next_status in ACTIVE_MODES else None
        projection.inactivity_reviewed_at = None
        projection.revision += 1
        if next_status == "completed":
            session.ended_at = at
        if next_status != "focus":
            memberships = await db.scalars(select(FocusGroupMembership).where(
                FocusGroupMembership.owner_id == user.id,
                FocusGroupMembership.session_id == session.id,
                FocusGroupMembership.left_at.is_(None),
            ).with_for_update())
            for membership in memberships:
                if at < utc(membership.joined_at):
                    raise ValueError("Session cannot leave a focus group before joining it.")
                membership.left_at = at
            projection.focus_group_id = None
        await _event(db, user.id, event_type, session.id, at, session.id,
            {
                "from": previous,
                "to": next_status,
                "focusGroupId": previous_focus_group_id,
            }, idempotency_key)
        state.revision += 1
    return session.id


async def create_focus_group(db: AsyncSession, user: User, title=None, at=None, idempotency_key=None):
    at = utc(at or now_utc())
    async with _transaction(db):
        state = await _lock_user(db, user.id, at)
        prior = await _existing_event(db, user.id, idempotency_key)
        if _is_replay(
            prior, event_type="focus_group_created", entity_type="focus_group",
            entity_id=prior.entity_id if prior else None,
        ):
            return prior.entity_id
        group = FocusGroup(id=str(uuid4()), owner_id=user.id, title=title,
            started_at=at, ended_at=None)
        db.add(group)
        await _event(db, user.id, "focus_group_created", group.id, at,
            metadata={"title": title}, idempotency_key=idempotency_key)
        state.current_focus_group_id = group.id
        state.revision += 1
    return group.id


async def change_group_membership(
    db: AsyncSession, user: User, group_id: str, session_ids: list[str],
    add: bool, at=None, idempotency_key=None,
):
    at = utc(at or now_utc())
    event_type = "focus_group_members_added" if add else "focus_group_members_removed"
    async with _transaction(db):
        state = await _lock_user(db, user.id, at)
        prior = await _existing_event(db, user.id, idempotency_key)
        if _is_replay(
            prior, event_type=event_type, entity_type="focus_group", entity_id=group_id
        ):
            return
        group = await db.scalar(select(FocusGroup).where(
            FocusGroup.id == group_id, FocusGroup.owner_id == user.id,
            FocusGroup.ended_at.is_(None)).with_for_update())
        if group is None:
            raise LookupError("Focus group not found.")
        if add and at < utc(group.started_at):
            raise ValueError("Membership cannot begin before the focus group starts.")
        changed_ids = []
        for session_id in dict.fromkeys(session_ids):
            session, projection = await _owned_session(db, user.id, session_id)
            if add and at < utc(session.started_at):
                raise ValueError("Membership cannot begin before the session starts.")
            existing = await db.scalar(select(FocusGroupMembership).where(
                FocusGroupMembership.owner_id == user.id,
                FocusGroupMembership.session_id == session_id,
                FocusGroupMembership.left_at.is_(None)).with_for_update())
            latest_membership = await db.scalar(select(FocusGroupMembership).where(
                FocusGroupMembership.owner_id == user.id,
                FocusGroupMembership.session_id == session_id,
            ).order_by(FocusGroupMembership.joined_at.desc()).limit(1))
            if add and latest_membership and latest_membership.left_at:
                if at < utc(latest_membership.left_at):
                    raise ValueError("A new membership cannot overlap the previous membership.")
            if add:
                if projection.status != "focus":
                    raise ValueError("Only Focus sessions can join a focus group.")
                if existing and existing.focus_group_id != group_id:
                    raise ValueError("Session belongs to a different focus group.")
                if not existing:
                    db.add(FocusGroupMembership(id=str(uuid4()), owner_id=user.id,
                        focus_group_id=group_id, session_id=session_id, joined_at=at))
                    changed_ids.append(session_id)
                if projection.focus_group_id != group_id:
                    projection.focus_group_id = group_id
                    if session_id not in changed_ids:
                        changed_ids.append(session_id)
            else:
                if existing and existing.focus_group_id != group_id:
                    raise ValueError("Session belongs to a different focus group.")
                if existing and existing.focus_group_id == group_id:
                    if at < utc(existing.joined_at):
                        raise ValueError("Membership cannot end before it starts.")
                    existing.left_at = at
                    changed_ids.append(session_id)
                if projection.focus_group_id == group_id:
                    projection.focus_group_id = None
                    if session_id not in changed_ids:
                        changed_ids.append(session_id)
        if changed_ids or idempotency_key:
            await _event(
                db, user.id, event_type, group_id, at,
                metadata={"sessionIds": changed_ids}, idempotency_key=idempotency_key,
            )
        if changed_ids:
            state.revision += 1


async def close_focus_group(
    db: AsyncSession, user: User, group_id: str, at=None, idempotency_key=None
):
    at = utc(at or now_utc())
    async with _transaction(db):
        state = await _lock_user(db, user.id, at)
        prior = await _existing_event(db, user.id, idempotency_key)
        if _is_replay(
            prior, event_type="focus_group_closed", entity_type="focus_group",
            entity_id=group_id,
        ):
            return
        group = await db.scalar(select(FocusGroup).where(
            FocusGroup.id == group_id, FocusGroup.owner_id == user.id,
            FocusGroup.ended_at.is_(None)).with_for_update())
        if group is None:
            raise LookupError("Focus group not found.")
        if at < utc(group.started_at):
            raise ValueError("Focus group cannot close before it starts.")
        memberships = await db.scalars(select(FocusGroupMembership).where(
            FocusGroupMembership.owner_id == user.id,
            FocusGroupMembership.focus_group_id == group_id,
            FocusGroupMembership.left_at.is_(None)))
        for membership in memberships:
            if at < utc(membership.joined_at):
                raise ValueError("Focus group cannot close before an active membership starts.")
            membership.left_at = at
            projection = await db.get(TrackingSessionState, membership.session_id)
            if projection and projection.focus_group_id == group_id:
                projection.focus_group_id = None
        group.ended_at = at
        if state.current_focus_group_id == group_id:
            state.current_focus_group_id = None
        await _event(
            db, user.id, "focus_group_closed", group.id, at,
            idempotency_key=idempotency_key,
        )
        state.revision += 1


async def correct_session(db: AsyncSession, user: User, session_id: str, payload, at=None, idempotency_key=None):
    at = utc(at or now_utc())
    async with _transaction(db):
        state = await _lock_user(db, user.id, at)
        session, projection = await _owned_session(db, user.id, session_id)
        prior = await _existing_event(db, user.id, idempotency_key)
        if _is_replay(
            prior, event_type="session_corrected", entity_type="session",
            entity_id=session.id, session_id=session.id,
        ):
            return session.id
        previous_focus_group_id = projection.focus_group_id
        if projection.status in ACTIVE_MODES:
            await _close_segment(db, user.id, session.id, at, required=True)
            projection.status = "paused"
            projection.current_state_since = None
            projection.inactivity_reviewed_at = None
        projection.revision += 1
        memberships = await db.scalars(select(FocusGroupMembership).where(
            FocusGroupMembership.owner_id == user.id,
            FocusGroupMembership.session_id == session.id,
            FocusGroupMembership.left_at.is_(None)))
        for membership in memberships:
            if at < utc(membership.joined_at):
                raise ValueError("Correction cannot end membership before it starts.")
            membership.left_at = at
        projection.focus_group_id = None
        if session.ended_at and at < utc(session.ended_at):
            raise ValueError("Correction timestamp cannot precede the completed session end.")
        ordered = sorted(payload.segments, key=lambda item: utc(item.started_at))
        previous_end = None
        normalized = []
        for item in ordered:
            start, end = utc(item.started_at), utc(item.ended_at)
            if end <= start or (previous_end and start < previous_end):
                raise ValueError("Corrected segments must be positive and non-overlapping.")
            if end > at:
                raise ValueError("Corrected segments cannot extend beyond the correction timestamp.")
            normalized.append({"mode": item.mode, "startedAt": start.isoformat(),
                "endedAt": end.isoformat()})
            previous_end = end
        # Append an overlay; original segments and event history remain untouched.
        db.add(TrackingCorrection(id=str(uuid4()), owner_id=user.id,
            session_id=session.id, reason=payload.reason, segments_json=normalized,
            corrected_at=at))
        session.started_at = ordered[0].started_at
        if projection.status == "completed":
            session.ended_at = ordered[-1].ended_at
        await _event(db, user.id, "session_corrected", session.id, at, session.id,
            {
                "reason": payload.reason,
                "segments": len(ordered),
                "focusGroupId": previous_focus_group_id,
            }, idempotency_key)
        state.revision += 1


async def get_tracking_state(db: AsyncSession, user: User, at=None,
                             inactivity_threshold_seconds=3600):
    at = utc(at or now_utc())
    rows = await db.execute(select(MemorySession, TrackingSessionState).join(
        TrackingSessionState, TrackingSessionState.session_id == MemorySession.id
    ).where(MemorySession.owner_id == user.id).order_by(MemorySession.started_at.desc()))
    session_rows = list(rows)
    session_ids = [session.id for session, _projection in session_rows]
    segments_by_session = {session_id: [] for session_id in session_ids}
    if session_ids:
        stored_segments = await db.scalars(
            select(TrackingSegment)
            .where(
                TrackingSegment.owner_id == user.id,
                TrackingSegment.session_id.in_(session_ids),
            )
            .order_by(TrackingSegment.started_at, TrackingSegment.id)
        )
        for segment in stored_segments:
            segments_by_session[segment.session_id].append({
                "id": segment.id,
                "sessionId": segment.session_id,
                "mode": segment.mode,
                "startedAt": utc(segment.started_at).isoformat(),
                "endedAt": utc(segment.ended_at).isoformat() if segment.ended_at else None,
            })
        corrections = await db.scalars(
            select(TrackingCorrection)
            .where(
                TrackingCorrection.owner_id == user.id,
                TrackingCorrection.session_id.in_(session_ids),
            )
            .order_by(TrackingCorrection.corrected_at.desc(), TrackingCorrection.id.desc())
        )
        latest_corrections = {}
        for correction in corrections:
            latest_corrections.setdefault(correction.session_id, correction)
        for session_id, correction in latest_corrections.items():
            segments_by_session[session_id] = [
                {
                    "id": f"correction:{correction.id}:{index}",
                    "sessionId": session_id,
                    "mode": item["mode"],
                    "startedAt": utc(datetime.fromisoformat(item["startedAt"])).isoformat(),
                    "endedAt": utc(datetime.fromisoformat(item["endedAt"])).isoformat(),
                }
                for index, item in enumerate(correction.segments_json)
            ]
    sessions = []
    for session, projection in session_rows:
        elapsed = (max(0, int((at - utc(projection.current_state_since)).total_seconds()))
            if projection.current_state_since and projection.status in ACTIVE_MODES else 0)
        needs_review = (
            projection.status in ACTIVE_MODES
            and not (projection.status == "background" and projection.persistent_background)
            and elapsed >= inactivity_threshold_seconds
            and projection.inactivity_reviewed_at is None
        )
        sessions.append({
            "id": session.id, "nodeId": session.node_id, "title": session.title,
            "status": projection.status, "startedAt": utc(session.started_at).isoformat(),
            "endedAt": utc(session.ended_at).isoformat() if session.ended_at else None,
            "currentStateSince": utc(projection.current_state_since).isoformat()
                if projection.current_state_since else None,
            "focusGroupId": projection.focus_group_id,
            "persistentBackground": projection.persistent_background,
            "inactivityReviewRecommended": needs_review,
            "currentStateElapsedSeconds": elapsed,
            "segments": segments_by_session.get(session.id, []),
        })
    state = await db.get(UserTrackingState, user.id)
    group = await db.get(FocusGroup, state.current_focus_group_id) if state and state.current_focus_group_id else None
    current_group = None
    if group and not group.ended_at:
        current_group = {
            "id": group.id,
            "title": group.title,
            "sessionIds": [
                item["id"] for item in sessions
                if item["status"] == "focus" and item["focusGroupId"] == group.id
            ],
        }
    return {
        "serverNow": at.isoformat(),
        "currentFocusGroup": current_group,
        "sessions": sessions, "revision": state.revision if state else 0,
        "trackingStartedAt": utc(state.tracking_started_at).isoformat()
            if state and state.tracking_started_at else None,
    }


async def get_metrics(db: AsyncSession, user: User, start: datetime, end: datetime):
    start, end = utc(start), utc(end)
    if end <= start:
        raise ValueError("The end of the metrics range must follow its start.")
    # One server-side as-of boundary prevents open segments accruing future time.
    as_of = now_utc()
    effective_end = min(end, as_of)
    # Only node-assigned sessions contribute to assigned tracking duration. Sessions
    # with node_id=None remain visible as sessions, but their time is represented by
    # the derived unassigned complement, matching the actual-timeline read model.
    assigned_session_ids = select(MemorySession.id).where(
        MemorySession.owner_id == user.id, MemorySession.node_id.is_not(None)
    )
    segments = list((await db.scalars(
        select(TrackingSegment)
        .where(
            TrackingSegment.owner_id == user.id,
            TrackingSegment.session_id.in_(assigned_session_ids),
            TrackingSegment.started_at < effective_end,
            (TrackingSegment.ended_at.is_(None)) | (TrackingSegment.ended_at > start),
        )
    )).all())
    corrections = (await db.scalars(select(TrackingCorrection).where(
        TrackingCorrection.owner_id == user.id,
        TrackingCorrection.session_id.in_(assigned_session_ids),
    ).order_by(TrackingCorrection.corrected_at.desc()))).all()
    latest = {}
    for correction in corrections:
        latest.setdefault(correction.session_id, correction)
    if latest:
        segments = [item for item in segments if item.session_id not in latest]
        for correction in latest.values():
            for item in correction.segments_json:
                segments.append(SimpleNamespace(mode=item["mode"],
                    started_at=datetime.fromisoformat(item["startedAt"]),
                    ended_at=datetime.fromisoformat(item["endedAt"])))
    state = await db.get(UserTrackingState, user.id)
    boundary = state.tracking_started_at if state else None
    result = duration_metrics(segments, start, effective_end, boundary)
    result["unassignedIntervals"] = [
        {"start": left.isoformat(), "end": right.isoformat()}
        for left, right in unassigned_intervals(segments, start, effective_end, boundary)
    ]
    result["asOf"] = as_of.isoformat()
    return result

async def acknowledge_inactivity_review(
    db: AsyncSession, user: User, session_id: str, at=None, idempotency_key=None,
    inactivity_threshold_seconds=3600,
):
    at = utc(at or now_utc())
    async with _transaction(db):
        state = await _lock_user(db, user.id, at)
        _, projection = await _owned_session(db, user.id, session_id)
        prior = await _existing_event(db, user.id, idempotency_key)
        if _is_replay(
            prior, event_type="session_inactivity_reviewed", entity_type="session",
            entity_id=session_id, session_id=session_id,
        ):
            return
        if projection.status not in ACTIVE_MODES:
            raise ValueError("Only running sessions can be reviewed.")
        if projection.persistent_background and projection.status == "background":
            raise ValueError("Persistent Background sessions are exempt from inactivity review.")
        if projection.current_state_since is None:
            raise ValueError("The running session has no current-state timestamp.")
        if at < utc(projection.current_state_since):
            raise ValueError("Review timestamp cannot precede the current session state.")
        elapsed = int((at - utc(projection.current_state_since)).total_seconds())
        if elapsed < inactivity_threshold_seconds:
            raise ValueError("Session has not reached the inactivity review threshold.")
        projection.inactivity_reviewed_at = at
        projection.revision += 1
        await _event(
            db, user.id, "session_inactivity_reviewed", session_id, at, session_id,
            idempotency_key=idempotency_key,
        )
        state.revision += 1
