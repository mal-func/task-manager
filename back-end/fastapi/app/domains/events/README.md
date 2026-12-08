# Event domain contracts

`record_event` is the only write boundary for canonical `domain_events`. It flushes into the caller's transaction and never commits. Call it from the same transaction as the state change being described. Pass the authoritative transition instant as `occurred_at`; `recorded_at` is database/server time. Retries with the same `(owner_id, idempotency_key)` and identical event payload return the existing event; reusing a key with a different payload is rejected. The unique database constraint is the concurrency authority, and the recorder uses a savepoint to recover a concurrent duplicate without aborting the caller's outer transaction.

Events are immutable. Corrections are new events (normally `session_corrected`) with metadata identifying the corrected record and the correction reason; never update or delete the original event. The ORM rejects normal instance updates/deletes. The integration migration must also provision `domain_events` with the indexes and unique idempotency constraint declared in `models.py`. This is the sole canonical event store; tracking-specific event tables are not read or written by this domain.

## Query contracts

- `GET /events?from=&to=&eventType=&limit=&offset=`: authenticated user's events.
- `GET /events/{entity_type}/{entity_id}?from=&to=&limit=&offset=`: events for one entity.
- `GET /events/{entity_type}/{entity_id}/history`: compatibility alias.
- `GET /timeline/actual?from=&to=&timezone=`: actual tracking segments, concurrent overlaps, transitions and derived unassigned intervals; `timezone` is a validated IANA display timezone (defaults to UTC), while instants remain UTC.
- `GET /timeline/planned?from=&to=&scopeNodeId=&includeUnscheduled=`: planning schedules (including user-level availability) and recurrence occurrences.
- `GET /timeline/contextual/{node_id}?from=&to=`: lifecycle/engagement events for the node and primary descendants.

All time ranges are half-open `[from,to)`, require offset-aware ISO-8601 instants, and are normalized to UTC. Results are always user-scoped. Contextual descendant traversal follows only explicit `part of` / `contains` hierarchy edges; `related to` and other cross-links are deliberately excluded.

## Integration notes

Tracking producers call `record_event` from their owning transaction for session transitions, inactivity reviews, and focus-group membership changes. The canonical tracking family includes `session_inactivity_reviewed`, `focus_group_members_added`, and `focus_group_members_removed`. Planning and recurrence producers must call `record_event` from their owning domains in the same transaction as each state mutation. The timeline reads canonical `domain_events` for transitions/audit history and authoritative tracking segments plus correction overlays for actual elapsed intervals. Register `events.router` and `timeline.router` under `/api/v1` in the integration-owned `main.py`, import `DomainEvent` before metadata/migration inspection, and add the migration in the integration workstream. This branch intentionally does not edit those shared files or migrations.


## SRS verification checklist

| Requirement | Implementation / evidence | Status |
|---|---|---|
| Canonical append-only event store | `DomainEvent` maps to `domain_events`; ORM update/delete guards; correction events append rather than rewrite | Implemented in this domain; migration is integration-owned |
| Shared transactional recorder | `record_event` flushes without commit; callers share their transaction; owner-scoped idempotency rejects mismatched payloads and recovers concurrent duplicate inserts | Implemented |
| Event ordering | Queries order by `occurred_at, id`; `recorded_at` is retained separately for audit | Implemented |
| User isolation | Every event query includes authenticated `owner_id`; entity and contextual queries are owner-scoped | Implemented |
| Tracking producer | Tracking workstream calls `record_event` for session transitions, inactivity review, focus-group creation/closure and member additions/removals | Implemented in tracking workstream; canonical vocabulary listed in `event_types.py` |
| Planning producer | Schedule create/update/cancel, deadline changes and availability lifecycle call `record_event` in the same transaction | Implemented in integration branch |
| Recurrence producer | Rule changes, occurrence generation, overdue, skip/complete/dismiss/reschedule call `record_event` in the same transaction | Implemented in integration branch |
| Actual timeline | Authoritative tracking segments plus correction overlays; overlapping Focus/Background intervals are preserved; unassigned time is the complement of assigned intervals | Implemented; runtime requires tracking domain |
| Pauses and open intervals | Per-session gaps and paused projection are returned separately; open segments are clipped at `as_of` | Implemented; runtime requires tracking domain |
| Historical correction audit | Canonical correction events remain in event history; corrected segments replace effective intervals without deleting source events | Implemented subject to tracking correction contract |
| Timezone boundaries | Offset-aware UTC instants; actual timeline accepts/returns validated IANA display timezone; date-only planning evaluated in each schedule/rule timezone | Implemented; frontend adapter query forwarding is implemented on PR #11's branch and awaiting its CI/review |
| Contextual chronology | Node and primary descendants only; event lookup includes node/entity/session identifiers | Implemented |
| Explicit hierarchy only | Descendant traversal uses only `part of` and `contains`; temporal proximity and `related to` do not create hierarchy | Implemented |
| Global event history API | Authenticated `GET /events` and entity history endpoints | Implemented |
| Timeline API | `GET /timeline/actual`, `/planned`, and `/contextual/{node_id}` contracts | Implemented; router registration is integration-owned |
| MySQL schema and API registration | Migration and `main.py` router registration are outside this domain branch's ownership | Awaiting integration workstream |
| Dependency strategy | Planned-timeline model imports are lazy and return HTTP 503 with an explicit PR #8/base dependency message; tests use real Agent 2 models when available and skip only when absent | Implemented |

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

The suite includes recorder idempotency (including mismatched-key rejection) and owner-isolation checks, append-only mutation rejection, event timestamp validation, interval union/complement and unknown-tracking-boundary regression tests, and integration tests against the actual Agent 1 tracking models plus canonical recorder and Agent 2 planning/recurrence models plus canonical recorder. Cross-domain integration tests use `pytest.importorskip` only when the corresponding producer model package is not on the selected base; they execute against the real ORM models when those dependencies are present. The planning integration test verifies that null-node `availability` rows appear in both scoped and unscoped planned chronology. Availability is a confirmed user-level schedule kind, independent of the selected hierarchy node and excluded from reminder targets. CI results are authoritative for the current branch head.


## Integrated producer and migration status

The release-candidate branch wires planning and recurrence mutations to the shared recorder in their owning database transactions. The integration migration is `0004_perosna_domains`; it provisions `domain_events` together with tracking, planning, recurrence and reminder tables. The application imports all domain models at runtime, and all domain routers are registered under `/api/v1`. Alembic keeps legacy metadata isolated and revision 0004 explicitly creates the domain tables.

The recorder performs a locking/current read only after a unique-key insert race, avoiding stale consistent-read snapshots under MySQL REPEATABLE READ without introducing unnecessary gap locks on the initial lookup.
