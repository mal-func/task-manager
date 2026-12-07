from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from app.database import Base
from app.models import User, MemorySession
from app.domains.tracking.models import (TrackingSessionState, TrackingSegment, FocusGroup,
    FocusGroupMembership, UserTrackingState, TrackingEvent)

@pytest.mark.asyncio
async def test_tracking_tables_persist_concurrent_segments_and_group_membership():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id, session_ids, group_id = str(uuid4()), [str(uuid4()), str(uuid4())], str(uuid4())
    start = datetime(2026, 12, 7, 9, tzinfo=timezone.utc)
    async with factory() as db:
        db.add(User(id=user_id, email=f"{user_id}@example.test", name="Tracking test",
            password_hash="not-used"))
        await db.flush()
        for session_id in session_ids:
            db.add(MemorySession(id=session_id, owner_id=user_id, node_id=None,
                title="Concurrent session", started_at=start, ended_at=None,
                timer_state="completed", state_started_at=None, accumulated_seconds=0,
                break_seconds=0))
            db.add(TrackingSessionState(session_id=session_id, owner_id=user_id,
                status="focus", current_state_since=start, focus_group_id=group_id))
            db.add(TrackingSegment(id=str(uuid4()), owner_id=user_id, session_id=session_id,
                mode="focus", started_at=start, ended_at=None))
        db.add(FocusGroup(id=group_id, owner_id=user_id, title="Parallel work",
            started_at=start, ended_at=None))
        db.add(UserTrackingState(user_id=user_id, tracking_started_at=start,
            current_focus_group_id=group_id, revision=2))
        for session_id in session_ids:
            db.add(FocusGroupMembership(id=str(uuid4()), owner_id=user_id,
                focus_group_id=group_id, session_id=session_id, joined_at=start))
        await db.commit()
        persisted = list((await db.scalars(
            __import__("sqlalchemy").select(TrackingSegment).where(
                TrackingSegment.owner_id == user_id))).all())
        assert len(persisted) == 2
        assert {item.session_id for item in persisted} == set(session_ids)
        assert all(item.ended_at is None for item in persisted)
    await engine.dispose()
