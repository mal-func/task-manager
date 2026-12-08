# PerOSna proposed database design

Status: design proposal for review. This document is not an Alembic migration.

## Design goals

- Preserve existing memory_nodes, memory_relationships and memory_sessions data.
- Make session intervals authoritative for elapsed-time calculations.
- Permit multiple concurrent Focus and Background sessions.
- Make every state transition auditable.
- Keep schedules independent from actual sessions.
- Represent recurrence definitions separately from generated occurrences.
- Serialize concurrent transitions per user.

Use the existing UUID-string convention and user ownership convention unless the audit identifies a reason to change them. Column types and index syntax must be verified against the actual MySQL version/dialect before migration.

## A. Tracking tables

### memory_sessions (evolve, do not replace immediately)

Retain:
- id
- ownerId
- nodeId (nullable)
- title
- startedAt
- endedAt
- contextBefore
- notes
- nextStep
- createdAt

Add or evolve:
- currentStatus: focus | background | paused | completed
- currentStateSince: UTC datetime nullable
- focusGroupId: nullable FK, if using direct current-group reference
- updatedAt

Legacy fields timerState, stateStartedAt, accumulatedSeconds, breakSeconds and breakStartedAt remain during transition. Do not treat them as the new source of truth after cutover. Backfill their values into session segments before removing them in a later migration.

### tracking_session_segments

One row represents one continuous interval during which a session is Focus or Background.

Fields:
- id
- ownerId
- sessionId
- mode: focus | background
- startedAt
- endedAt (null only for the current open segment)
- createdAt

Indexes:
- (ownerId, sessionId, startedAt)
- (ownerId, startedAt, endedAt)
- (sessionId, endedAt)

A session can have many segments over its lifetime. Pause closes the current segment. Resume creates a new segment. Focus/background mode changes close the old segment and open a new one at the same transition timestamp.

There must be at most one open segment per session. Enforce this through the transactional service and a database-safe strategy supported by the selected MySQL version.

### tracking_focus_groups

Fields:
- id
- ownerId
- title (optional)
- startedAt
- endedAt (nullable)
- createdAt

A focus group represents a period/grouping of concurrent focus work. It is not an exclusive timer. Multiple sessions may belong to one group.

### tracking_focus_group_memberships

Fields:
- id
- ownerId
- focusGroupId
- sessionId
- joinedAt
- leftAt (nullable)

This records group membership history. A session can join/leave a group without rewriting its session history. The service must prevent duplicate active membership for the same session.

### user_tracking_state

One row per user, created idempotently when tracking is first initialized.

Fields:
- userId (primary key/FK)
- trackingStartedAt (UTC nullable)
- currentFocusGroupId (nullable)
- revision (integer for optimistic concurrency if needed)
- updatedAt

This row is the serialization/locking point for user tracking transitions. A transition transaction locks this row (for MySQL, SELECT ... FOR UPDATE), validates current state, closes/opens segments, updates session/group state, records events, increments revision, and commits.

Do not use a process-local lock; it fails across multiple API workers/instances.

## B. Event table

### domain_events

Append-only table.

Fields:
- id
- ownerId
- eventType
- entityType
- entityId
- nodeId (nullable)
- sessionId (nullable)
- occurrenceId (nullable)
- occurredAt (UTC timestamp supplied by authoritative domain transition)
- recordedAt (UTC server timestamp)
- metadata (JSON)
- idempotencyKey (nullable)

Indexes:
- (ownerId, occurredAt)
- (ownerId, entityType, entityId, occurredAt)
- (ownerId, sessionId, occurredAt)
- unique (ownerId, idempotencyKey) when idempotencyKey is non-null, implemented in a MySQL-compatible way.

Application code must not update or delete ordinary domain events. Corrections are new events referencing the original event/session and describing the correction.

Events are inserted in the same transaction as the state transition they describe.

## C. Planning tables

### planning_schedules

A node can have more than one planned window over time, so do not put all scheduling fields directly into the JSON properties field.

