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
from app.domains.tracking.schemas import SessionStart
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
        ]
        assert all(row.session_id in (None, session_id) for row in rows)
        assert next(row for row in rows if row.event_type == "session_started").node_id == node_id
        assert len({row.idempotency_key for row in rows if row.idempotency_key}) == 4
        assert await db.get(UserTrackingState, owner_id) is not None

    await engine.dispose()
