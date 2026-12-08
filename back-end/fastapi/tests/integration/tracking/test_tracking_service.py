from datetime import datetime, timedelta, timezone
from uuid import uuid4
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.models import MemoryNode, User
from app.domains.tracking.schemas import SessionStart, HistoricalSegment, SessionCorrection
from app.domains.tracking import service
from app.domains.tracking.models import (
    FocusGroupMembership, TrackingCorrection, TrackingSegment, TrackingSessionState,
)

@pytest.mark.asyncio
async def test_concurrent_sessions_transitions_groups_and_metrics():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = str(uuid4())
    origin = datetime(2026, 12, 7, 9, tzinfo=timezone.utc)
    async with factory() as db:
        user = User(id=user_id, email=f"{user_id}@example.test", name="Tracking",
            password_hash="unused")
        db.add(user)
        node_ids = [str(uuid4()) for _ in range(3)]
        db.add_all([
            MemoryNode(id=node_ids[0], owner_id=user_id, node_type="activity", title="Coding"),
            MemoryNode(id=node_ids[1], owner_id=user_id, node_type="subject", title="Reading"),
            MemoryNode(id=node_ids[2], owner_id=user_id, node_type="activity", title="Music"),
        ])
        await db.commit()
        group_id = await service.create_focus_group(db, user, "Concurrent work", origin)
        first = await service.start_session(db, user, SessionStart(mode="focus",
            node_id=node_ids[0], focus_group_id=group_id, title="Coding"), origin + timedelta(minutes=1))
        second = await service.start_session(db, user, SessionStart(mode="focus",
            node_id=node_ids[1], focus_group_id=group_id, title="Reading"), origin + timedelta(minutes=1))
        background = await service.start_session(db, user, SessionStart(mode="background",
            node_id=node_ids[2], title="Music", persistent_background=True), origin + timedelta(minutes=1))
        assert len((await db.scalars(select(TrackingSessionState).where(
            TrackingSessionState.owner_id == user_id,
            TrackingSessionState.status == "focus"))).all()) == 2
        await service.transition(db, user, first, "pause", at=origin + timedelta(minutes=11))
        await service.transition(db, user, second, "set-mode", "background",
            at=origin + timedelta(minutes=21))
        await service.transition(db, user, first, "resume", "focus",
            at=origin + timedelta(minutes=31))
        await service.transition(db, user, background, "complete",
            at=origin + timedelta(minutes=41))
        metrics = await service.get_metrics(db, user, origin, origin + timedelta(minutes=41))
        assert metrics["focusSeconds"] == 40 * 60
        assert metrics["backgroundSeconds"] == 60 * 60
        assert metrics["grossTrackedSeconds"] == 100 * 60
        assert metrics["uniqueElapsedSeconds"] == 40 * 60
        state = await service.get_tracking_state(db, user, origin + timedelta(minutes=42))
        assert {item["status"] for item in state["sessions"]} == {"focus", "background", "completed"}
        assert state["currentFocusGroup"]["id"] == group_id
        assert set(state["currentFocusGroup"]["sessionIds"]) == {second}
    await engine.dispose()


