from datetime import datetime, timezone
from uuid import uuid4
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from app.database import Base
import app.models  # noqa: F401
from app.models import MemoryNode, MemorySession, User
tracking_models = pytest.importorskip("app.domains.tracking.models", reason="tracking workstream has not landed on this base")
TrackingCorrection = tracking_models.TrackingCorrection
TrackingSegment = tracking_models.TrackingSegment
UserTrackingState = tracking_models.UserTrackingState
from app.domains.timeline.actual_timeline import reconstruct_actual_timeline
from app.domains.events.recorder import record_event


def at(hour, minute=0):
    return datetime(2026, 12, 7, hour, minute, tzinfo=timezone.utc)


@pytest.mark.asyncio
async def test_actual_timeline_keeps_concurrent_sessions_overlapping_and_derives_unassigned():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_id = str(uuid4())
    node_ids, session_ids = [str(uuid4()), str(uuid4())], [str(uuid4()), str(uuid4())]
    async with factory() as db:
        db.add(User(id=owner_id, email=f"{owner_id}@example.test", name="Owner", password_hash="x"))
        await db.flush()
        for index, node_id in enumerate(node_ids):
            db.add(MemoryNode(id=node_id, owner_id=owner_id, node_type="activity",
                title=f"Activity {index + 1}", properties={}))
            db.add(MemorySession(id=session_ids[index], owner_id=owner_id, node_id=node_id,
                title=f"Activity {index + 1}", started_at=at(9), timer_state="completed",
                accumulated_seconds=0, break_seconds=0))
        db.add_all([
            TrackingSegment(id=str(uuid4()), owner_id=owner_id, session_id=session_ids[0],
                mode="focus", started_at=at(9), ended_at=at(10)),
            TrackingSegment(id=str(uuid4()), owner_id=owner_id, session_id=session_ids[1],
                mode="background", started_at=at(9, 30), ended_at=at(10, 30)),
            UserTrackingState(user_id=owner_id, tracking_started_at=at(8), revision=0),
        ])
        db.add(TrackingCorrection(id=str(uuid4()), owner_id=owner_id, session_id=session_ids[0],
            reason="Correct mistaken start and end", segments_json=[{
                "mode": "focus", "startedAt": at(9, 15).isoformat(), "endedAt": at(10, 15).isoformat(),
            }], corrected_at=at(11)))
        await record_event(db, owner_id=owner_id, event_type="session_started",
            entity_type="session", entity_id=session_ids[0], session_id=session_ids[0],
            node_id=node_ids[0], occurred_at=at(9), idempotency_key="timeline-start-1")
        await record_event(db, owner_id=owner_id, event_type="session_corrected",
            entity_type="session", entity_id=session_ids[0], session_id=session_ids[0],
            node_id=node_ids[0], occurred_at=at(11), metadata={"reason": "Correct mistaken start and end"},
            idempotency_key="timeline-correction-1")
        await db.commit()
        result = await reconstruct_actual_timeline(db, owner_id, at(8), at(12), as_of=at(12), timezone_name="Asia/Kolkata")
        assert result["timezone"] == "Asia/Kolkata"
        assert [event["eventType"] for event in result["events"]] == ["session_started", "session_corrected"]
        assert result["events"][1]["occurredAt"] == at(11).isoformat().replace("+00:00", "Z")
        assert len(result["intervals"]) == 2
        corrected = next(item for item in result["intervals"] if item["sessionId"] == session_ids[0])
        assert corrected["start"] == at(9, 15).isoformat().replace("+00:00", "Z")
        assert corrected["end"] == at(10, 15).isoformat().replace("+00:00", "Z")
        assert {item["mode"] for item in result["intervals"]} == {"focus", "background"}
        assert result["unassignedIntervals"] == [
            {"start": at(8).isoformat().replace("+00:00", "Z"), "end": at(9, 15).isoformat().replace("+00:00", "Z")},
            {"start": at(10, 30).isoformat().replace("+00:00", "Z"), "end": at(12).isoformat().replace("+00:00", "Z")},
        ]
    await engine.dispose()


@pytest.mark.asyncio
async def test_actual_timeline_does_not_infer_unassigned_before_unknown_tracking_start():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_id, node_id, session_id = str(uuid4()), str(uuid4()), str(uuid4())
    async with factory() as db:
        db.add(User(id=owner_id, email=f"{owner_id}@example.test", name="Owner", password_hash="x"))
        await db.flush()
        db.add(MemoryNode(id=node_id, owner_id=owner_id, node_type="activity", title="Activity", properties={}))
        db.add(MemorySession(id=session_id, owner_id=owner_id, node_id=node_id, title="Activity",
            started_at=at(9), timer_state="completed", accumulated_seconds=0, break_seconds=0))
        db.add(UserTrackingState(user_id=owner_id, tracking_started_at=None, revision=0))
        await db.commit()
        result = await reconstruct_actual_timeline(db, owner_id, at(8), at(12), as_of=at(12))
        assert result["unassignedIntervals"] == []
    await engine.dispose()
