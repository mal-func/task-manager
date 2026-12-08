"""Legacy Memory APIs must not expose or mutate tracking-owned sessions."""
import json
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
import app.models  # noqa: F401 - register shared FK targets
from app.models import MemoryNode, MemorySession, User
from app.routers import memory
from app.domains.tracking.models import TrackingSessionState
from app.schemas import MemorySessionUpdate


def payload(response):
    return json.loads(response.body.decode("utf-8"))["data"]


@pytest.mark.asyncio
async def test_legacy_memory_session_reads_exclude_tracking_owned_rows():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_id, node_id = str(uuid4()), str(uuid4())
    legacy_id, tracking_id = str(uuid4()), str(uuid4())
    started = datetime(2026, 12, 8, 9, tzinfo=timezone.utc)

    async with factory() as db:
        user = User(id=owner_id, email=f"{owner_id}@example.test",
                    name="Legacy compatibility", password_hash="unused")
        node = MemoryNode(id=node_id, owner_id=owner_id,
                          node_type="activity", title="Research")
        legacy = MemorySession(
            id=legacy_id, owner_id=owner_id, node_id=node_id, title="Legacy timer",
            started_at=started, ended_at=None, timer_state="active",
            state_started_at=started, accumulated_seconds=0, break_seconds=0,
        )
        tracking = MemorySession(
            id=tracking_id, owner_id=owner_id, node_id=node_id, title="Tracking Focus",
            started_at=started, ended_at=None, timer_state="completed",
            state_started_at=None, accumulated_seconds=0, break_seconds=0,
        )
        db.add_all([user, node, legacy, tracking])
        await db.flush()
        db.add(TrackingSessionState(
            session_id=tracking_id, owner_id=owner_id, status="focus",
            current_state_since=started,
        ))
        await db.commit()

        legacy_list = payload(await memory.get_sessions(user=user, db=db))
        assert legacy_list["pagination"]["total"] == 1
        assert [item["id"] for item in legacy_list["sessions"]] == [legacy_id]

        node_list = payload(await memory.get_node_sessions(
            node_id=node_id, user=user, db=db,
        ))
        assert node_list["pagination"]["total"] == 1
        assert [item["id"] for item in node_list["sessions"]] == [legacy_id]

        graph = payload(await memory.get_graph(user=user, db=db))
        assert [item["id"] for item in graph["sessions"]] == [legacy_id]

        with pytest.raises(HTTPException) as delete_exc:
            await memory.delete_node(node_id=node_id, user=user, db=db)
        assert delete_exc.value.status_code == 409
        persisted_node = await db.get(MemoryNode, node_id)
        assert persisted_node is not None
        persisted_tracking = await db.get(MemorySession, tracking_id)
        assert persisted_tracking.node_id == node_id

        with pytest.raises(HTTPException) as exc:
            await memory.update_session(
                session_id=tracking_id,
                payload=MemorySessionUpdate(ended_at=started),
                user=user, db=db,
            )
        assert exc.value.status_code == 404

        persisted_tracking = await db.get(MemorySession, tracking_id)
        assert persisted_tracking.ended_at is None
        assert persisted_tracking.timer_state == "completed"

    await engine.dispose()