@pytest.mark.asyncio
async def test_historical_correction_is_append_only_and_replaces_derived_duration(recorded_domain_events):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = str(uuid4())
    origin = datetime(2026, 12, 7, 9, tzinfo=timezone.utc)
    async with factory() as db:
        user = User(id=user_id, email=f"{user_id}@example.test", name="Correction",
            password_hash="unused")
        db.add(user)
        focus_node_id, background_node_id = str(uuid4()), str(uuid4())
        db.add_all([
            MemoryNode(id=focus_node_id, owner_id=user_id, node_type="activity", title="Focus"),
            MemoryNode(id=background_node_id, owner_id=user_id, node_type="activity", title="Background"),
        ])
        await db.commit()
        session_id = await service.start_session(
            db, user, SessionStart(mode="focus", node_id=focus_node_id),
            origin, idempotency_key="start-1"
        )
        background_id = await service.start_session(
            db, user, SessionStart(mode="background", node_id=background_node_id),
            origin + timedelta(minutes=5)
        )
        await service.transition(db, user, session_id, "complete",
            at=origin + timedelta(minutes=30))
        await service.transition(db, user, background_id, "complete",
            at=origin + timedelta(minutes=20))
        before = list((await db.scalars(select(TrackingSegment).where(
            TrackingSegment.session_id == session_id))).all())
        payload = SessionCorrection(reason="Timer was left running",
            segments=[HistoricalSegment(mode="focus", started_at=origin,
                ended_at=origin + timedelta(minutes=12))])
        await service.correct_session(db, user, session_id, payload,
            origin + timedelta(hours=1))
        revised_payload = SessionCorrection(reason="Second correction",
            segments=[HistoricalSegment(mode="focus", started_at=origin,
                ended_at=origin + timedelta(minutes=8))])
        await service.correct_session(
            db, user, session_id, revised_payload, origin + timedelta(hours=1, minutes=10)
        )
        after = list((await db.scalars(select(TrackingSegment).where(
            TrackingSegment.session_id == session_id))).all())
        corrections = list((await db.scalars(select(TrackingCorrection).where(
            TrackingCorrection.session_id == session_id))).all())
        metrics = await service.get_metrics(db, user, origin, origin + timedelta(hours=1))
        recovered = await service.get_tracking_state(db, user, origin + timedelta(hours=2))
        corrected_segments = next(
            item["segments"] for item in recovered["sessions"] if item["id"] == session_id
        )
        assert len(corrected_segments) == 1
        assert corrected_segments[0]["mode"] == "focus"
        assert corrected_segments[0]["startedAt"] == origin.isoformat()
        assert corrected_segments[0]["endedAt"] == (origin + timedelta(minutes=8)).isoformat()
        assert corrected_segments[0]["id"].startswith("correction:")
        assert len(before) == len(after) == 1
        assert len(corrections) == 2
        projection = await db.get(TrackingSessionState, session_id)
        assert projection.revision == 3
        assert sum(event.event_type == "session_corrected" for event in recorded_domain_events) == 2
        assert metrics["focusSeconds"] == 8 * 60
        assert metrics["backgroundSeconds"] == 15 * 60
        assert metrics["grossTrackedSeconds"] == 23 * 60
        assert metrics["uniqueElapsedSeconds"] == 20 * 60
        assert metrics["unassignedSeconds"] == 40 * 60
        assert metrics["unassignedIntervals"] == [{
            "start": (origin + timedelta(minutes=20)).isoformat(),
            "end": (origin + timedelta(hours=1)).isoformat(),
        }]
    await engine.dispose()


@pytest.mark.asyncio
async def test_inactivity_is_a_review_signal_and_persistent_background_is_exempt():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = str(uuid4())
    origin = datetime(2026, 12, 7, 9, tzinfo=timezone.utc)
    async with factory() as db:
        user = User(id=user_id, email=f"{user_id}@example.test", name="Inactivity",
            password_hash="unused")
        db.add(user)
        await db.commit()
        user = SimpleNamespace(id=user_id)
        focus_id = await service.start_session(db, user, SessionStart(mode="focus"), origin)
        background_id = await service.start_session(db, user, SessionStart(mode="background",
            persistent_background=True), origin)
        now = origin + timedelta(hours=3)
        state = await service.get_tracking_state(db, user, now, inactivity_threshold_seconds=60)
        by_id = {item["id"]: item for item in state["sessions"]}
        assert by_id[focus_id]["inactivityReviewRecommended"] is True
        assert by_id[background_id]["inactivityReviewRecommended"] is False
        with pytest.raises(ValueError, match="threshold"):
            await service.acknowledge_inactivity_review(
                db, user, focus_id, origin + timedelta(minutes=30)
            )
        with pytest.raises(ValueError, match="exempt"):
            await service.acknowledge_inactivity_review(db, user, background_id, now)
        await service.acknowledge_inactivity_review(db, user, focus_id, now)
        state = await service.get_tracking_state(db, user, now, inactivity_threshold_seconds=60)
        by_id = {item["id"]: item for item in state["sessions"]}
        assert by_id[focus_id]["inactivityReviewRecommended"] is False
    await engine.dispose()


