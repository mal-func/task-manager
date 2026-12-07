# Event domain contracts

`record_event` is the only write boundary for canonical `domain_events`. It flushes into the caller's transaction and never commits. Call it from the same transaction as the state change being described. Pass the authoritative transition instant as `occurred_at`; `recorded_at` is database/server time. Retries with the same `(owner_id, idempotency_key)` return the existing event.

Events are immutable. Corrections are new events (normally `session_corrected`) with metadata identifying the corrected record and the correction reason; never update or delete the original event. The ORM rejects normal instance updates/deletes. The integration migration must also provision `domain_events` with the indexes and unique idempotency constraint declared in `models.py`. This is the sole canonical event store; tracking-specific event tables are not read or written by this domain.

## Query contracts

- `GET /events?from=&to=&eventType=&limit=&offset=`: authenticated user's events.
- `GET /events/{entity_type}/{entity_id}?from=&to=&limit=&offset=`: events for one entity.
- `GET /events/{entity_type}/{entity_id}/history`: compatibility alias.
- `GET /timeline/actual?from=&to=`: actual tracking segments, concurrent overlaps, transitions and derived unassigned intervals.
- `GET /timeline/planned?from=&to=&scopeNodeId=&includeUnscheduled=`: planning schedules and recurrence occurrences.
- `GET /timeline/contextual/{node_id}?from=&to=`: lifecycle/engagement events for the node and primary descendants.

All time ranges are half-open `[from,to)`, require offset-aware ISO-8601 instants, and are normalized to UTC. Results are always user-scoped. Contextual descendant traversal follows only explicit `part of` / `contains` hierarchy edges; `related to` and other cross-links are deliberately excluded.

## Integration notes

Tracking, planning and recurrence producers must call `record_event` from their owning domains in the same transaction as each state mutation. The timeline reads canonical `domain_events` for transitions/audit history and authoritative tracking segments plus correction overlays for actual elapsed intervals. Register `events.router` and `timeline.router` under `/api/v1` in the integration-owned `main.py`, import `DomainEvent` before metadata/migration inspection, and add the migration in the integration workstream. This branch intentionally does not edit those shared files or migrations.
