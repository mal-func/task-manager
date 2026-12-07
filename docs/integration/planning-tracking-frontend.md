> **Current implementation note (2026-12-07):** This file is the initial backend gap analysis captured before the latest UI/API adapter pass. For the current expected request/response contracts, implemented feature checklist, remaining backend prerequisites, fixture inventory, and browser acceptance tests, use [planning-tracking-feature-checklist.md](./planning-tracking-feature-checklist.md). Treat the mismatch descriptions below as historical discovery notes, not as a statement that the current frontend wrappers still send those original payloads.\n\n# Planning and tracking frontend integration contract

Status: integration handoff for frontend PR #11
Frontend branch: `feature/perosna-planning-tracking-ui`
Backend implementation references: PR #7 (tracking), PR #8 (planning/recurrence), PR #9 (events/timeline), PR #10 (reminders)
Shared contract reference: `docs/architecture/domain-contracts.md`

This document records the backend router contracts inspected on the domain PR branches. It does not change feature behaviour. Where a frontend wrapper differs from the backend implementation, the mismatch is called out explicitly; the adapter or owning backend contract must be reconciled before enabling live integration.

All responses below are the payload inside the common success envelope. The shared `apiClient` unwraps `response.data.data`.

## 1. Tracking and focus

### Endpoints

| Method | Path | Backend response payload |
|---|---|---|
| GET | `/tracking/state` | `{ currentFocusGroup, sessions, revision, trackingStartedAt }` |
| GET | `/tracking/sessions?from=&to=&nodeId=&status=` | `{ sessions: Session[] }` |
| POST | `/tracking/sessions/start` | `{ sessionId }` |
| POST | `/tracking/sessions/{id}/pause` | `{ sessionId, transition: "pause" }` |
| POST | `/tracking/sessions/{id}/resume` | `{ sessionId, transition: "resume" }` |
| POST | `/tracking/sessions/{id}/set-mode` | `{ sessionId, transition: "set-mode" }` |
| POST | `/tracking/sessions/{id}/complete` | `{ sessionId, transition: "complete" }` |
| POST | `/tracking/sessions/{id}/correct` | `{ sessionId, corrected: true }` |
| GET | `/tracking/focus-groups/current` | `{ focusGroup: { id, title, startedAt } | null }` |
| GET | `/tracking/focus-groups` | `{ focusGroups: [{ id, title, startedAt, endedAt }] }` |
| POST | `/tracking/focus-groups` | `{ focusGroupId }` |
| POST | `/tracking/focus-groups/{id}/members` | `{ focusGroupId, sessionIds }` |
| DELETE | `/tracking/focus-groups/{id}/members/{sessionId}` | `{ focusGroupId, sessionId, removed: true }` |
| POST | `/tracking/focus-groups/{id}/close` | `{ focusGroupId, closed: true }` |
| GET | `/tracking/metrics?from=&to=` | `{ focusSeconds, backgroundSeconds, grossTrackedSeconds, uniqueElapsedSeconds, unassignedSeconds, unassignedIntervals }` |

The state endpoint currently returns session fields `id`, `nodeId`, `title`, `status`, `startedAt`, `endedAt`, `currentStateSince`, `focusGroupId`, `persistentBackground`, `inactivityReviewRecommended`, and `currentStateElapsedSeconds`. It returns `currentFocusGroup: {id,title} | null`, `revision`, and `trackingStartedAt`. It currently does **not** return `serverNow`, `segments`, or `metrics`; completed sessions are filtered out of this endpoint.

### Request reconciliation

The tracking Pydantic request schemas do not define camel-case aliases:
- Start body uses `node_id`, `title`, `mode`, `focus_group_id`, `persistent_background`.
- Focus group membership body uses `session_ids: string[]` (not `sessionId`).
- Correction body uses `segments: [{ mode, started_at, ended_at }]` and `reason`.
- Idempotency is read from the `Idempotency-Key` HTTP header, not from a JSON `idempotencyKey` property.