@pytest.mark.asyncio
async def test_start_and_focus_group_creation_are_idempotent():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = str(uuid4())
    origin = datetime(2026, 12, 7, 9, tzinfo=timezone.utc)
    async with factory() as db:
        user = User(id=user_id, email=f"{user_id}@example.test", name="Idempotency",
            password_hash="unused")
        db.add(user)
        await db.commit()
        group_one = await service.create_focus_group(db, user, "Group", origin,
            idempotency_key="group-create")
        group_two = await service.create_focus_group(db, user, "Group", origin,
            idempotency_key="group-create")
        assert group_one == group_two
        payload = SessionStart(mode="focus", focus_group_id=group_one)
        first = await service.start_session(db, user, payload, origin,
            idempotency_key="session-start")
        second = await service.start_session(db, user, payload, origin,
            idempotency_key="session-start")
        assert first == second
        assert len((await db.scalars(select(TrackingSegment).where(
            TrackingSegment.session_id == first))).all()) == 1
    await engine.dispose()



@pytest.mark.asyncio
async def test_focus_group_membership_add_remove_close_and_event_audit(recorded_domain_events):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = str(uuid4())
    origin = datetime(2026, 12, 7, 9, tzinfo=timezone.utc)
    async with factory() as db:
        user = User(id=user_id, email=f"{user_id}@example.test", name="Groups",
            password_hash="unused")
        node_id = str(uuid4())
        db.add_all([
            user,
            MemoryNode(id=node_id, owner_id=user_id, node_type="activity", title="Work"),
        ])
        await db.commit()
        user = SimpleNamespace(id=user_id)
        group_id = await service.create_focus_group(db, user, "Group", origin)
        other_group_id = await service.create_focus_group(db, user, "Other group", origin)
        session_id = await service.start_session(
            db, user, SessionStart(mode="focus", node_id=node_id), origin
        )

        await service.change_group_membership(
            db, user, group_id, [session_id], True, origin,
            idempotency_key="member-add-once",
        )
        await service.change_group_membership(
            db, user, group_id, [session_id], True, origin,
            idempotency_key="member-add-once",
        )
        await service.change_group_membership(db, user, group_id, [session_id], True, origin)
        with pytest.raises(ValueError, match="different focus group"):
            await service.change_group_membership(
                db, user, other_group_id, [session_id], True, origin
            )
        with pytest.raises(ValueError, match="different focus group"):
            await service.change_group_membership(
                db, user, other_group_id, [session_id], False, origin
            )
        active = list((await db.scalars(select(FocusGroupMembership).where(
            FocusGroupMembership.session_id == session_id,
            FocusGroupMembership.left_at.is_(None),
        ))).all())
        assert len(active) == 1

        await service.change_group_membership(
            db, user, group_id, [session_id], False, origin + timedelta(minutes=1),
            idempotency_key="member-remove-once",
        )
        removed = list((await db.scalars(select(FocusGroupMembership).where(
            FocusGroupMembership.session_id == session_id,
        ).order_by(FocusGroupMembership.joined_at))).all())
        assert removed[0].left_at == origin + timedelta(minutes=1)

        with pytest.raises(ValueError, match="overlap the previous membership"):
            await service.change_group_membership(
                db, user, group_id, [session_id], True, origin + timedelta(seconds=30)
            )
        await service.change_group_membership(
            db, user, group_id, [session_id], True, origin + timedelta(minutes=2),
            idempotency_key="member-readd-once",
        )
        await service.close_focus_group(
            db, user, group_id, origin + timedelta(minutes=3),
            idempotency_key="group-close-once",
        )
        await service.close_focus_group(
            db, user, group_id, origin + timedelta(minutes=4),
            idempotency_key="group-close-once",
        )
        projection = await db.get(TrackingSessionState, session_id)
        all_memberships = list((await db.scalars(select(FocusGroupMembership).where(
            FocusGroupMembership.session_id == session_id,
        ))).all())
        assert projection.focus_group_id is None
        assert len(all_memberships) == 2
        assert all(item.left_at is not None for item in all_memberships)
        event_types = [event.event_type for event in recorded_domain_events]
        assert event_types.count("focus_group_members_added") == 2
        assert event_types.count("focus_group_members_removed") == 1
        assert "focus_group_closed" in event_types
    await engine.dispose()


