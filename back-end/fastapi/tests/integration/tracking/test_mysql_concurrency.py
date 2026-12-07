import asyncio
import os
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
import app.models  # noqa: F401 - register shared FK targets
from app.domains.tracking.models import UserTrackingState
from app.domains.tracking.service import _lock_user
from app.models import User


pytestmark = pytest.mark.skipif(
    os.getenv("GITHUB_ACTIONS") != "true",
    reason="Requires the MySQL 8 service provisioned by GitHub Actions",
)


@pytest.mark.asyncio
async def test_mysql8_serializes_concurrent_user_tracking_requests():
    """Two independent requests must serialize on the owning users row."""
    engine = create_async_engine(
        "mysql+asyncmy://cdis:cdis_dev_password@127.0.0.1:3306/cdis",
        pool_size=5,
    )
    user_id = str(uuid4())
    active_critical_sections = 0
    max_critical_sections = 0

    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as db:
            db.add(
                User(
                    id=user_id,
                    email=f"{user_id}@example.test",
                    name="MySQL tracking concurrency",
                    password_hash="not-used",
                )
            )
            await db.commit()

        async def request():
            nonlocal active_critical_sections, max_critical_sections
            async with factory() as db:
                async with db.begin():
                    state = await _lock_user(
                        db, user_id, datetime.now(timezone.utc)
                    )
                    active_critical_sections += 1
                    max_critical_sections = max(
                        max_critical_sections, active_critical_sections
                    )
                    revision = state.revision
                    await asyncio.sleep(0.1)
                    state.revision = revision + 1
                    active_critical_sections -= 1

        await asyncio.gather(request(), request())

        async with factory() as db:
            state_count = await db.scalar(
                select(func.count())
                .select_from(UserTrackingState)
                .where(UserTrackingState.user_id == user_id)
            )
            state = await db.get(UserTrackingState, user_id)

        assert state_count == 1
        assert state is not None
        assert state.revision == 2
        assert max_critical_sections == 1
    finally:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
        await engine.dispose()