Transition responses are identifiers/acknowledgements, not full `{session}` objects. Refresh `GET /tracking/state` or `GET /tracking/sessions` after a successful transition.

Frontend wrapper mismatches currently present:
- It sends `nodeId` / `focusGroupId` rather than snake-case start fields.
- It sends `{sessionId}` rather than `{session_ids:[sessionId]}`.
- It sends correction `startedAt/endedAt` instead of corrected segments.
- It types several acknowledgement responses as `{session}` / `{focusGroup}`.
- It puts idempotency keys in request bodies rather than the expected header.
- `GET /tracking/state` is typed as `focusGroup` / `serverNow`, but the backend currently returns `currentFocusGroup` and no server clock.

## 2. Planning

| Method | Path | Response |
|---|---|---|
| GET | `/planning/schedules?from=&to=&nodeId=` | `{ schedules: Schedule[] }` |
| POST | `/planning/schedules` | `{ schedule: Schedule }` |
| PATCH | `/planning/schedules/{id}` | `{ schedule: Schedule }` |
| DELETE | `/planning/schedules/{id}` | `{ deleted: true, id }` |
| GET | `/planning/calendar?from=&to=&scopeNodeId=&includeUnscheduled=` | `{ from, to, schedules, unscheduledNodes }` |

Schedule response fields include `id`, `nodeId`, `scheduleKind`, `plannedStartAt`, `plannedEndAt`, `plannedStartDate`, `plannedEndDate`, `deadlineAt`, `targetDurationSeconds`, `timezone`, `status`, `createdAt`, and `updatedAt`.

Create body uses camel-case aliases: `nodeId`, `scheduleKind`, date/time boundary fields, `deadlineAt`, `targetDurationSeconds`, `timezone`. Schedule kind can be `period`, `time_block`, `deadline`, or `availability` (availability is user-level, with no nodeId). Time-only instants require an explicit UTC offset; date-only boundaries use `plannedStartDate/plannedEndDate`.

Frontend delete typing expects `{success:boolean}`; backend returns `{deleted,id}`. The current UI list response shape otherwise aligns, but its Schedule type omits date-only boundaries and status.

## 3. Recurrence

| Method | Path | Response |
|---|---|---|
| POST | `/recurrence/rules` | `{ rule }` |
| GET | `/recurrence/rules?nodeId=` | `{ rules: Rule[] }` |
| PATCH | `/recurrence/rules/{id}` | `{ rule }` |
| POST | `/recurrence/rules/{id}/pause` | `{ rule }` |
| POST | `/recurrence/rules/{id}/resume` | `{ rule }` |
| GET | `/recurrence/occurrences?from=&to=&nodeId=&status=` | `{ occurrences: Occurrence[] }` |
| PATCH | `/recurrence/occurrences/{id}` | `{ occurrence }` |

Rule fields: `id`, `nodeId`, `frequency`, `interval`, `byWeekday`, `localTime`, `timezone`, `startDate`, `endDate`, `maxOccurrences`, `durationSeconds`, `reminderOffsetSeconds`, `status`.

Occurrence fields: `id`, `recurrenceRuleId`, `nodeId`, `scheduleId`, `occurrenceKey`, `scheduledDate`, `scheduledStartAt`, `scheduledEndAt`, `deadlineAt`, `status`, `completedAt`, `rescheduledFromOccurrenceId`.

Occurrence PATCH supports status `in_progress`, `completed`, `skipped`, `dismissed`, or rescheduling fields. It does not accept `rescheduled` as a status; a reschedule is a replacement occurrence and returns `rescheduledFromOccurrenceId`. The UI's status selector should not offer `rescheduled` as a PATCH status.

## 4. Reminders and notifications

| Method | Path | Response |
|---|---|---|
| GET | `/reminders?status=` | `{ reminders: Reminder[] }` |
| POST | `/reminders` | `{ reminder }` |
| PATCH | `/reminders/{id}` | `{ reminder }` |
| POST | `/reminders/{id}/snooze` | `{ reminder }` |
| POST | `/reminders/{id}/dismiss` | `{ reminder }` |
| GET | `/reminders/notifications?unreadOnly=&limit=` | `{ notifications: Notification[] }` |
| POST | `/reminders/notifications/{id}/read` | `{ notification }` |