@pytest.mark.asyncio
async def test_node_unassigned_session_time_is_derived_as_gap_not_assigned_timer():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = str(uuid4())
    origin = datetime(2026, 12, 7, 9, tzinfo=timezone.utc)
    async with factory() as db:
        user = User(id=user_id, email=f"{user_id}@example.test", name="Unassigned",
            password_hash="unused")
        node_id = str(uuid4())
        db.add_all([
            user,
            MemoryNode(id=node_id, owner_id=user_id, node_type="activity", title="Assigned"),
        ])
        await db.commit()
        await service.start_session(db, user, SessionStart(mode="focus", title="Unclassified"),
            origin)
        await service.start_session(db, user, SessionStart(mode="background", node_id=node_id),
            origin + timedelta(minutes=10))
        metrics = await service.get_metrics(
            db, user, origin, origin + timedelta(hours=1)
        )
        assert metrics["focusSeconds"] == 0
        assert metrics["backgroundSeconds"] == 50 * 60
        assert metrics["grossTrackedSeconds"] == 50 * 60
        assert metrics["uniqueElapsedSeconds"] == 50 * 60
        assert metrics["unassignedSeconds"] == 10 * 60
        assert metrics["unassignedIntervals"] == [{
            "start": origin.isoformat(),
            "end": (origin + timedelta(minutes=10)).isoformat(),
        }]
    await engine.dispose()


@pytest.mark.asyncio
async def test_inactivity_review_resets_after_state_transition_and_invalid_actions_are_atomic():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = str(uuid4())
    origin = datetime(2026, 12, 7, 9, tzinfo=timezone.utc)
    async with factory() as db:
        user = User(id=user_id, email=f"{user_id}@example.test", name="Safeguards",
            password_hash="unused")
        db.add(user)
        await db.commit()
        user = SimpleNamespace(id=user_id)
        session_id = await service.start_session(
            db, user, SessionStart(mode="focus"), origin
        )
        review_at = origin + timedelta(hours=3)
        state = await service.get_tracking_state(
            db, user, review_at, inactivity_threshold_seconds=60
        )
        assert state["sessions"][0]["inactivityReviewRecommended"] is True
        await service.acknowledge_inactivity_review(
            db, user, session_id, review_at, idempotency_key="review-once"
        )
        await service.acknowledge_inactivity_review(
            db, user, session_id, review_at + timedelta(seconds=1),
            idempotency_key="review-once",
        )
        await service.transition(
            db, user, session_id, "pause", at=review_at + timedelta(minutes=1)
        )
        with pytest.raises(ValueError):
            await service.transition(
                db, user, session_id, "pause", at=review_at + timedelta(minutes=2)
            )
        await service.transition(
            db, user, session_id, "resume", "focus",
            at=review_at + timedelta(minutes=3)
        )
        state = await service.get_tracking_state(
            db, user, review_at + timedelta(minutes=5), inactivity_threshold_seconds=60
        )
        assert state["sessions"][0]["inactivityReviewRecommended"] is True
        segments = list((await db.scalars(select(TrackingSegment).where(
            TrackingSegment.session_id == session_id
        ).order_by(TrackingSegment.started_at))).all())
        assert len(segments) == 2
        assert segments[0].ended_at.replace(tzinfo=timezone.utc) == review_at + timedelta(minutes=1)
        assert segments[1].ended_at is None
    await engine.dispose()



@pytest.mark.asyncio
async def test_canonical_event_lifecycle_and_idempotency_key_scope(recorded_domain_events):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = str(uuid4())
    origin = datetime(2026, 12, 7, 9, tzinfo=timezone.utc)
    async with factory() as db:
        user = User(id=user_id, email=f"{user_id}@example.test", name="Events",
            password_hash="unused")
        db.add(user)
        await db.commit()
        user = SimpleNamespace(id=user_id)
        payload = SessionStart(mode="focus")
        session_id = await service.start_session(
            db, user, payload, origin, idempotency_key="start-once"
        )
        assert await service.start_session(
            db, user, payload, origin, idempotency_key="start-once"
        ) == session_id
        await service.transition(
            db, user, session_id, "pause", at=origin + timedelta(minutes=10),
            idempotency_key="pause-once",
        )
        # A retry with the same key and operation is a no-op, not a second event.
        await service.transition(
            db, user, session_id, "pause", at=origin + timedelta(minutes=11),
            idempotency_key="pause-once",
        )
        with pytest.raises(ValueError, match="Idempotency key"):
            await service.transition(
                db, user, session_id, "resume", "focus",
                at=origin + timedelta(minutes=12), idempotency_key="pause-once",
            )
        await service.transition(
            db, user, session_id, "resume", "focus",
            at=origin + timedelta(minutes=12), idempotency_key="resume-once",
        )
        await service.transition(
            db, user, session_id, "set-mode", "background",
            at=origin + timedelta(minutes=15), idempotency_key="mode-once",
        )
        await service.transition(
            db, user, session_id, "stop",
            at=origin + timedelta(minutes=20), idempotency_key="stop-once",
        )
        assert [event.event_type for event in recorded_domain_events] == [
            "session_started",
            "session_paused",
            "session_resumed",
            "session_mode_changed",
            "session_stopped",
        ]
        projection = await db.get(TrackingSessionState, session_id)
        assert projection.status == "completed"
    await engine.dispose()



