import asyncio
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
import app.models  # noqa: F401 - register shared FK targets
from app.domains.tracking import service
from app.domains.tracking.models import TrackingSegment, TrackingSessionState, UserTrackingState
from app.domains.tracking.schemas import SessionStart
from app.models import MemorySession, User


pytestmark = pytest.mark.skipif(
    os.getenv("GITHUB_ACTIONS") != "true",
    reason="Requires the MySQL 8 service provisioned by GitHub Actions",
)


@pytest.mark.asyncio
async def test_mysql8_serializes_concurrent_tracking_start_requests(recorded_domain_events):
    """Concurrent requests for one user serialize and initialize state exactly once."""
    engine = create_async_engine(
        "mysql+asyncmy://cdis:cdis_dev_password@127.0.0.1:3306/cdis",
        pool_size=5,
    )
    user_id = str(uuid4())
    active_critical_sections = 0
    max_critical_sections = 0
    original_lock_user = service._lock_user

    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as db:
            isolation = await db.scalar(text("SELECT @@transaction_isolation"))
            assert isolation.upper().replace("_", "-") == "REPEATABLE-READ"
            db.add(
                User(
                    id=user_id,
                    email=f"{user_id}@example.test",
                    name="MySQL tracking concurrency",
                    password_hash="not-used",
                )
            )
            await db.commit()

        async def observed_lock_user(db, owner_id, now):
            nonlocal active_critical_sections, max_critical_sections
            state = await original_lock_user(db, owner_id, now)
            active_critical_sections += 1
            max_critical_sections = max(
                max_critical_sections, active_critical_sections
            )
            try:
                # Hold the transaction after acquiring the user lock so the second
                # request must contend with it rather than running sequentially by luck.
                await asyncio.sleep(0.1)
            finally:
                active_critical_sections -= 1
            return state

        service._lock_user = observed_lock_user
        user = SimpleNamespace(id=user_id)

        async def request(title, read_existing_state=False, idempotency_key=None):
            async with factory() as db:
                # Match get_current_user: authentication performs a normal read
                # before the tracking service takes its user-level row lock.
                await db.get(User, user_id)
                if read_existing_state:
                    # Also exercise a stale identity-map copy under REPEATABLE READ.
                    await db.get(UserTrackingState, user_id)
                return await service.start_session(
                    db,
                    user,
                    SessionStart(mode="focus", title=title),
                    datetime.now(timezone.utc),
                    idempotency_key=idempotency_key,
                )

        first_sessions = await asyncio.gather(
            request("Concurrent request A"),
            request("Concurrent request B"),
        )
        second_sessions = await asyncio.gather(
            request("Concurrent request C", read_existing_state=True),
            request("Concurrent request D", read_existing_state=True),
        )
        session_ids = first_sessions + second_sessions
        duplicate_ids = await asyncio.gather(
            request("Same idempotent request A", idempotency_key="same-start"),
            request("Same idempotent request B", idempotency_key="same-start"),
        )
        assert duplicate_ids[0] == duplicate_ids[1]

        async def pause_same_session():
            async with factory() as db:
                await db.get(User, user_id)
                return await service.transition(
                    db, user, duplicate_ids[0], "pause",
                    at=datetime.now(timezone.utc) + timedelta(minutes=1),
                    idempotency_key="same-pause",
                )

        await asyncio.gather(pause_same_session(), pause_same_session())

        async with factory() as db:
            state_count = await db.scalar(
                select(func.count())
                .select_from(UserTrackingState)
                .where(UserTrackingState.user_id == user_id)
            )
            session_count = await db.scalar(
                select(func.count())
                .select_from(MemorySession)
                .where(MemorySession.owner_id == user_id)
            )
            projection_count = await db.scalar(
                select(func.count())
                .select_from(TrackingSessionState)
                .where(TrackingSessionState.owner_id == user_id)
            )
            state = await db.get(UserTrackingState, user_id)
            paused_projection = await db.get(TrackingSessionState, duplicate_ids[0])
            paused_segments = list((await db.scalars(
                select(TrackingSegment).where(
                    TrackingSegment.session_id == duplicate_ids[0]
                )
            )).all())

        assert len(set(session_ids)) == 4
        assert state_count == 1
        assert session_count == 5
        assert projection_count == 5
        assert state is not None
        assert state.revision == 6
        assert paused_projection is not None
        assert paused_projection.status == "paused"
        assert len(paused_segments) == 1
        assert paused_segments[0].ended_at is not None
        assert sum(event.event_type == "session_started" for event in recorded_domain_events) == 5
        assert sum(event.event_type == "session_paused" for event in recorded_domain_events) == 1
        assert max_critical_sections == 1
    finally:
        service._lock_user = original_lock_user
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
        await engine.dispose()
