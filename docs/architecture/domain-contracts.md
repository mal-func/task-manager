# PerOSna domain contracts

These contracts are the shared starting point for parallel implementation. Exact endpoint compatibility adapters may be retained for the current frontend.

## 1. Common rules

- IDs are UUID strings.
- Persist instants in UTC.
- API instants use ISO-8601 with an explicit UTC offset, preferably Z.
- Calendar dates are date-only values (YYYY-MM-DD).
- Local schedules and recurrence rules store an IANA timezone, e.g. Asia/Kolkata.
- All records are scoped to the authenticated user.
- Mutating requests should accept an idempotency key where retries could duplicate a transition or delivery.
- Backend timestamps are authoritative.
- Frontend counters are presentation only.

## 2. Hierarchy contract

Existing MemoryNode and MemoryRelationship remain the starting point.

Primary hierarchy:
- life_area
- second-level peers: activity, subject, pursuit
- final-level peers: action, task

Other memory objects remain supported: resource, note, idea, person, place, event, artifact, moment, topic, chapter, project, thing.

Primary parentage is one-to-one per child. Cross-links are separate typed relationships and must not be interpreted as parentage.

## 3. Tracking contract

### Session

A session represents one engagement with one target node (or an unassigned interval).

Conceptual fields:

    id: UUID
    nodeId: UUID | null
    title: string
    status: focus | background | paused | completed
    startedAt: UTC datetime
    endedAt: UTC datetime | null
    currentStateSince: UTC datetime | null
    focusGroupId: UUID | null
    createdAt: UTC datetime

A session has exactly one current status. Focus, Background and Paused are mutually exclusive states for an individual session. Multiple different sessions may be Focus simultaneously.

### Session segments

Actual time is represented as state intervals, not by trusting a frontend counter.

    id: UUID
    sessionId: UUID
    mode: focus | background
    startedAt: UTC datetime
    endedAt: UTC datetime | null

A segment closes when a session pauses, changes mode, or completes. A subsequent active segment is created on resume/mode change.

### Focus group

A focus group groups sessions the user is concurrently attending to. It is a semantic grouping, not an exclusive timer lock. A session may be Focus without a group if needed, but the UI should normally add it to the current group.

### Tracking metrics

- focusSeconds: sum of Focus segment durations; overlaps count separately.
- backgroundSeconds: sum of Background segment durations; overlaps count separately.
- grossTrackedSeconds: sum of all Focus and Background segment durations; overlaps count separately.
- uniqueElapsedSeconds: duration of the union of tracked intervals; overlaps count once.
- unassignedSeconds: requested elapsed range not covered by any assigned session interval, subject to the user's tracking-start boundary.

Do not add overlapping durations and call the result elapsed time.

### Core endpoints

- GET /tracking/state: current focus group, all currently Focus/Background sessions, and paused sessions.
- GET /tracking/sessions?from=&to=&nodeId=&status=
- POST /tracking/sessions/start: create/start a session; payload includes nodeId, optional title, and initial mode.
- POST /tracking/sessions/{id}/pause
- POST /tracking/sessions/{id}/resume: resume with explicit mode (focus/background).
- POST /tracking/sessions/{id}/set-mode: change focus/background.
- POST /tracking/sessions/{id}/complete
- POST /tracking/sessions/{id}/correct: audited historical correction.
- GET /tracking/focus-groups/current
- POST /tracking/focus-groups
- POST /tracking/focus-groups/{id}/members
- DELETE /tracking/focus-groups/{id}/members/{sessionId}
- POST /tracking/focus-groups/{id}/close

Transitions are transactional. A transition closes the current segment and updates session state atomically. Retries must not create duplicate segments.

## 4. Planning contract

A schedule belongs to a schedulable node and is independent of tracking sessions.

