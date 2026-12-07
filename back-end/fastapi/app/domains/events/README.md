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


## SRS verification checklist

| Requirement | Implementation / evidence | Status |
|---|---|---|
| Canonical append-only event store | `DomainEvent` maps to `domain_events`; ORM update/delete guards; correction events append rather than rewrite | Implemented in this domain; migration is integration-owned |
| Shared transactional recorder | `record_event` flushes without commit; callers share their transaction; owner-scoped idempotency key | Implemented |
| Event ordering | Queries order by `occurred_at, id`; `recorded_at` is retained separately for audit | Implemented |
| User isolation | Every event query includes authenticated `owner_id`; entity and contextual queries are owner-scoped | Implemented |
| Tracking producer | Tracking workstream's service calls `record_event`; no tracking-specific event table is required or queried here | Producer implementation is owned by tracking workstream |
| Planning producer | Schedule create/update/cancel and deadline changes must call `record_event` in the same transaction | Awaiting planning workstream |
| Recurrence producer | Rule changes, occurrence generation, skip/complete/reschedule must call `record_event` in the same transaction | Awaiting recurrence workstream |
| Actual timeline | Authoritative tracking segments plus correction overlays; overlapping Focus/Background intervals are preserved; unassigned time is the complement of assigned intervals | Implemented; runtime requires tracking domain |
| Pauses and open intervals | Per-session gaps and paused projection are returned separately; open segments are clipped at `as_of` | Implemented; runtime requires tracking domain |
| Historical correction audit | Canonical correction events remain in event history; corrected segments replace effective intervals without deleting source events | Implemented subject to tracking correction contract |
| Timezone boundaries | Offset-aware inputs, UTC normalization, half-open `[from,to)` range semantics; date-only planning evaluated in schedule timezone | Implemented |
| Contextual chronology | Node and primary descendants only; event lookup includes node/entity/session identifiers | Implemented |
| Explicit hierarchy only | Descendant traversal uses only `part of` and `contains`; temporal proximity and `related to` do not create hierarchy | Implemented |
| Global event history API | Authenticated `GET /events` and entity history endpoints | Implemented |
| Timeline API | `GET /timeline/actual`, `/planned`, and `/contextual/{node_id}` contracts | Implemented; router registration is integration-owned |
| MySQL schema and API registration | Migration and `main.py` router registration are outside this domain branch's ownership | Awaiting integration workstream |

## Producer coverage and API contracts

The shared producer contract is:

```python
await record_event(
    db,
    owner_id=owner_id,
    event_type="...",
    entity_type="...",
    entity_id=entity_id,
    occurred_at=transition_at,
    node_id=node_id,
    session_id=session_id,
    occurrence_id=occurrence_id,
    metadata={"...": "..."},
    idempotency_key=stable_operation_key,
)
```

Call this before the owning transaction commits. The recorder deliberately does not commit. Producers should use stable operation keys for retryable commands and should preserve the actual transition timestamp in `occurred_at`. Do not write a second tracking history table: the tracking domain owns elapsed-time segments and session-state projections; `domain_events` is the sole transition/audit event store.

### Timeline response semantics

- Actual: `{from, to, asOf, intervals[], pausedIntervals[], unassignedIntervals[], events[]}`. `intervals` preserves simultaneous session intervals, including Focus/Background overlap. Unassigned time is derived from the union complement, never recorded as another timer.
- Planned: `{from, to, schedules[], occurrences[], unscheduledNodes[]}`. Date-only schedules retain their IANA timezone; instant schedules and deadlines are compared as UTC instants.
- Contextual: `{nodeId, descendantNodeIds[], events[], range}`. Descendants follow explicit primary hierarchy edges only.
- Event history: events expose both `occurredAt` (domain time) and `recordedAt` (audit insertion time); stable ordering is `occurredAt, id`.

### Test evidence

The suite includes recorder idempotency and owner-isolation checks, append-only mutation rejection, event timestamp validation, interval union/complement unit tests, and a tracking-backed overlapping-session integration test. The tracking-backed integration test is conditionally skipped when the tracking workstream is not present on the selected base branch; it executes once those models are available. CI results are authoritative for the current branch head.