Reminder response fields: `id`, `occurrenceId`, `scheduleId`, `fireAt`, `status`, `snoozedUntil`, `deliveryChannel`, `notification`, `createdAt`. The nested notification has `title`, `body`, `data`, `createdAt`, `readAt`, and `dismissedAt`. Target data in `notification.data` contains `nodeTitle`, `nodeId`, target schedule/occurrence details and `durationSeconds`.

Create requires exactly one of `occurrenceId` or `scheduleId`, and exactly one of `fireAt` or `offsetSeconds`; optional `timezone`, `deliveryChannel`, and `idempotencyKey` are supported. Snooze requires exactly one of `snoozeUntil` or `durationSeconds`.

Frontend mismatches:
- Current reminder view expects top-level `taskTitle`, `parentTitle`, and `durationSeconds`; map from target notification data or resolve against schedule/occurrence data.
- Current snooze wrapper sends `minutes`; backend expects `durationSeconds` or `snoozeUntil`.
- Current create wrapper is adequate only when a valid occurrenceId/scheduleId and fireAt are provided.
- Reschedule should use PATCH on the existing reminder with a new `fireAt` (and optional status), rather than creating a second reminder then dismissing the first.

## 5. Actual and planned timeline read models

### Actual

`GET /timeline/actual?from={ISO-instant}&to={ISO-instant}`

The backend requires both boundaries to include explicit UTC offsets. The response is:
- `from`, `to`, `asOf`
- `intervals[]`: `id`, `sessionId`, `nodeId`, `title`, `nodeType`, `breadcrumb[]`, `mode`, `start`, `end`, `originalStart`, `originalEnd`, `isOpen`
- `pausedIntervals[]`: `sessionId`, `start`, `end`, `kind`
- `unassignedIntervals[]`: `start`, `end`
- `events[]`: `id`, `eventType`, `entityType`, `entityId`, `nodeId`, `sessionId`, `occurredAt`, `recordedAt`, `metadata`

The current frontend sends date-only strings and expects `serverNow`, `startedAt`, `endedAt`, and `nodeTitle`. Normalize `asOf` to the UI's clock field if required and map `start/end/title` to the presentation contract. Do not discard `pausedIntervals` or `unassignedIntervals`.

### Planned

`GET /timeline/planned?from={ISO-instant}&to={ISO-instant}&scopeNodeId=&includeUnscheduled=`

Response: `{ from, to, schedules, occurrences, unscheduledNodes }`.
Schedules and occurrences are distinct collections. Both include a nested `node` with `id`, `type`, `title`, and `breadcrumb`. Schedule records contain planned boundaries/deadlines/target duration/timezone/status. Occurrences contain scheduled date/instants, deadline, recurrence metadata and completion status. Unscheduled nodes contain `id`, `type`, and `title`.

The current frontend expects a flattened `items[]` and `unscheduled[]`. Flatten only in a read-model adapter and preserve itemType/kind distinctions. Do not merge these planned records into the actual intervals collection.

## 6. Mock fixtures

The only explicit mock adapter in the feature branch is `front-end/react/src/features/tracking/testing/mockData.ts`, re-exported from `testing/index.ts`. It is a test/development fixture; the production workspace currently calls the five live API wrappers. No production mock adapter needs swapping out.

## 7. Timer recovery and state requirements

- Reload: fetch persisted `/tracking/state`; reconstruct elapsed time from authoritative segment/current-state timestamps.
- Tab hidden/visible: re-anchor the display clock and refetch server state on visibility/focus.
- Network reconnect: refetch `/tracking/state` and re-anchor to the returned server timestamp.
- Periodic refresh: retain the current 30-second tracking-state refresh as a reconciliation safety net.
- The tracking state endpoint should include a server-generated `serverNow`; do not use the browser wall clock as the authoritative reference.
- Paused sessions retain their historical segment duration but do not accrue new time.
- Completed sessions are absent from current state and must be obtained from `GET /tracking/sessions?status=completed` for history/review.
- Focus, Background and Paused remain individual session states. Multiple sessions may be Focus concurrently. Completed is terminal. Unassigned time is the complement of assigned intervals, never a competing timer.

