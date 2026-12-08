from datetime import datetime, timezone
from uuid import uuid4
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from app.database import Base
import app.models  # noqa: F401 - register shared FK targets
from app.domains.events.recorder import record_event
from app.domains.events.queries import entity_history
from app.models import User


@pytest.mark.asyncio
async def test_recorder_is_idempotent_and_entity_history_is_user_scoped():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_id, other_id = str(uuid4()), str(uuid4())
    async with factory() as db:
        db.add_all([
            User(id=owner_id, email=f"{owner_id}@example.test", name="Owner", password_hash="x"),
            User(id=other_id, email=f"{other_id}@example.test", name="Other", password_hash="x"),
        ])
        await db.flush()
        at = datetime(2026, 12, 7, 9, 30, tzinfo=timezone.utc)
        first = await record_event(db, owner_id=owner_id, event_type="node_created",
            entity_type="node", entity_id="node-1", occurred_at=at, idempotency_key="create-1")
        retry = await record_event(db, owner_id=owner_id, event_type="node_created",
            entity_type="node", entity_id="node-1", occurred_at=at, idempotency_key="create-1")
        await record_event(db, owner_id=other_id, event_type="node_created",
            entity_type="node", entity_id="node-1", occurred_at=at)
        await db.commit()
        assert retry.id == first.id
        rows = await entity_history(db, owner_id, "node", "node-1")
        assert [row["id"] for row in rows] == [first.id]
    await engine.dispose()


@pytest.mark.asyncio
async def test_domain_event_rejects_in_place_mutation():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_id = str(uuid4())
    async with factory() as db:
        db.add(User(id=owner_id, email=f"{owner_id}@example.test", name="Owner", password_hash="x"))
        await db.flush()
        row = await record_event(db, owner_id=owner_id, event_type="node_created",
            entity_type="node", entity_id="node-1", occurred_at=datetime.now(timezone.utc))
        await db.commit()
        row.metadata_json = {"rewritten": True}
        with pytest.raises(ValueError, match="append-only"):
            await db.commit()
        await db.rollback()
    await engine.dispose()


@pytest.mark.asyncio
async def test_idempotency_key_cannot_be_reused_for_a_different_event_payload():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_id = str(uuid4())
    async with factory() as db:
        db.add(User(id=owner_id, email=f"{owner_id}@example.test", name="Owner", password_hash="x"))
        await db.flush()
        at = datetime(2026, 12, 7, 9, 30, tzinfo=timezone.utc)
        await record_event(db, owner_id=owner_id, event_type="node_created",
            entity_type="node", entity_id="node-1", occurred_at=at, idempotency_key="create-1")
        with pytest.raises(ValueError, match="different event payload"):
            await record_event(db, owner_id=owner_id, event_type="node_updated",
                entity_type="node", entity_id="node-1", occurred_at=at, idempotency_key="create-1")
        await db.rollback()
    await engine.dispose()
