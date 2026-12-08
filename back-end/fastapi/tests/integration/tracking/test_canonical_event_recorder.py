"""Exercise tracking producers against the real canonical DomainEvent recorder.

This test is skipped on the standalone tracking branch until the events domain
is present on the selected base. It runs without the recorder stub once PR #9
(or its equivalent) is integrated.
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
import app.models  # noqa: F401 - register shared FK targets
from app.domains.tracking import service
from app.domains.tracking.models import UserTrackingState
from app.domains.tracking.schemas import HistoricalSegment, SessionCorrection, SessionStart, ResumeSession
from app.models import MemoryNode, User


@pytest.mark.asyncio
async def test_tracking_producers_persist_to_canonical_domain_events_table():
    pytest.importorskip("app.domains.events.models")
    from app.domains.events.models import DomainEvent
    from app.domains.events.event_types import EventType, TRACKING_EVENT_TYPES

    expected_vocabulary = {
        "session_inactivity_reviewed": EventType.SESSION_INACTIVITY_REVIEWED.value,
        "focus_group_members_added": EventType.FOCUS_GROUP_MEMBERS_ADDED.value,
        "focus_group_members_removed": EventType.FOCUS_GROUP_MEMBERS_REMOVED.value,
    }
    assert set(expected_vocabulary.values()).issubset(TRACKING_EVENT_TYPES)

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_id, node_id = str(uuid4()), str(uuid4())
    started = datetime(2026, 12, 8, 9, tzinfo=timezone.utc)

    async with factory() as db:
        user = User(id=owner_id, email=f"{owner_id}@example.test",
                    name="Canonical event integration", password_hash="unused")
        db.add_all([
            user,
            MemoryNode(id=node_id, owner_id=owner_id, node_type="activity", title="Research"),
        ])
        await db.commit()

        session_id = await service.start_session(
            db, user, SessionStart(mode="focus", node_id=node_id), started,
            idempotency_key="canonical-start",
        )
        group_id = await service.create_focus_group(
            db, user, "Research block", started + timedelta(minutes=1),
        )
        await service.change_group_membership(
            db, user, group_id, [session_id], True,
            started + timedelta(minutes=2), idempotency_key="canonical-member-add",
        )
        await service.change_group_membership(
            db, user, group_id, [session_id], False,
            started + timedelta(minutes=3), idempotency_key="canonical-member-remove",
        )
        await service.acknowledge_inactivity_review(
            db, user, session_id, started + timedelta(hours=2),
            idempotency_key="canonical-inactivity-review",
            inactivity_threshold_seconds=60,
        )
        await service.transition(
            db, user, session_id, "pause",
            at=started + timedelta(hours=2, minutes=1),
        )
        await service.transition(
            db, user, session_id, "resume", "focus",
            at=started + timedelta(hours=2, minutes=2),
        )
        await service.transition(
            db, user, session_id, "set-mode", "background",
            at=started + timedelta(hours=2, minutes=3),
        )
        await service.transition(
            db, user, session_id, "complete",
            at=started + timedelta(hours=2, minutes=4),
        )
        await service.correct_session(
            db, user, session_id,
            SessionCorrection(
                reason="Canonical recorder correction coverage",
                segments=[
                    HistoricalSegment(
                        mode="focus",
                        startedAt=started,
                        endedAt=started + timedelta(minutes=10),
                    ),
                    HistoricalSegment(
                        mode="background",
                        startedAt=started + timedelta(minutes=10),
                        endedAt=started + timedelta(minutes=20),
                    ),
                ],
            ),
            at=started + timedelta(hours=2, minutes=5),
            idempotency_key="canonical-correction",
        )
        background_session_id = await service.start_session(
            db, user, SessionStart(mode="background", title="Background lifecycle"),
            started + timedelta(hours=3),
        )
        await service.transition(
            db, user, background_session_id, "stop",
            at=started + timedelta(hours=3, minutes=1),
        )
        await service.close_focus_group(
            db, user, group_id, started + timedelta(hours=3, minutes=2),
        )

        rows = list((await db.scalars(
            select(DomainEvent)
            .where(DomainEvent.owner_id == owner_id)
            .order_by(DomainEvent.occurred_at, DomainEvent.id)
        )).all())
        event_types = [row.event_type for row in rows]
        assert event_types == [
            "session_started",
            "focus_group_created",
            "focus_group_members_added",
            "focus_group_members_removed",
            "session_inactivity_reviewed",
            "session_paused",
            "session_resumed",
            "session_mode_changed",
            "session_completed",
            "session_corrected",
            "session_started",
            "session_stopped",
            "focus_group_closed",
        ]
        assert all(row.event_type in TRACKING_EVENT_TYPES for row in rows)
        assert next(row for row in rows if row.event_type == "session_started").node_id == node_id
        assert next(row for row in rows if row.event_type == "session_corrected").metadata_json["reason"] == "Canonical recorder correction coverage"
        assert len({row.idempotency_key for row in rows if row.idempotency_key}) == 5
        assert await db.get(UserTrackingState, owner_id) is not None

    await engine.dispose()
