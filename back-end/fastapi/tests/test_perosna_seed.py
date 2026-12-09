from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.domains.events.models import DomainEvent  # noqa: F401
from app.domains.planning.models import PlanningSchedule
from app.domains.recurrence.models import RecurrenceRule
from app.domains.timeline.actual_timeline import reconstruct_actual_timeline
from app.domains.tracking.models import TrackingSegment
from app.models import MemoryNode, MemoryRelationship, MemorySession, User
from app.seed import seed_perosna_workspace


@pytest.mark.asyncio
async def test_perosna_demo_seed_is_complete_and_idempotent():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    @event.listens_for(engine.sync_engine, "connect")
    def enable_foreign_keys(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as db:
            user = User(
                id="demo-user",
                email="demo@example.test",
                name="PerOSna Demo",
                password_hash="not-used",
            )
            db.add(user)
            await db.commit()

            await seed_perosna_workspace(db, user)
            await db.commit()
            await seed_perosna_workspace(db, user)
            await db.commit()

            count = lambda model: db.scalar(
                select(func.count()).select_from(model).where(model.owner_id == user.id)
            )
            assert await count(MemoryNode) == 18
            assert await count(MemoryRelationship) == 15
            assert await count(MemorySession) == 3
            assert await count(TrackingSegment) == 3
            assert await count(PlanningSchedule) == 3
            assert await count(RecurrenceRule) == 1
            assert await count(DomainEvent) == 24

            nodes = list(await db.scalars(
                select(MemoryNode).where(MemoryNode.owner_id == user.id)
            ))
            assert {node.node_type for node in nodes} == {"life_area", "activity", "task"}
            assert all(node.properties.get("demo") is True for node in nodes)

            timeline = await reconstruct_actual_timeline(
                db,
                user.id,
                datetime.now(timezone.utc) - timedelta(days=30),
                datetime.now(timezone.utc),
                timezone_name="Asia/Kolkata",
            )
            assert len(timeline["intervals"]) == 3
            assert len(timeline["events"]) == 24
    finally:
        await engine.dispose()