The current frontend's `useServerClock` and React Query setup provide a starting point, but server-clock recovery after reload/suspension/reconnection has not yet been proven by browser integration tests. Also note the app-wide QueryClient currently sets `refetchOnWindowFocus: false`; the tracking query opts back in explicitly.

## 8. Route composition ownership

The workspace is exported as `PlanningTrackingWorkspace` from `features/tracking`. It is intentionally not registered in the application route tree by this feature PR.

Agent 0 owns final route composition. The current `protectedRoutes.tsx` builds routes from `featureModules`, and `routeConfig.ts` defines route segments. Agent 0 should coordinate the route/module registration and Agent 5's navigation handoff. Agent 6 should not edit Home, hierarchy, search, `protectedRoutes.tsx`, `routeConfig.ts`, or shared navigation.

## 9. Integration acceptance checklist

- [ ] Align tracking request casing, idempotency headers, correction payload and acknowledgement response types.
- [ ] Add/confirm serverNow in tracking state and normalize currentFocusGroup.
- [ ] Add completed-session history query and preserve paused/completed duration semantics.
- [ ] Align schedule delete response and support date-only schedule fields.
- [ ] Remove rescheduled from occurrence status choices; use reschedule fields.
- [ ] Normalize reminder target display fields and durationSeconds snooze payload.
- [ ] Normalize actual timeline instant parameters and start/end/title/asOf response fields.
- [ ] Flatten planned schedules/occurrences only in a dedicated planning read-model adapter.
- [ ] Browser-test reload, tab suspension, offline/online recovery and concurrent sessions.
- [ ] Agent 0 registers the workspace route and coordinates navigation with Agent 5.
- [ ] Keep actual tracking timeline and planned chronology separate end-to-end.

## 10. Additional focus-group UI constraints found during cross-check

The tracking service enforces that only sessions whose current status is `focus` can join a focus group. It also removes a session's current group membership when that session changes away from Focus (including pause). The current FocusGroupPanel still renders an "Add to focus group" action for paused sessions; that action must be hidden or disabled for Paused rows.

The current workspace start callback attaches the current focusGroupId for both Focus and Background starts. The backend rejects a Background session with a focusGroupId. Pass the current group only for Focus starts.

The current `/tracking/state` response's `currentFocusGroup` only contains `id` and `title`, not `sessionIds`. FocusGroupPanel uses `sessionIds` to decide whether to show Add or Remove membership actions. Agent 0 should either extend the state/current-group response with current member IDs or have the adapter fetch the current group membership from a suitable endpoint before rendering controls.

Paused sessions are correctly represented as a distinct state, but the current state payload does not include segment history, and the UI does not show their accumulated duration. The tracking history/metrics contract should supply that duration if the paused row is expected to display it.

Completed is a terminal backend state and is intentionally excluded from `/tracking/state`. The current workspace therefore does not render completed sessions; use `GET /tracking/sessions?status=completed` for historical completed-session presentation. The current `elapsedSeconds` helper returns zero for completed sessions, so it must not be reused to render their historical duration without a segment-aware history response.

These are concrete compatibility issues surfaced by comparing the UI controls with the tracking service transition/membership rules. They should be handled as integration corrections before the UI is enabled against the live API.

The tracking state payload also supplies `inactivityReviewRecommended` per session, and the endpoint accepts `inactivity_threshold_seconds` (default 3600). The frontend currently recomputes review eligibility with a hard-coded four-hour threshold in `sessionReviewCandidates`. This duplicates the backend safeguard and disagrees with its default. The UI should render the backend recommendation rather than independently deciding when a session needs review. If the user acknowledges a review, use `POST /tracking/sessions/{id}/review` (response `{sessionId, reviewed:true}`); this endpoint is distinct from historical correction.

