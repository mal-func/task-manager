"""Planned chronology; intentionally independent from actual tracking."""
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import MemoryNode, MemoryRelationship
from app.domains.planning.models import PlanningSchedule
from app.domains.recurrence.models import RecurrenceRule, TaskOccurrence


def _utc(value):
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


async def descendant_ids(db: AsyncSession, owner_id: str, root_id: str) -> set[str]:
    """Traverse only explicit primary hierarchy edges, never conceptual cross-links."""
    nodes = set((await db.scalars(select(MemoryNode.id).where(
        MemoryNode.owner_id == owner_id
    ))).all())
    if root_id not in nodes:
        raise LookupError("Timeline scope node not found")
    edges = list(await db.scalars(select(MemoryRelationship).where(
        MemoryRelationship.owner_id == owner_id,
        MemoryRelationship.relationship_type.in_(["part of", "contains"]),
    )))
    children: dict[str, set[str]] = {}
    for edge in edges:
        child, parent = (edge.source_node_id, edge.target_node_id) if edge.relationship_type == "part of" else (edge.target_node_id, edge.source_node_id)
        if child in nodes and parent in nodes:
            children.setdefault(parent, set()).add(child)
    found, pending = {root_id}, [root_id]
    while pending:
        parent = pending.pop()
        for child in children.get(parent, set()) - found:
            found.add(child)
            pending.append(child)
    return found


async def reconstruct_planning_timeline(db: AsyncSession, owner_id: str, from_at: datetime,
                                         to_at: datetime, scope_node_id: str | None = None,
                                         include_unscheduled: bool = False) -> dict:
    left, right = _utc(from_at), _utc(to_at)
    if right <= left:
        raise ValueError("to must be later than from")
    scope_ids = await descendant_ids(db, owner_id, scope_node_id) if scope_node_id else None
    query = select(PlanningSchedule).where(
        PlanningSchedule.owner_id == owner_id, PlanningSchedule.status == "active"
    )
    if scope_ids is not None:
        query = query.where(PlanningSchedule.node_id.in_(scope_ids))
    schedules = list(await db.scalars(query))
    def overlaps(row):
        if row.planned_start_date or row.planned_end_date:
            # Date-only boundaries remain calendar dates, not fabricated UTC instants.
            from datetime import date
            first = row.planned_start_date
            last = row.planned_end_date
            local_from = left.astimezone(__import__("zoneinfo").ZoneInfo(row.timezone)).date()
            local_to = right.astimezone(__import__("zoneinfo").ZoneInfo(row.timezone)).date()
            return (first is None or first <= local_to) and (last is None or last >= local_from)
        start, end, deadline = _utc(row.planned_start_at), _utc(row.planned_end_at), _utc(row.deadline_at)
        return ((start is None or start < right) and (end is None or end >= left)) or (deadline is not None and left <= deadline < right)
    schedules = [row for row in schedules if overlaps(row)]
    nodes_query = select(MemoryNode).where(MemoryNode.owner_id == owner_id)
    if scope_ids is not None:
        nodes_query = nodes_query.where(MemoryNode.id.in_(scope_ids))
    nodes = list(await db.scalars(nodes_query))
    node_map = {node.id: node for node in nodes}
    schedule_items = [{
        "id": row.id, "kind": "schedule", "scheduleKind": row.schedule_kind,
        "nodeId": row.node_id, "node": {"id": row.node_id, "type": node_map[row.node_id].node_type,
            "title": node_map[row.node_id].title} if row.node_id in node_map else None,
        "plannedStartAt": _utc(row.planned_start_at).isoformat() if row.planned_start_at else None,
        "plannedEndAt": _utc(row.planned_end_at).isoformat() if row.planned_end_at else None,
        "plannedStartDate": row.planned_start_date.isoformat() if row.planned_start_date else None,
        "plannedEndDate": row.planned_end_date.isoformat() if row.planned_end_date else None,
        "deadlineAt": _utc(row.deadline_at).isoformat() if row.deadline_at else None,
        "targetDurationSeconds": row.target_duration_seconds, "timezone": row.timezone,
        "status": row.status,
    } for row in schedules]
    occurrence_query = select(TaskOccurrence).where(
        TaskOccurrence.owner_id == owner_id,
        ((TaskOccurrence.scheduled_start_at >= left) & (TaskOccurrence.scheduled_start_at < right))
        | ((TaskOccurrence.scheduled_end_at.is_not(None)) & (TaskOccurrence.scheduled_end_at > left) & (TaskOccurrence.scheduled_start_at < right))
        | ((TaskOccurrence.scheduled_date.is_not(None))),
    )
    if scope_ids is not None:
        occurrence_query = occurrence_query.where(TaskOccurrence.node_id.in_(scope_ids))
    occurrences = list(await db.scalars(occurrence_query))
    occurrences = [item for item in occurrences if (
        item.scheduled_date is not None and left.date() <= item.scheduled_date <= right.date()
    ) or (_utc(item.scheduled_start_at) is not None and left <= _utc(item.scheduled_start_at) < right)
       or (_utc(item.scheduled_end_at) is not None and _utc(item.scheduled_end_at) > left and _utc(item.scheduled_start_at) is not None and _utc(item.scheduled_start_at) < right)]
    occurrence_nodes = {item.node_id for item in occurrences}
    rule_ids = {item.recurrence_rule_id for item in occurrences if item.recurrence_rule_id}
    rules = list(await db.scalars(select(RecurrenceRule).where(
        RecurrenceRule.owner_id == owner_id, RecurrenceRule.id.in_(rule_ids or {""})
    )))
    rule_map = {rule.id: rule for rule in rules}
    for item in occurrences:
        if item.node_id not in node_map:
            node = await db.scalar(select(MemoryNode).where(
                MemoryNode.id == item.node_id, MemoryNode.owner_id == owner_id
            ))
            if node:
                node_map[node.id] = node
    occurrence_items = [{
        "id": item.id, "kind": "occurrence", "nodeId": item.node_id,
        "node": {"id": item.node_id, "type": node_map[item.node_id].node_type,
            "title": node_map[item.node_id].title} if item.node_id in node_map else None,
        "recurrenceRuleId": item.recurrence_rule_id,
        "recurrence": ({"frequency": rule_map[item.recurrence_rule_id].frequency,
            "timezone": rule_map[item.recurrence_rule_id].timezone} if item.recurrence_rule_id in rule_map else None),
        "scheduledDate": item.scheduled_date.isoformat() if item.scheduled_date else None,
        "scheduledStartAt": _utc(item.scheduled_start_at).isoformat() if item.scheduled_start_at else None,
        "scheduledEndAt": _utc(item.scheduled_end_at).isoformat() if item.scheduled_end_at else None,
        "deadlineAt": _utc(item.deadline_at).isoformat() if item.deadline_at else None,
        "status": item.status, "completedAt": _utc(item.completed_at).isoformat() if item.completed_at else None,
    } for item in occurrences]
    unscheduled = []
    if include_unscheduled:
        scheduled_nodes = {row.node_id for row in schedules} | occurrence_nodes
        unscheduled = [{"id": node.id, "type": node.node_type, "title": node.title}
            for node in node_map.values() if node.id not in scheduled_nodes]
    return {"from": left.isoformat(), "to": right.isoformat(),
        "schedules": schedule_items, "occurrences": occurrence_items,
        "unscheduledNodes": sorted(unscheduled, key=lambda node: node["title"].casefold())}