Fields:
- id
- ownerId
- nodeId (nullable only for user-level availability windows)
- scheduleKind: period | time_block | deadline | availability
- plannedStartAt (nullable)
- plannedEndAt (nullable)
- plannedStartDate (nullable, date-only)
- plannedEndDate (nullable, date-only)
- deadlineAt (nullable)
- targetDurationSeconds (nullable)
- timezone (IANA timezone)
- status: active | cancelled | superseded
- createdAt
- updatedAt
- idempotencyKey (nullable for legacy rows; required for API-created rows)
- requestHash (SHA-256 of normalized validated request; nullable for legacy rows)

Unique constraint: (ownerId, idempotencyKey), allowing multiple null values for legacy records.

Validation must ensure a schedule has a meaningful date/time boundary and that end is not before start. Date-only periods must not be coerced into midnight UTC timestamps. Deadline-only schedules are valid. availability is user-level (nodeId null), requires both start and end as date-only or instant boundaries, and cannot carry a deadline or target duration. It is intent metadata only and never creates tracking sessions.

### recurrence_rules

Fields:
- id
- ownerId
- nodeId
- frequency: daily | weekly | monthly | custom
- interval
- byWeekday (JSON or normalized child table; decide based on query needs)
- localTime (nullable)
- timezone
- startDate
- endDate (nullable)
- maxOccurrences (nullable)
- durationSeconds (nullable)
- reminderOffsetSeconds (nullable)
- status: active | paused | ended
- createdAt
- updatedAt
- idempotencyKey (nullable for legacy rows; required for API-created rows)
- requestHash (SHA-256 of normalized validated request; nullable for legacy rows)

Unique constraint: (ownerId, idempotencyKey).

Store local recurrence semantics and timezone, then derive UTC occurrence instants. Never implement daily recurrence as fixed 24-hour UTC increments.

### task_occurrences

Fields:
- id
- ownerId
- recurrenceRuleId (required; one-off schedules do not create task_occurrences)
- nodeId
- scheduleId (nullable)
- occurrenceKey (stable unique key per rule and local date/time)
- scheduledDate (date-only nullable)
- scheduledStartAt (nullable)
- scheduledEndAt (nullable)
- deadlineAt (nullable)
- status: pending | in_progress | completed | skipped | dismissed | overdue | rescheduled
- completedAt (nullable)
- rescheduledFromOccurrenceId (nullable)
- createdAt
- updatedAt

Unique constraint: (ownerId, recurrenceRuleId, occurrenceKey) for generated recurrence occurrences. The occurrence generator must be idempotent.

One-off schedules are represented only in planning_schedules; recurring instances are represented only in task_occurrences. Do not materialize one-off schedules as task_occurrences. Date-only occurrences have no delivery instant; reminders referencing them require an explicit fireAt.

## D. Reminder tables

### reminders

Fields:
- id
- ownerId
- occurrenceId (nullable)
- scheduleId (nullable)
- fireAt
- status: scheduled | due | delivered | snoozed | dismissed | cancelled
- snoozedUntil (nullable)
- deliveryChannel: in_app initially
- createdAt
- updatedAt

A reminder must reference exactly one applicable schedule or occurrence, unless the product explicitly supports a different reminder target.

### reminder_deliveries

Fields:
- id
- ownerId
- reminderId
- channel
- deliveryKey
- status: pending | delivered | failed
- attempts
- lastAttemptAt
- deliveredAt (nullable)
- errorCode (nullable)
- createdAt

Unique deliveryKey prevents duplicate delivery on worker retries.

## E. Context records

Existing contextBefore, notes and nextStep on memory_sessions can remain for compatibility. A separate context_records table may be introduced when multiple context snapshots per session or node are needed.

Do not migrate those fields prematurely.

## F. Derived metrics

Calculate from segments:

