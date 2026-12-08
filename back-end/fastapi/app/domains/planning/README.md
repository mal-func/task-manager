# Planning and recurrence integration notes

## Domain boundaries

Planning is a statement of intent. It does not create, start, pause, or complete a tracking session. Actual time remains exclusively in tracking sessions and segments.

Planning owns PlanningSchedule; recurrence owns RecurrenceRule and TaskOccurrence. All records are user-scoped and reference the existing memory_nodes hierarchy.

## One-off schedules versus materialized occurrences

The implementation uses two canonical representations, selected by lifecycle need:

- A one-off schedule is stored only in planning_schedules. Its identity, planned boundaries, deadline, target duration and status live on that row. A reminder for it references scheduleId.
- A recurring definition lives in recurrence_rules. Every generated instance is materialized exactly once in task_occurrences, keyed by rule + local calendar date + local wall time (or date-only marker) + IANA timezone. A reminder for it references occurrenceId.
- Do not create a task_occurrences row for a one-off schedule. Do not copy a recurrence definition into planning_schedules.

This means a one-off schedule has schedule-level lifecycle; a recurring instance has occurrence-level lifecycle. Rescheduling an occurrence preserves the original row with status rescheduled and creates a replacement linked through rescheduledFromOccurrenceId.

## Planning interfaces

Router: app.domains.planning.router.router (prefix /planning).

- GET /planning/schedules?from=&to=&nodeId= — user-owned schedules.
- POST /planning/schedules — create a schedule.
- PATCH /planning/schedules/{id} — update a schedule; validates the resulting full schedule.
- DELETE /planning/schedules/{id} — cancel a schedule while retaining its historical row.
- GET /planning/calendar?from=&to=&scopeNodeId=&includeUnscheduled= — range-filtered v1 schedules for the selected node and all primary descendants; optionally includes unscheduled nodes. The implementation also returns user-level null-node availability windows in both scoped and unscoped results. Availability is not a commitment and never starts or changes tracking.

A period is a planned commitment window attached to a node; a time_block is an exact timed commitment; a deadline is an independent deadline and is not treated as a planned end. Multiple schedule rows per node are supported. Date-only boundaries remain SQL DATE values and are never coerced to midnight UTC.

**Availability is a supported user-level schedule kind:** `availability` has `nodeId: null`, both start and end required as either date-only values or offset-aware instants, and no deadline or target duration. It is not a commitment and never starts or changes tracking. The current implementation supports one-off availability only. Availability appears in scoped and unscoped calendar and planned-timeline results, but cannot be a reminder target.

Schedulable node types are life_area, activity, subject, pursuit, action, and task. The current hierarchy contract calls the final-level peers action/task; both are accepted. scopeNodeId includes the selected node and its transitive primary descendants. Primary edges are part of from child (source) to parent (target), or the inverse contains from parent (source) to child (target). Cross-links such as related to are never traversed. The PR #8 planning calendar currently includes availability in scoped results. PR #9 planned timeline currently excludes null-node availability because its scoped schedule query applies `nodeId IN scopeIds`. If product approves availability, the timeline must use the same scoped inclusion rule; until then, availability is an implementation extension outside v1 acceptance.

## Creation idempotency

POST /planning/schedules and POST /recurrence/rules require an Idempotency-Key header (8–128 characters). Each created row persists the owner-scoped key and SHA-256 hash of the normalized validated request. A retry with the same key and same payload returns the original resource; reuse of that key with a different payload returns HTTP 409 (IDEMPOTENCY_KEY_REUSED). A database unique constraint on (ownerId, idempotencyKey) closes the concurrent-request race. Keys may be reused across the two different creation endpoints because each table scopes its own key namespace. Existing rows may have null keys for migration compatibility; new API creations may not.

## Recurrence interfaces

Router: app.domains.recurrence.router.router (prefix /recurrence).

- POST /recurrence/rules — create a rule.
- GET /recurrence/rules?nodeId= — list rules.
- PATCH /recurrence/rules/{id} — edit rule parameters or status.
- POST /recurrence/rules/{id}/pause and /resume — pause/resume generation.
- GET /recurrence/occurrences?from=&to=&nodeId=&status= — idempotently materialize active rules for the requested local-date range and return occurrences.
- PATCH /recurrence/occurrences/{id} — change occurrence status or reschedule it.

Statuses follow the contract: pending, in_progress, completed, skipped, dismissed, overdue, rescheduled. Completion records completedAt; skipped and dismissed occurrences remain visible. Missed date-only occurrences become overdue after the local calendar date has ended. Timed occurrences become overdue at their scheduled start.