Conceptual fields:

    id: UUID
    nodeId: UUID | null
    plannedStartAt: UTC datetime | null
    plannedEndAt: UTC datetime | null
    deadlineAt: UTC datetime | null
    targetDurationSeconds: integer | null
    timezone: IANA timezone
    scheduleKind: period | time_block | deadline | availability
    createdAt: UTC datetime
    idempotencyKey: string | null
    requestHash: SHA-256 hex | null

Schedule identity and owner are required. For `period`, `time_block`, and `deadline`, nodeId is required. `availability` is a user-level schedule with `nodeId=null`, a complete bounded date-only or offset-aware window, and no deadline or target duration. It represents available time, not a commitment, and does not affect tracking. Date-only schedules must be representable without inventing a time. Do not force schedules onto every task.

Core endpoints:
- GET /planning/schedules?from=&to=&nodeId=
- POST /planning/schedules
- PATCH /planning/schedules/{id}
- DELETE /planning/schedules/{id}
- GET /planning/calendar?from=&to=&scopeNodeId=

A node can have a broad planned period while child tasks remain unscheduled. A deadline is not equivalent to a planned end.

scopeNodeId on calendar/planned-timeline reads means the selected node plus all transitive primary descendants. Primary hierarchy edges are part of (child source -> parent target) and contains (parent source -> child target); cross-links are excluded. The one-primary-parent invariant applies. User-level availability is independent of hierarchy and must appear in both scoped and unscoped calendar/planned-timeline results; it is never treated as a child of the selected node.

POST /planning/schedules and POST /recurrence/rules require Idempotency-Key (8–128 characters). Persist the key and SHA-256 hash of the normalized request on the created row, with a unique (ownerId, idempotencyKey) constraint. Same key + same payload replays the original resource; same key + different payload returns 409. Keys are scoped independently per endpoint/table. Legacy rows may retain null keys.

## 5. Recurrence contract

A recurrence definition is separate from each generated occurrence.

Definition fields:
- id, nodeId
- frequency: daily, weekly, monthly, custom
- interval
- byWeekday
- localTime (optional)
- timezone
- startDate
- endDate (optional)
- maxOccurrences (optional)
- durationSeconds (optional)
- reminderOffsetSeconds (optional)
- status: active, paused, ended

Occurrence fields:
- id, recurrenceRuleId, nodeId
- scheduledStartAt or scheduledDate
- scheduledEndAt (optional)
- status: pending, in_progress, completed, skipped, dismissed, overdue, rescheduled
- completedAt (optional)
- rescheduledFromOccurrenceId (optional)

Missed occurrences remain individually visible; future occurrences continue. Editing future recurrence must not rewrite completed historical occurrences.

Core endpoints:
- POST /recurrence/rules
- GET /recurrence/rules?nodeId=
- PATCH /recurrence/rules/{id}
- POST /recurrence/rules/{id}/pause
- POST /recurrence/rules/{id}/resume
- GET /recurrence/occurrences?from=&to=&nodeId=&status=
- PATCH /recurrence/occurrences/{id}

Generation must be idempotent for a rule/date/time-zone combination.

Weekday numbering is Monday=0 through Sunday=6. Weekly rules without byWeekday use the weekday of startDate; custom rules require byWeekday and interpret interval as every N weeks anchored to the week containing startDate. Monthly rules are anchored to the day number of startDate, clamped to the final day of shorter months (Jan 31 -> Feb 28/29 -> Mar 31). During a DST fall-back fold, choose the earlier offset (fold=0). During a spring-forward gap, shift forward to the first valid local minute.

## 6. Event contract

Events are append-only. A correction is another event, not an overwrite.

Conceptual fields:

    id: UUID
    userId: UUID
    eventType: string
    entityType: string
    entityId: UUID
    nodeId: UUID | null
    sessionId: UUID | null
    occurrenceId: UUID | null
    occurredAt: UTC datetime
    recordedAt: UTC datetime
    metadata: JSON
    idempotencyKey: string | null

