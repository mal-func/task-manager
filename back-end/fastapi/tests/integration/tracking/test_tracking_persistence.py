from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from app.database import Base
from app.models import MemoryNode, User, MemorySession
from app.domains.tracking.schemas import SessionStart
from app.domains.tracking import service
from app.domains.tracking.models import (TrackingSessionState, TrackingSegment, FocusGroup,
    FocusGroupMembership, UserTrackingState)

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
            select(TrackingSegment).where(
                TrackingSegment.owner_id == user_id))).all())
        assert len(persisted) == 2
        assert {item.session_id for item in persisted} == set(session_ids)
        assert all(item.ended_at is None for item in persisted)
    await engine.dispose()



@pytest.mark.asyncio
async def test_active_tracking_recovers_after_engine_and_session_restart(tmp_path):
    database_path = tmp_path / "tracking-restart.db"
    database_url = f"sqlite+aiosqlite:///{database_path}"
    user_id, node_id = str(uuid4()), str(uuid4())
    started_at = datetime(2026, 12, 7, 9, tzinfo=timezone.utc)

    first_engine = create_async_engine(database_url)
    async with first_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    first_factory = async_sessionmaker(first_engine, expire_on_commit=False)
    async with first_factory() as db:
        user = User(id=user_id, email=f"{user_id}@example.test", name="Restart",
            password_hash="not-used")
        db.add_all([
            user,
            MemoryNode(id=node_id, owner_id=user_id, node_type="activity", title="Persisted work"),
        ])
        await db.commit()
        session_id = await service.start_session(
            db, user, SessionStart(mode="focus", node_id=node_id), started_at
        )
    await first_engine.dispose()

    # A fresh engine and identity map simulate a process restart.
    second_engine = create_async_engine(database_url)
    second_factory = async_sessionmaker(second_engine, expire_on_commit=False)
    async with second_factory() as db:
        recovered_user = await db.get(User, user_id)
        state = await service.get_tracking_state(
            db, recovered_user, started_at + timedelta(minutes=25)
        )
        metrics = await service.get_metrics(
            db, recovered_user, started_at, started_at + timedelta(minutes=25)
        )
        assert state["sessions"][0]["id"] == session_id
        assert state["sessions"][0]["status"] == "focus"
        assert state["sessions"][0]["currentStateElapsedSeconds"] == 25 * 60
        assert state["serverNow"] == (started_at + timedelta(minutes=25)).isoformat()
        assert state["sessions"][0]["segments"] == [{
            "id": state["sessions"][0]["segments"][0]["id"],
            "sessionId": session_id,
            "mode": "focus",
            "startedAt": started_at.isoformat(),
            "endedAt": None,
        }]
        assert metrics["focusSeconds"] == 25 * 60
        assert metrics["grossTrackedSeconds"] == 25 * 60
        assert metrics["uniqueElapsedSeconds"] == 25 * 60
    await second_engine.dispose()
