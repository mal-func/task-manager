"""Planned chronology; intentionally independent from actual tracking."""
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import select, or_, and_
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import MemoryNode, MemoryRelationship


def _utc(value):
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def collect_descendants(root_id: str, valid_nodes: set[str], edges) -> set[str]:
    """Collect children only over explicit primary hierarchy relationship types."""
    children: dict[str, set[str]] = {}
    for edge in edges:
        relationship_type, source, target = edge
        if relationship_type not in {"part of", "contains"}:
            continue
        child, parent = (source, target) if relationship_type == "part of" else (target, source)
        if child in valid_nodes and parent in valid_nodes:
            children.setdefault(parent, set()).add(child)
    found, pending = {root_id}, [root_id]
    while pending:
        parent = pending.pop()
        for child in children.get(parent, set()) - found:
            found.add(child)
            pending.append(child)
    return found


async def descendant_ids(db: AsyncSession, owner_id: str, root_id: str) -> set[str]:
    nodes = set((await db.scalars(select(MemoryNode.id).where(MemoryNode.owner_id == owner_id))).all())
    if root_id not in nodes:
        raise LookupError("Timeline scope node not found")
    edges = list(await db.execute(select(MemoryRelationship.relationship_type,
        MemoryRelationship.source_node_id, MemoryRelationship.target_node_id).where(
        MemoryRelationship.owner_id == owner_id,
        MemoryRelationship.relationship_type.in_(["part of", "contains", "related to"]))))
    return collect_descendants(root_id, nodes, edges)