Minimum event families:
- Node lifecycle: created, updated, completed, archived, restored.
- Planning: scheduled, rescheduled, schedule_updated, schedule_cancelled, deadline_changed, availability_created, availability_updated, availability_cancelled.
- Recurrence: recurrence_created, recurrence_modified, occurrence_generated, occurrence_started, occurrence_completed, occurrence_skipped, occurrence_dismissed, occurrence_overdue, occurrence_rescheduled.
- Tracking: session_started, session_paused, session_resumed, session_mode_changed, session_completed, session_corrected, focus_group_created, focus_group_closed.
- Context: context_recorded, next_step_updated, resource_linked.
- Navigation: item_opened only when deliberately instrumented; never interpret as tracking.

Events must be user-scoped and queryable by entity and time range.

## 7. Reminder contract

Reminder definitions reference a one-off schedule or recurrence occurrence. They do not generate recurrence.

Fields:
- id, userId, occurrenceId or scheduleId
- fireAt
- status: scheduled, due, delivered, snoozed, dismissed, cancelled
- snoozedUntil
- deliveryChannel
- idempotencyKey

Core endpoints:
- GET /reminders?status=
- POST /reminders
- POST /reminders/{id}/snooze
- POST /reminders/{id}/dismiss

A date-only occurrence has no delivery instant. A reminder referencing it must supply an explicit fireAt; the system must not infer midnight or another default time. Delivery must be idempotent and retryable. In-app delivery is the first supported channel; provider adapters can add push notifications later.

## 8. Timeline read contracts

### Actual timeline

GET /timeline/actual?from=&to=&timezone=

Returns:
- time-range boundaries,
- assigned session intervals (may overlap),
- mode (focus/background),
- node and hierarchy breadcrumb,
- transitions/events,
- derived unassigned intervals,
- currently open intervals with server timestamp.

### Planning chronology

GET /timeline/planned?from=&to=&scopeNodeId=&includeUnscheduled=

Returns v1 baseline schedules and recurrence occurrences, including. If the proposed availability extension is approved, it must also include user-level availability in scoped results, even though it has no hierarchy node.
- node and breadcrumb,
- planned start/end/deadline,
- status,
- recurrence metadata,
- actual completion state when available.

### Contextual chronology

GET /timeline/contextual/{nodeId}?from=&to=

Returns lifecycle and engagement events for the selected node and relevant descendants.

Timeline endpoints are read models. They do not own or mutate tracking/planning records.

## 9. Analytics contract

Metrics must label their accounting method:
- focus duration,
- background duration,
- gross tracked duration,
- unique elapsed duration,
- unassigned duration,
- planned versus actual duration.

Hierarchy rollups aggregate descendants but must not silently equate summed concurrent duration with unique elapsed time.

## 10. API compatibility

Existing /memory/* routes and response shapes may be retained temporarily as adapters. The new domains should be implemented under their own route prefixes. Do not break the existing frontend until the new UI is ready.

The legacy TimerState { active, paused[] } contract is insufficient for concurrency and must be replaced by a collection-based state response.


## 8. Integration release-candidate notes

The coordinated implementation is assembled on `integration/perosna-release-candidate`. Alembic revision `0004_perosna_domains` explicitly creates the tracking, planning, recurrence, event and reminder tables without replacing legacy memory data. Alembic keeps the historical `0001_initial` metadata isolated so it cannot create post-0003 tables before their dependencies. FastAPI registers all domain routers under `/api/v1`; browser CORS explicitly allows `Idempotency-Key`.

Planning and recurrence state changes call the canonical `record_event` recorder before committing their owning transaction. Occurrence generation and overdue transitions are recorded in the same transaction as the occurrence changes. The event recorder uses a locking/current read after unique-key races so MySQL REPEATABLE READ can recover the committed event.

Availability is included in the planning calendar and planned timeline, including when a node scope is selected. It remains a user-level schedule and is excluded from reminder targets.