- Focus duration = sum of focus segment durations.
- Background duration = sum of background segment durations.
- Gross tracked duration = sum of all segment durations.
- Unique elapsed duration = duration of the union of assigned segments.
- Unassigned duration = requested range intersected with tracking-enabled time, minus the union of assigned session segments.

Unassigned is a derived classification, not an ordinary session competing with user sessions. If the product later needs explicit user-created unassigned annotations, model those separately.

For a segment with endedAt null, use one captured server-side asOf timestamp for the entire query so all current intervals are calculated consistently.

## G. Transaction and concurrency requirements

Every tracking transition must:
1. Begin a database transaction.
2. Ensure the user's user_tracking_state row exists.
3. Lock that row with a database-level lock.
4. Load and validate the target session and current segment.
5. Capture one authoritative UTC timestamp.
6. Close the previous open segment if applicable.
7. Open a new segment if entering Focus or Background.
8. Update session current state.
9. Update focus-group membership when applicable.
10. Insert the domain event.
11. Increment the tracking-state revision.
12. Commit.

The lock must work across multiple FastAPI workers and deployment instances. Do not rely on Python asyncio locks or in-memory state.

Idempotency keys should be used for retryable client transitions. Duplicate requests must return the original outcome or a deterministic conflict, not create duplicate segments/events.

## H. Migration/backfill outline

1. Add tracking state, session segments, focus groups, memberships, and domain_events tables.
2. Add nullable currentStatus/currentStateSince fields to memory_sessions.
3. Backfill each legacy session:
   - active: create an open focus segment from stateStartedAt, with previously accumulatedSeconds represented by a historical segment or preserved legacy offset.
   - paused: create historical focus segment(s) representing accumulatedSeconds; preserve breakSeconds separately as legacy break history until its meaning is explicitly mapped.
   - break: create focus history up to breakStartedAt and preserve break interval as a distinct break segment/event if break accounting remains a product requirement.
   - completed: create historical focus interval(s) using accumulatedSeconds and endedAt; do not infer exact pauses if the legacy data does not contain their timestamps.
4. Initialise user_tracking_state trackingStartedAt from the earliest trustworthy tracking record, or leave null when unknown.
5. Verify duration totals against legacy accumulatedSeconds before cutover.
6. Keep legacy fields until the new API and frontend are fully switched.
7. Only then schedule a later cleanup migration.

Important: legacy accumulatedSeconds alone cannot reconstruct the exact historical distribution of pauses. Do not fabricate timestamps for missing intervals. Preserve aggregate legacy totals as a migration baseline or explicit legacy adjustment until new segment-based tracking begins.


## Implementation status: release candidate

This document remains the design rationale; the executable schema is Alembic revision `0004_perosna_domains` (down revision `0003_session_timer_state`) on `integration/perosna-release-candidate`.

The implementation uses `tracking_session_state` as the sole current-state projection rather than duplicating a second current-status column on `memory_sessions`. The supporting tables are `tracking_session_segments`, `tracking_focus_groups`, `tracking_focus_group_memberships`, `user_tracking_state`, and `tracking_session_corrections`. Corrections are append-only overlays; original segment rows remain unchanged.

The migration also creates `domain_events`, `planning_schedules`, `recurrence_rules`, `task_occurrences`, `reminders`, `reminder_deliveries`, `in_app_notifications`, and `reminder_requests`. Domain events are written through the shared transactional recorder. Planning and recurrence lifecycle events are inserted in the same transaction as the state mutation.

The confirmed `availability` schedule kind is user-level (`nodeId` nullable), requires a complete date-only or timed window, and is not a reminder target. It appears in scoped and unscoped calendar/timeline results without being assigned to a hierarchy node.

The application imports all domain models at runtime, and FastAPI registers tracking, planning, recurrence, events, timeline, and reminders routers under `/api/v1`. Alembic keeps the historical metadata isolated so revision 0001 cannot create post-0003 tables prematurely; revision 0004 explicitly provisions the domain schema. The migration is deliberately additive: it does not replace legacy memory tables or delete legacy timer columns.