@pytest.mark.asyncio
async def test_historical_correction_rejects_overlaps_within_one_session(recorded_domain_events):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = str(uuid4())
    origin = datetime(2026, 12, 7, 9, tzinfo=timezone.utc)
    async with factory() as db:
        user = User(id=user_id, email=f"{user_id}@example.test", name="Invalid correction",
            password_hash="unused")
        db.add(user)
        await db.commit()
        session_id = await service.start_session(
            db, user, SessionStart(mode="focus"), origin
        )
        await service.transition(
            db, user, session_id, "complete", at=origin + timedelta(minutes=30)
        )
        invalid = SessionCorrection(
            reason="Overlapping correction intervals",
            segments=[
                HistoricalSegment(
                    mode="focus", started_at=origin,
                    ended_at=origin + timedelta(minutes=20),
                ),
                HistoricalSegment(
                    mode="background",
                    started_at=origin + timedelta(minutes=15),
                    ended_at=origin + timedelta(minutes=25),
                ),
            ],
        )
        with pytest.raises(ValueError, match="non-overlapping"):
            await service.correct_session(
                db, user, session_id, invalid, origin + timedelta(hours=1)
            )
        assert await db.scalar(select(TrackingCorrection.id).where(
            TrackingCorrection.session_id == session_id
        )) is None
        projection = await db.get(TrackingSessionState, session_id)
        assert projection.status == "completed"
        assert sum(event.event_type == "session_corrected" for event in recorded_domain_events) == 0
    await engine.dispose()



@pytest.mark.asyncio
async def test_open_segments_are_capped_at_one_server_as_of_time():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id, node_id = str(uuid4()), str(uuid4())
    started_at = service.now_utc() - timedelta(minutes=30)
    async with factory() as db:
        user = User(id=user_id, email=f"{user_id}@example.test", name="As of",
            password_hash="unused")
        db.add_all([
            user,
            MemoryNode(id=node_id, owner_id=user_id, node_type="activity", title="Open work"),
        ])
        await db.commit()
        await service.start_session(
            db, user, SessionStart(mode="focus", node_id=node_id), started_at
        )
        metrics = await service.get_metrics(
            db, user, started_at, started_at + timedelta(hours=1)
        )
        assert 29 * 60 <= metrics["focusSeconds"] < 40 * 60
        assert metrics["uniqueElapsedSeconds"] == metrics["focusSeconds"]
        assert metrics["asOf"]
    await engine.dispose()



@pytest.mark.asyncio
async def test_persistent_background_exemption_ends_when_session_enters_focus():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = str(uuid4())
    origin = datetime(2026, 12, 7, 9, tzinfo=timezone.utc)
    async with factory() as db:
        user = User(id=user_id, email=f"{user_id}@example.test", name="Persistent",
            password_hash="unused")
        db.add(user)
        await db.commit()
        session_id = await service.start_session(
            db, user,
            SessionStart(mode="background", persistent_background=True),
            origin,
        )
        state = await service.get_tracking_state(
            db, user, origin + timedelta(hours=2), inactivity_threshold_seconds=60
        )
        assert state["sessions"][0]["inactivityReviewRecommended"] is False
        await service.transition(
            db, user, session_id, "set-mode", "focus",
            at=origin + timedelta(hours=2),
        )
        state = await service.get_tracking_state(
            db, user, origin + timedelta(hours=2, minutes=2),
            inactivity_threshold_seconds=60,
        )
        assert state["sessions"][0]["inactivityReviewRecommended"] is True
    await engine.dispose()
