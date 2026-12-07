"""Planning domain operations shared by HTTP adapters and internal consumers."""
from datetime import timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.planning.models import PlanningSchedule
from app.domains.planning.schemas import ScheduleCreate
from app.models import MemoryNode

SCHEDULABLE_NODE_TYPES = frozenset({
    "life_area", "activity", "subject", "pursuit", "action", "task",
})


async def get_schedulable_node(db: AsyncSession, owner_id: str, node_id: str) -> MemoryNode:
    node = await db.scalar(select(MemoryNode).where(
        MemoryNode.id == node_id, MemoryNode.owner_id == owner_id
    ))
    if node is None:
        raise LookupError("Schedulable node not found.")
    if node.node_type not in SCHEDULABLE_NODE_TYPES:
        raise ValueError("This node type cannot be scheduled.")
    return node


def merged_schedule_payload(schedule: PlanningSchedule, changes: dict) -> ScheduleCreate:
    """Validate a PATCH as a complete resulting schedule, not isolated fields."""
    candidate = {
        "node_id": schedule.node_id,
        "schedule_kind": schedule.schedule_kind,
        "planned_start_at": schedule.planned_start_at,
        "planned_end_at": schedule.planned_end_at,
        "planned_start_date": schedule.planned_start_date,
        "planned_end_date": schedule.planned_end_date,
        "deadline_at": schedule.deadline_at,
        "target_duration_seconds": schedule.target_duration_seconds,
        "timezone": schedule.timezone,
    }
    for field in ("planned_start_at", "planned_end_at", "deadline_at"):
        value = candidate[field]
        if value is not None and value.tzinfo is None:
            candidate[field] = value.replace(tzinfo=timezone.utc)
    candidate.update({key: value for key, value in changes.items() if key != "status"})
    return ScheduleCreate.model_validate(candidate)


async def get_scope_node_ids(db: AsyncSession, owner_id: str, scope_node_id: str) -> set[str]:
    """Return the selected node and its primary descendants (never cross-links)."""
    root = await db.scalar(select(MemoryNode.id).where(
        MemoryNode.id == scope_node_id, MemoryNode.owner_id == owner_id
    ))
    if root is None:
        raise LookupError("Scope node not found.")

    from app.models import MemoryRelationship

    rows = await db.execute(select(
        MemoryRelationship.source_node_id,
        MemoryRelationship.target_node_id,
        MemoryRelationship.relationship_type,
    ).where(
        MemoryRelationship.owner_id == owner_id,
        MemoryRelationship.relationship_type.in_(["part of", "contains"]),
    ))
    children_by_parent: dict[str, set[str]] = {}
    for source_id, target_id, relationship_type in rows:
        parent_id, child_id = (
            (target_id, source_id) if relationship_type == "part of"
            else (source_id, target_id)
        )
        children_by_parent.setdefault(parent_id, set()).add(child_id)

    descendants = {root}
    frontier = [root]
    while frontier:
        parent_id = frontier.pop()
        for child_id in children_by_parent.get(parent_id, set()):
            if child_id not in descendants:
                descendants.add(child_id)
                frontier.append(child_id)
    return descendants