async def reconstruct_planning_timeline(db: AsyncSession, owner_id: str, from_at: datetime,
                                         to_at: datetime, scope_node_id: str | None = None,
                                         include_unscheduled: bool = False) -> dict:
    # Planning and recurrence are a separate workstream. Defer these imports so
    # this domain's package and API can be collected before Agent 2's PR is based.
    try:
        from app.domains.planning.models import PlanningSchedule
        from app.domains.recurrence.models import RecurrenceRule, TaskOccurrence
    except ImportError as exc:
        raise RuntimeError(
            "Planned timeline requires Agent 2's planning and recurrence models; "
            "include PR #8 (or its equivalent) in the runtime base."
        ) from exc

    left, right = _utc(from_at), _utc(to_at)
    if right <= left:
        raise ValueError("to must be later than from")
    scope_ids = await descendant_ids(db, owner_id, scope_node_id) if scope_node_id else None
    query = select(PlanningSchedule).where(PlanningSchedule.owner_id == owner_id,
        PlanningSchedule.status == "active")
    if scope_ids is not None:
        # Availability is a user-level schedule kind, not a node commitment.
        # It remains visible in scoped views without becoming a hierarchy child.
        query = query.where(or_(
            PlanningSchedule.node_id.in_(scope_ids),
            PlanningSchedule.schedule_kind == "availability",
        ))
    local_start = left.date() - timedelta(days=1)
    local_end = right.date() + timedelta(days=1)
    query = query.where(or_(
        and_(or_(PlanningSchedule.planned_start_at.is_(None), PlanningSchedule.planned_start_at < right),
             or_(PlanningSchedule.planned_end_at.is_(None), PlanningSchedule.planned_end_at > left),
             or_(PlanningSchedule.planned_start_at.is_not(None), PlanningSchedule.planned_end_at.is_not(None))),
        and_(PlanningSchedule.planned_start_date.is_not(None), PlanningSchedule.planned_start_date <= local_end,
             or_(PlanningSchedule.planned_end_date.is_(None), PlanningSchedule.planned_end_date >= local_start)),
        and_(PlanningSchedule.deadline_at.is_not(None), PlanningSchedule.deadline_at >= left,
             PlanningSchedule.deadline_at < right),
    ))
    schedules = list(await db.scalars(query))
    def overlaps(row):
        if row.planned_start_date or row.planned_end_date:
            zone = ZoneInfo(row.timezone)
            local_from = left.astimezone(zone).date()
            local_to = (right - timedelta(microseconds=1)).astimezone(zone).date()
            period_match = ((row.planned_start_date is None or row.planned_start_date <= local_to)
                and (row.planned_end_date is None or row.planned_end_date >= local_from))
            deadline = _utc(row.deadline_at)
            return period_match or (deadline is not None and left <= deadline < right)
        start, end, deadline = _utc(row.planned_start_at), _utc(row.planned_end_at), _utc(row.deadline_at)
        period_match = (start is not None or end is not None) and (start is None or start < right) and (end is None or end > left)
        return period_match or (deadline is not None and left <= deadline < right)
    schedules = [row for row in schedules if overlaps(row)]
    nodes_query = select(MemoryNode).where(MemoryNode.owner_id == owner_id)
    if scope_ids is not None:
        nodes_query = nodes_query.where(MemoryNode.id.in_(scope_ids))
    node_map = {node.id: node for node in await db.scalars(nodes_query)}
    hierarchy_edges = list(await db.execute(select(MemoryRelationship.relationship_type,
        MemoryRelationship.source_node_id, MemoryRelationship.target_node_id).where(
        MemoryRelationship.owner_id == owner_id,
        MemoryRelationship.relationship_type.in_(["part of", "contains"]))))
    parent_map = {}
    for relationship_type, source_id, target_id in hierarchy_edges:
        child, parent = (source_id, target_id) if relationship_type == "part of" else (target_id, source_id)
        parent_map[child] = parent
    def breadcrumb(node_id):
        path, seen, current = [], set(), node_id
        while current and current not in seen and current in node_map:
            seen.add(current)
            node = node_map[current]
            path.append({"id": node.id, "type": node.node_type, "title": node.title})
            current = parent_map.get(current)
        return list(reversed(path))
    schedule_items = [{"id": row.id, "kind": "schedule", "scheduleKind": row.schedule_kind,
        "nodeId": row.node_id, "node": ({"id": row.node_id, "type": node_map[row.node_id].node_type,
        "title": node_map[row.node_id].title, "breadcrumb": breadcrumb(row.node_id)} if row.node_id in node_map else None),
        "plannedStartAt": _utc(row.planned_start_at).isoformat() if row.planned_start_at else None,
        "plannedEndAt": _utc(row.planned_end_at).isoformat() if row.planned_end_at else None,
        "plannedStartDate": row.planned_start_date.isoformat() if row.planned_start_date else None,
        "plannedEndDate": row.planned_end_date.isoformat() if row.planned_end_date else None,
        "deadlineAt": _utc(row.deadline_at).isoformat() if row.deadline_at else None,
        "targetDurationSeconds": row.target_duration_seconds, "timezone": row.timezone,
        "status": row.status} for row in schedules]
    occurrences_query = select(TaskOccurrence).where(TaskOccurrence.owner_id == owner_id)
    if scope_ids is not None:
        occurrences_query = occurrences_query.where(TaskOccurrence.node_id.in_(scope_ids))
    occurrences_query = occurrences_query.where(or_(
        and_(TaskOccurrence.scheduled_start_at.is_not(None), TaskOccurrence.scheduled_start_at < right,
             or_(TaskOccurrence.scheduled_end_at.is_(None), TaskOccurrence.scheduled_end_at > left)),
        and_(TaskOccurrence.scheduled_date.is_not(None),
             TaskOccurrence.scheduled_date >= local_start, TaskOccurrence.scheduled_date <= local_end),
        and_(TaskOccurrence.deadline_at.is_not(None), TaskOccurrence.deadline_at >= left,
             TaskOccurrence.deadline_at < right),
    ))
    occurrences = list(await db.scalars(occurrences_query))
    def occurrence_overlaps(item):
        date_match = False
        if item.scheduled_date is not None and item.scheduled_start_at is None:
            rule = rule_map.get(item.recurrence_rule_id) if item.recurrence_rule_id else None
            zone = ZoneInfo(rule.timezone) if rule else timezone.utc
            date_match = left.astimezone(zone).date() <= item.scheduled_date <= (right - timedelta(microseconds=1)).astimezone(zone).date()
        start, end, deadline = _utc(item.scheduled_start_at), _utc(item.scheduled_end_at), _utc(item.deadline_at)
        instant_match = start is not None and start < right and (end is None or end > left)
        deadline_match = deadline is not None and left <= deadline < right
        return date_match or instant_match or deadline_match
    rule_ids = {item.recurrence_rule_id for item in occurrences if item.recurrence_rule_id}
    rules = list(await db.scalars(select(RecurrenceRule).where(
        RecurrenceRule.owner_id == owner_id, RecurrenceRule.id.in_(rule_ids or {""}))))
    rule_map = {rule.id: rule for rule in rules}
    occurrences = [item for item in occurrences if occurrence_overlaps(item)]
    for item in occurrences:
        if item.node_id not in node_map:
            node = await db.scalar(select(MemoryNode).where(MemoryNode.id == item.node_id,
                MemoryNode.owner_id == owner_id))
            if node:
                node_map[node.id] = node
    occurrence_items = [{"id": item.id, "kind": "occurrence", "nodeId": item.node_id,
        "node": ({"id": item.node_id, "type": node_map[item.node_id].node_type,
            "title": node_map[item.node_id].title, "breadcrumb": breadcrumb(item.node_id)} if item.node_id in node_map else None),
        "recurrenceRuleId": item.recurrence_rule_id,
        "recurrence": ({"frequency": rule_map[item.recurrence_rule_id].frequency,
            "timezone": rule_map[item.recurrence_rule_id].timezone} if item.recurrence_rule_id in rule_map else None),
        "scheduledDate": item.scheduled_date.isoformat() if item.scheduled_date else None,
        "scheduledStartAt": _utc(item.scheduled_start_at).isoformat() if item.scheduled_start_at else None,
        "scheduledEndAt": _utc(item.scheduled_end_at).isoformat() if item.scheduled_end_at else None,
        "deadlineAt": _utc(item.deadline_at).isoformat() if item.deadline_at else None,
        "status": item.status, "completedAt": _utc(item.completed_at).isoformat() if item.completed_at else None}
        for item in occurrences]
    unscheduled = []
    if include_unscheduled:
        all_scheduled = set((await db.scalars(select(PlanningSchedule.node_id).where(
            PlanningSchedule.owner_id == owner_id, PlanningSchedule.status == "active"))).all())
        all_recurring = set((await db.scalars(select(RecurrenceRule.node_id).where(
            RecurrenceRule.owner_id == owner_id, RecurrenceRule.status == "active"))).all())
        scheduled_nodes = all_scheduled | all_recurring
        unscheduled = [{"id": node.id, "type": node.node_type, "title": node.title}
            for node in node_map.values() if node.id not in scheduled_nodes]
    return {"from": left.isoformat(), "to": right.isoformat(), "schedules": schedule_items,
        "occurrences": occurrence_items,
        "unscheduledNodes": sorted(unscheduled, key=lambda node: node["title"].casefold())}