Generation uses local calendar arithmetic, then resolves each wall time through the rule's IANA timezone and persists UTC instants. Weekday integers use ISO-style numbering: Monday=0, Tuesday=1, …, Sunday=6. Weekly rules without byWeekday default to the weekday of startDate; custom rules require byWeekday and interpret interval as every N weeks, anchored to the week containing startDate. Monthly rules are anchored to the day number of startDate and clamp to the final day of shorter months (for example, January 31 produces February 28/29 and then March 31). For a repeated local wall time during a DST fall-back fold, the earlier offset is selected (fold=0). A nonexistent wall time during a spring-forward gap shifts forward minute-by-minute to the first valid local minute. These are persisted generation semantics, not display preferences. The unique rule/key constraint is the database-level duplicate guard. Completed, skipped, dismissed, and rescheduled occurrences are not rewritten by rule edits. Future unstarted generated instances are retained when their local identity still matches the edited rule; instances no longer matching are dismissed, and newly matching identities are materialized on the next occurrence query. Explicitly rescheduled replacement rows are preserved.

## Reminder consumer contract

The reminders domain must not generate recurrence.

- One-off reminder: scheduleId set, occurrenceId null.
- Recurrence reminder: occurrenceId set, scheduleId null.
- For a timed recurrence, fireAt = scheduledStartAt - reminderOffsetSeconds when the rule has an offset.
- For a date-only occurrence (no localTime), the occurrence has no exact instant. The reminder creator must supply an explicit fireAt; do not infer midnight or invent a default notification time.
- Use the reminder's own idempotency/delivery key for delivery retries. Occurrence generation idempotency does not replace delivery idempotency.

## Timeline consumer contract

User-level null-node availability is included in both `/planning/calendar` and `/timeline/planned`, including scoped results. It remains independent of the selected hierarchy node and must not be assigned to a node.

Timeline is a read model and must not mutate these records.

- Planned chronology reads active and historical planning_schedules plus task_occurrences.
- For a schedule, preserve plannedStartAt, plannedEndAt, date-only boundaries, deadlineAt, targetDurationSeconds, timezone, and scheduleKind separately.
- For an occurrence, preserve scheduledDate, UTC start/end instants, status, recurrence rule identity, and reschedule linkage.
- Do not convert date-only values to UTC timestamps. Display them in their stored calendar-date semantics and timezone.
- Actual completion/tracking data is joined from tracking; a planned occurrence is not evidence that time was spent.

## Route and metadata integration

The domain routers are intentionally not registered in main.py, and domain models are intentionally not imported by shared core files. Agent 0 should:

1. Import PlanningSchedule, RecurrenceRule, and TaskOccurrence during model metadata initialization.
2. Register app.domains.planning.router.router and app.domains.recurrence.router.router under the existing /api/v1 prefix.
3. Add the corresponding migration after reviewing the model definitions against the deployed MySQL version.
4. Call the canonical event recorder in the same transaction for schedule create/update/cancel, deadline changes, availability lifecycle, recurrence rule changes, occurrence generation, overdue transitions, completion, skipping, dismissal and rescheduling. This domain does not duplicate the events domain's append-only event table.

Both routers use the shared authenticated-user and CSRF dependencies. No frontend or main application files are changed in this workstream.

## Contract decisions confirmed for integration

1. **Availability:** a separate user-level schedule kind with null nodeId and complete date-only or timed boundaries. It is not a planned commitment and does not affect tracking.
2. **Creation idempotency:** both creation POSTs require Idempotency-Key and persist its owner-scoped value plus normalized-request SHA-256. Matching retries replay the resource; mismatched payload reuse returns 409.
3. **Calendar scope:** scopeNodeId includes the selected node and transitive primary descendants. part of is child-source to parent-target; contains is parent-source to child-target. Cross-links are excluded.
4. **Weekday numbering:** Monday=0 through Sunday=6. Weekly rules default to startDate's weekday; custom rules require weekdays and use interval weeks anchored to startDate's week.
5. **Monthly recurrence:** anchor to startDate's day number and clamp to each month's final day when needed (Jan 31 -> Feb 28/29 -> Mar 31).
6. **DST resolution:** ambiguous fall-back wall times choose the earlier offset (fold=0); nonexistent spring-forward times shift forward to the first valid local minute.
7. **Date-only reminders:** no instant is implied. The reminder must supply an explicit fireAt; never default to midnight.

## Tests

Run from back-end/fastapi:

    pytest tests/test_planning_domain.py tests/test_recurrence_domain.py

6. **Create-request idempotency:** resolved with persisted owner-scoped idempotencyKey and requestHash columns plus unique (ownerId, idempotencyKey) constraints on both creation tables. Creation POSTs require the header; matching retries replay the original resource and mismatched payloads return 409.

7. **Calendar hierarchy scope:** resolved as selected node plus transitive primary descendants. The implementation recognizes part of (child source → parent target) and contains (parent source → child target); cross-links are excluded. The hierarchy owner must preserve the one-primary-parent invariant and avoid cycles.


## Integrated event behavior

The integrated router records planning and recurrence lifecycle events through `app.domains.events.recorder.record_event` before the owning transaction commits. Generated occurrences and overdue transitions are recorded with their occurrence identity and rule context. A failed transaction therefore cannot leave an event that describes a state change that did not persist.
