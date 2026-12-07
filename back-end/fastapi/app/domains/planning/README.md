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
- GET /planning/calendar?from=&to=&scopeNodeId=&includeUnscheduled= — range-filtered schedules for the exact selected node and optionally nodes with no active schedule.

A period can represent a broad planned or availability window; a time_block represents an exact timed block; a deadline is an independent deadline and is not treated as a planned end. Multiple schedule rows per node are supported. Date-only boundaries remain SQL DATE values and are never coerced to midnight UTC.

Schedulable node types are life_area, activity, subject, pursuit, action, and task. The current hierarchy contract calls the final-level peers action/task; both are accepted.

## Recurrence interfaces

Router: app.domains.recurrence.router.router (prefix /recurrence).

- POST /recurrence/rules — create a rule.
- GET /recurrence/rules?nodeId= — list rules.
- PATCH /recurrence/rules/{id} — edit rule parameters or status.
- POST /recurrence/rules/{id}/pause and /resume — pause/resume generation.
- GET /recurrence/occurrences?from=&to=&nodeId=&status= — idempotently materialize active rules for the requested local-date range and return occurrences.
- PATCH /recurrence/occurrences/{id} — change occurrence status or reschedule it.

Statuses follow the contract: pending, in_progress, completed, skipped, dismissed, overdue, rescheduled. Completion records completedAt; skipped and dismissed occurrences remain visible. Missed date-only occurrences become overdue after the local calendar date has ended. Timed occurrences become overdue at their scheduled start.

Generation uses local calendar arithmetic, then resolves each wall time through the rule's IANA timezone and persists UTC instants. The unique rule/key constraint is the database-level duplicate guard. Completed, skipped, dismissed, and rescheduled occurrences are not rewritten by rule edits. Future unstarted generated instances are retained when their local identity still matches the edited rule; instances no longer matching are dismissed, and newly matching identities are materialized on the next occurrence query. Explicitly rescheduled replacement rows are preserved.

## Reminder consumer contract

The reminders domain must not generate recurrence.

- One-off reminder: scheduleId set, occurrenceId null.
- Recurrence reminder: occurrenceId set, scheduleId null.
- For a timed recurrence, fireAt = scheduledStartAt - reminderOffsetSeconds when the rule has an offset.
- For a date-only occurrence (no localTime), the occurrence has no exact instant. The reminder creator must supply an explicit fireAt; do not infer midnight or invent a default notification time.
- Use the reminder's own idempotency/delivery key for delivery retries. Occurrence generation idempotency does not replace delivery idempotency.

## Timeline consumer contract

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
4. Connect event recording in the same transaction when the shared event recorder is available. Expected event families are scheduled, deadline_changed, rescheduled, recurrence_created, occurrence_generated, and occurrence_skipped. This domain does not duplicate the events domain's append-only event table.

Both routers use the shared authenticated-user and CSRF dependencies. No frontend or main application files are changed in this workstream.

## Contract questions / implementation proposals for coordinator review

The shared contract leaves several semantics open. The current implementation makes these explicit, reversible choices; they should be confirmed before clients depend on them:

1. **Availability semantics:** there is no availability-specific schedule kind or recurrence target in the contract. Broad availability windows can currently be stored as period schedules and exact windows as time_block schedules, but the API cannot distinguish availability from planned commitment or enforce free/busy constraints. A dedicated availability discriminator or separate user-level availability contract is needed if that distinction is required.
2. **Custom recurrence:** implemented as an interval in weeks plus required byWeekday values (0=Monday through 6=Sunday). weekly uses the same weekday convention; when omitted it defaults to the weekday of startDate.
3. **Monthly recurrence:** anchored to the day number of startDate; if a month lacks that day, the occurrence is clamped to that month's final day (e.g. Jan 31 -> Feb 28/29 -> Mar 31).
4. **DST wall times:** ambiguous fall-back times select the earlier offset (fold 0); nonexistent spring-forward times shift forward to the first valid local minute. If the product prefers skipping nonexistent times or choosing the later fold, the resolver policy should change before release.
5. **Date-only reminders:** a date-only occurrence has no exact fireAt. Reminders must choose an explicit delivery instant rather than assuming a time of day.

## Tests

Run from back-end/fastapi:

    pytest tests/test_planning_domain.py tests/test_recurrence_domain.py

6. **Create-request idempotency:** section 1 recommends idempotency keys for retryable mutations, but section C defines no idempotency-key column or shared idempotency store for planning_schedules or recurrence_rules. Occurrence generation itself is protected by a unique rule/key constraint. Schedule/rule creation is not currently retry-idempotent; Agent 0 should provide a shared idempotency mechanism or approve persisted request-key fields before clients automatically retry those POSTs.

7. **Calendar hierarchy scope:** the API contract names scopeNodeId but does not define whether it means the exact node or all descendants, and the shared schema does not define canonical parent/child relationshipType values or edge direction. The current implementation scopes to the exact owned node rather than guessing hierarchy traversal. Confirm subtree semantics and relationship vocabulary before expanding this behavior.
