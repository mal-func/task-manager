# PerOSna planning and recurrence SRS checklist and API contracts

Status: implementation review for `agent/perosna-planning-recurrence`. This document records the implemented v1 semantics and explicitly marks the remaining integration boundary. It does not authorize merging or integration.

## 1. Scope and ownership

- All planning, recurrence, and occurrence records are scoped to the authenticated owner.
- Schedulable hierarchy node types are `life_area`, `activity`, `subject`, `pursuit`, `action`, and `task`.
- Nodes of other types are rejected as schedule/recurrence targets.
- A recurrence occurrence inherits its owner and node from its recurrence rule. API reads and mutations filter by owner.
- One-off schedules are stored in `planning_schedules`; recurring instances are stored in `task_occurrences`. A one-off schedule does not create a task occurrence.
- Planning is intent. Tracking segments are actual engagement. Neither domain writes or infers the other's records.

## 2. Confirmed schedule semantics

| Kind | Node | Required data | Meaning |
|---|---|---|---|
| `period` | Required | At least one planned boundary; date-only or offset-aware instants | Broad planned window; child nodes need not be scheduled |
| `time_block` | Required | Both `plannedStartAt` and `plannedEndAt` | Bounded timed commitment |
| `deadline` | Required | `deadlineAt` | Due instant, independent of planned end |
| `availability` | Null | Both date-only boundaries or both offset-aware instant boundaries | User-level availability, not a commitment |

Validation rules:
- Instants must include an explicit UTC offset and are persisted/returned in UTC.
- Date-only values remain date-only; no midnight UTC is fabricated.
- A request cannot mix date-only and instant boundaries.
- End must not precede start; availability requires a strictly positive timed interval.
- Availability cannot include a node, deadline, or target duration.
- Availability has no effect on tracking or actual-time accounting.
- V1 availability is one-off only. Recurring availability is not exposed.

Target duration is an optional estimate on supported non-availability schedule kinds. It is not measured actual time.

## 3. Confirmed recurrence semantics

Definition:
- `frequency`: `daily | weekly | monthly | custom`
- `interval`: positive integer; daily means every N days; weekly means every N calendar weeks; monthly means every N calendar months.
- `byWeekday`: Monday=0 through Sunday=6. Weekly without it defaults to the weekday of `startDate`. Custom requires it.
- Weekly/custom intervals are anchored to the Monday of the calendar week containing `startDate`; dates before `startDate` are never generated.
- Monthly recurrence is anchored to the day number of `startDate`; shorter months clamp to their final day without permanently changing the anchor (Jan 31 -> Feb 28/29 -> Mar 31).
- `startDate` and `endDate` are inclusive. `maxOccurrences` caps the generated sequence.
- `localTime` is an optional wall-clock time without an offset. A missing localTime produces a date-only occurrence.
- `timezone` must be a valid IANA timezone. Occurrence keys include local date, local time/date marker, and timezone.

Timezone and DST:
- Store the IANA timezone and local recurrence intent; do not advance timed daily recurrences by adding 24 hours to UTC.
- Convert each local date/time independently to UTC.
- During an ambiguous fall-back fold, select the earlier instant (fold=0).
- During a nonexistent spring-forward gap, move forward minute-by-minute to the first valid local minute.
- Returned instants are UTC ISO-8601 values; the rule retains its IANA timezone.

Lifecycle:
- Rules have `active`, `paused`, and `ended` states. Pause stops new materialization; resume reactivates a paused rule; ended is terminal and cannot be resumed.
- Rule edits validate the complete resulting rule. Completed and user-rescheduled history is preserved; future generated instances may be reconciled to the edited rule.
- Occurrences have `pending`, `in_progress`, `completed`, `skipped`, `dismissed`, `overdue`, and `rescheduled` states.
- Pending timed occurrences become overdue at their scheduled start. Date-only occurrences become overdue after the end of their scheduled local calendar day.
- Completed, skipped, dismissed, and rescheduled occurrences are closed states.
- Rescheduling closes the original as `rescheduled` and creates a linked replacement via `rescheduledFromOccurrenceId`; it does not overwrite history.
- Missed occurrences remain individually queryable; later dates continue to be generated while the rule is active.

Idempotency:
- Rule creation requires `Idempotency-Key` (8–128 characters), stores a normalized-request SHA-256 hash, and enforces owner/key uniqueness.
- Same key + same normalized payload replays the original rule; same key + different payload returns 409 `IDEMPOTENCY_KEY_REUSED`.
- Occurrence materialization is idempotent by unique `(ownerId, recurrenceRuleId, occurrenceKey)`; repeated generation returns no duplicate rows.
- Occurrence rescheduling is state-safe: the original becomes closed, so a duplicate reschedule cannot create a second replacement from that same original (it returns a closed-occurrence conflict rather than replaying a response).

## 4. Calendar hierarchy scope

For a planning calendar request with `scopeNodeId`, scope is the selected node plus all transitive primary descendants. Primary edges are:
- `part of`: child source -> parent target
- `contains`: parent source -> child target

Cross-links are excluded. Traversal is cycle-safe. User-level availability windows remain visible in scoped calendars. An exact `nodeId` filter on a schedules/occurrences list is not a descendant-scope query.

## 5. Planned versus actual contract

- Planned schedules and recurrence occurrences are intent records.
- Actual duration comes only from tracking session segments.
- Target duration is an estimate and must not be reported as actual.
- A completion status or completedAt on an occurrence is a workflow outcome, not evidence of elapsed time.
- Analytics must label planned duration, target duration, focus duration, background duration, gross tracked duration, unique elapsed duration, and unassigned duration separately.
- Concurrent tracked intervals may make gross tracked duration exceed unique elapsed duration.
- Unassigned time is derived elapsed time not covered by assigned session intervals; it is not a competing timer.

## 6. API contract

All routes require authentication. Mutations require the application's CSRF protection.

### Planning
- `GET /planning/schedules?from=&to=&nodeId=`: owner-scoped schedules; nodeId is exact-node filtering.
- `POST /planning/schedules`: create one-off schedule; requires `Idempotency-Key`; returns 201 on create, original resource on replay, 409 on key/payload mismatch.
- `PATCH /planning/schedules/{id}`: patch fields; validates the complete resulting schedule.
- `DELETE /planning/schedules/{id}`: soft-cancels the schedule.
- `GET /planning/calendar?from=&to=&scopeNodeId=&includeUnscheduled=`: date/time range calendar, optional primary-descendant scope, optional unscheduled schedulable nodes. Availability is included in scoped results.

Schedule response fields: `id`, `nodeId`, `scheduleKind`, `plannedStartAt`, `plannedEndAt`, `plannedStartDate`, `plannedEndDate`, `deadlineAt`, `targetDurationSeconds`, `timezone`, `status`, timestamps, and `idempotencyKey`.

### Recurrence
- `POST /recurrence/rules`: create rule; requires `Idempotency-Key`.
- `GET /recurrence/rules?nodeId=`: list owner rules; nodeId is exact-node filtering.
- `PATCH /recurrence/rules/{id}`: edit definition and/or status; `status=ended` terminates.
- `POST /recurrence/rules/{id}/pause` and `POST /recurrence/rules/{id}/resume`: lifecycle shortcuts.
- `GET /recurrence/occurrences?from=&to=&nodeId=&status=`: materialize active rules in the requested date range and return owner-scoped occurrences. nodeId is exact-node filtering.
- `PATCH /recurrence/occurrences/{id}`: change status or reschedule, not both in one request.

Rule response fields: `id`, `nodeId`, frequency, interval, weekdays, localTime, timezone, date bounds, maxOccurrences, durationSeconds, reminderOffsetSeconds, status, timestamps.
Occurrence response fields: `id`, `recurrenceRuleId`, `nodeId`, `occurrenceKey`, scheduledDate/start/end, deadlineAt, status, completedAt, rescheduledFromOccurrenceId, timestamps.

## 7. SRS verification checklist

| Requirement | Verification status |
|---|---|
| Period/date-only schedules preserve date semantics | Covered by schema tests |
| Timed blocks require both boundaries and reject reversed windows | Covered by schema tests |
| Deadlines remain independent of planned end | Covered by schema tests |
| Target duration is nonnegative and optional | Schema constraint |
| Availability is user-level, bounded, homogeneous date/instant window | Covered by schema tests |
| Invalid availability combinations rejected | Covered by schema tests |
| Supported hierarchy node types enforced at API boundary | Implemented in planning/recurrence target lookup |
| Primary descendant scope excludes cross-links and handles cycles | Service traversal; descendant/cross-link test |
| Rule create idempotency and key conflict behavior | Implemented; persistence constraint verified |
| Occurrence generation is retry-safe | Unique key + materialization test |
| Daily/weekly/custom/monthly boundaries and inclusive end dates | Unit tests; calendar-week anchor regression test |
| Month-end and leap-year clamping | Unit tests |
| DST ambiguous and nonexistent local times | Unit tests |
| Occurrence completion, terminal states, missed/overdue behavior | Unit tests |
| Rescheduling preserves original and links replacement | Unit tests |
| Occurrence owner/node/rule identity inherited at materialization | Materialization test assertions |
| Planned records do not create tracking records | Domain separation contract; no cross-domain writes |
| Recurrence occurrences included in planning calendar response | Not yet verified in this branch review; keep as integration acceptance test |
| Cross-owner API isolation for every endpoint | Owner predicates implemented; endpoint-level adversarial tests remain required |
| Migration/model registration and route registration in application entrypoint | Agent 0 integration responsibility; not performed here |

## 8. Release acceptance tests still required

Before declaring the full product integration complete:
1. Exercise all routes with two authenticated owners and prove neither can read, patch, pause, resume, reschedule, or delete the other's records.
2. Run concurrent same-key and same-payload rule/schedule POSTs and assert one persisted row and one stable resource identity.
3. Run concurrent materialization for the same rule/date range against the production MySQL dialect and assert one row per occurrence key.
4. Verify calendar output includes schedules, recurrence instances, availability, and descendants while excluding cross-links.
5. Apply the Alembic migration on a clean database and an existing database, then upgrade/downgrade/re-upgrade.
6. Verify planned/actual analytics use tracking segments only for actual time.
