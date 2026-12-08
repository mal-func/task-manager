# Planning and tracking: live backend verification record

**Frontend branch:** `feature/perosna-planning-tracking-ui`  
**Frontend PR:** [#11](https://github.com/mal-func/task-manager/pull/11)  
**Verification date:** 2026-12-08  
**Disposition:** NOT APPROVED — live browser scenarios were not run because there is no integrated/deployed backend represented by the current repository state.

## Environment and evidence boundary

The backend workstreams are available only as separate, open pull requests:

| Agent | PR | Head branch | State | Scope |
|---|---:|---|---|---|
| Agent 1 | [#7](https://github.com/mal-func/task-manager/pull/7) | `agent/perosna-tracking-engine` | Open, unmerged | Tracking engine/API |
| Agent 2 | [#8](https://github.com/mal-func/task-manager/pull/8) | `agent/perosna-planning-recurrence` | Open, unmerged | Planning and recurrence API |
| Agent 3 | [#9](https://github.com/mal-func/task-manager/pull/9) | `feature/perosna-events-timeline` | Open, unmerged | Events and timeline API |
| Agent 4 | [#10](https://github.com/mal-func/task-manager/pull/10) | `agent/perosna-reminders-implementation` | Open, unmerged | Reminders API and worker |

These branches have different base branches and are not an integrated deployable application. No staging/base URL, live credentials, browser session, or browser automation runner is available in this task environment. GitHub CI executes automated component/backend tests; it does not exercise the requested authenticated browser scenarios against a deployed service.

Therefore this record contains **source-level contract inspection and explicit NOT RUN results**, not fabricated browser evidence. No HTTP response captures, session IDs, screenshots, videos, or live timestamps are claimed.

## Seven required browser scenarios

| # | Scenario | Browser result | Backend evidence / blocker |
|---|---|---|---|
| 1 | Multiple Focus sessions plus Background session survive reload | **NOT RUN** | Agent 1's current `GET /tracking/state` omits `serverNow`; its session objects omit `segments`. Frontend correctly fails closed when serverNow is absent. |
| 2 | Paused duration remains stable while other sessions continue | **NOT RUN** | Agent 1's state/session projections omit segment history. Without segments, paused accumulated duration cannot be reconstructed. UI now displays “Segment history unavailable” rather than a false zero. |
| 3 | Completed sessions retain final segment history | **NOT RUN** | `GET /tracking/sessions?status=completed` returns the same projection without segments. UI does not present a fabricated duration; it displays “Segment history unavailable”. |
| 4 | Tab/device suspension and reconnection re-anchor from fresh serverNow | **NOT RUN** | Frontend uses a monotonic interpolation clock and React Query focus/reconnect refetch. Agent 1's current state response has no serverNow, so re-anchoring cannot be demonstrated or pass acceptance. |
| 5 | Offline mutations do not report success; reconnect refetches authoritative state | **NOT RUN** | Source inspection: mutations are non-optimistic and errors flow to the mutation error banner; queries opt into reconnect refetch. No browser/network interception run against the integrated API. |
| 6 | Historical correction updates metrics and actual timeline | **NOT RUN** | Agent 1 persists correction overlays; its metrics service applies the latest correction. Agent 3's actual timeline reconstruction also reads correction overlays. This is source evidence only; request-level end-to-end behavior is not tested. |
| 7 | Planned items never appear as actual intervals | **NOT RUN** | Frontend uses separate `/timeline/actual` and `/timeline/planned` requests and distinct read models. Agent 3's server handlers are separate, but no integrated browser run was performed. |

## Confirmed backend request/response contracts from Agent 1–4 source

The following is a source inspection of each PR head, not a claim that these endpoints are live or mounted.

### Agent 1 — tracking (PR #7)

Routes are prefixed `/tracking`. JSON aliases accept camelCase and Python field names.

- `GET /tracking/state` currently returns:
  ```json
  {
    "currentFocusGroup": {"id": "group-id", "title": "Research"},
    "sessions": [{
      "id": "session-id", "nodeId": "node-id", "title": "Read",
      "status": "focus", "startedAt": "2026-12-08T10:00:00+00:00",
      "endedAt": null, "currentStateSince": "2026-12-08T10:00:00+00:00",
      "focusGroupId": "group-id", "persistentBackground": false,
      "inactivityReviewRecommended": false, "currentStateElapsedSeconds": 120
    }],
    "revision": 1,
    "trackingStartedAt": "2026-12-08T10:00:00+00:00"
  }
  ```
  **Missing required fields:** `serverNow`, per-session `segments`, and current group `sessionIds`.
- `GET /tracking/sessions?from=&to=&nodeId=&status=` returns `{sessions: Session[]}` using the same projection. It does not return segment history. Completed sessions are included by this route's status filter; they are filtered out of `/state`.
- `POST /tracking/sessions/start`: accepts `{nodeId?, title?, mode?, focusGroupId?, persistentBackground?}` (also snake_case aliases); returns `{sessionId}`.
- `POST /tracking/sessions/{id}/pause`, `/resume` with `{mode}`, `/set-mode` with `{mode}`, and `/complete`: return `{sessionId, transition}`.
- `POST /tracking/sessions/{id}/correct`: accepts `{segments:[{mode,startedAt,endedAt}], reason}`; returns `{sessionId, corrected:true}`.
- `POST /tracking/sessions/{id}/review`: returns `{sessionId, reviewed:true}`.
- `POST /tracking/focus-groups`: accepts `{title}`; returns `{focusGroupId}`.
- `GET /tracking/focus-groups`: returns `{focusGroups:[{id,title,startedAt,endedAt}]}`; no current-group endpoint is implemented.
- `POST /tracking/focus-groups/{id}/members`: accepts `{sessionIds:[...]}` (also `session_ids`); returns `{focusGroupId,sessionIds}`.
- `DELETE /tracking/focus-groups/{id}/members/{sessionId}`: returns `{focusGroupId,sessionId,removed:true}`.
- `POST /tracking/focus-groups/{id}/close`: returns `{focusGroupId,closed:true}`.
- `GET /tracking/metrics?from=&to=`: returns `focusSeconds,backgroundSeconds,grossTrackedSeconds,uniqueElapsedSeconds,unassignedSeconds,unassignedIntervals,asOf`.

**Agent 1 action required:** add server-generated `serverNow` from the same snapshot instant used for `currentStateElapsedSeconds`, and ordered segment history to both state and history projections. Confirm group membership can be derived from sessions' `focusGroupId` (the frontend now does this). The current Focus group response is only `id,title`.

### Agent 2 — planning and recurrence (PR #8)

- `GET /planning/schedules?from=&to=&nodeId=` → `{schedules: Schedule[]}`.
- `POST /planning/schedules` → `{schedule}`; requires an `Idempotency-Key` header (8–128 chars).
- `PATCH /planning/schedules/{id}` → `{schedule}`.
- `DELETE /planning/schedules/{id}` → `{deleted:true,id}` (soft-cancels the schedule).
- Schedule request/response fields are camelCase aliases: `nodeId,scheduleKind,plannedStartAt,plannedEndAt,plannedStartDate,plannedEndDate,deadlineAt,targetDurationSeconds,timezone,status`. Node schedule kinds are `period`, `time_block`, `deadline`; `availability` is user-level and uses `nodeId=null`.
- `GET /recurrence/rules?nodeId=` → `{rules: Rule[]}`.
- `POST /recurrence/rules` → `{rule}`; requires an `Idempotency-Key` header (8–128 chars).
- `PATCH /recurrence/rules/{id}`, `POST /recurrence/rules/{id}/pause`, `POST /recurrence/rules/{id}/resume` → `{rule}`.
- `GET /recurrence/occurrences?from=YYYY-MM-DD&to=YYYY-MM-DD&nodeId=&status=` → `{occurrences: Occurrence[]}`. These boundaries are dates, not instants.
- `PATCH /recurrence/occurrences/{id}` accepts either a valid status (`in_progress`, `completed`, `skipped`, `dismissed`) or rescheduling fields (`scheduledDate`, `scheduledStartAt`, `scheduledEndAt`, `deadlineAt`), not both in one request. Rescheduling creates a replacement occurrence and returns `{occurrence,rescheduledFromOccurrenceId}`.

Frontend adapters now send required planning/recurrence creation idempotency headers. Custom recurrence weekday selection is exposed because the backend requires non-empty `byWeekday` for custom rules.

### Agent 3 — events and timeline (PR #9)

- `GET /timeline/actual?from={offset-aware instant}&to={offset-aware instant}` → `{from,to,asOf,intervals,pausedIntervals,unassignedIntervals,events}`.
- Actual interval fields include `id,sessionId,nodeId,title,nodeType,breadcrumb,mode,start,end,originalStart,originalEnd,isOpen`.
- Paused interval fields include `sessionId,start,end,kind`; unassigned intervals include `start,end`.
- `GET /timeline/planned?from={offset-aware instant}&to={offset-aware instant}&scopeNodeId=&includeUnscheduled=` → `{from,to,schedules,occurrences,unscheduledNodes}`.
- Planned schedule/occurrence items contain nested `node` metadata and date/instant boundaries. They are not actual tracking intervals.
- `GET /timeline/contextual/{nodeId}?from=&to=` is a separate contextual read.

The frontend adapter maps these into separate actual and planned view models. Source review found the field mappings consistent with Agent 3's current code.

### Agent 4 — reminders (PR #10)

- `GET /reminders?status=` → `{reminders: Reminder[]}`.
- `POST /reminders` requires an `Idempotency-Key` header (8–128 chars), accepts exactly one `scheduleId` / `occurrenceId` and one `fireAt` / `offsetSeconds`; returns `{reminder}`.
- `PATCH /reminders/{id}` accepts `fireAt` or status `scheduled` / `cancelled`; returns `{reminder}`.
- `POST /reminders/{id}/snooze` requires an `Idempotency-Key` header (8–128 chars), accepts exactly one `snoozeUntil` / `durationSeconds`; returns `{reminder}`.
- `POST /reminders/{id}/dismiss` → `{reminder}`.
- `GET /reminders/notifications?unreadOnly=&limit=` → `{notifications: Notification[]}`.
- `POST /reminders/notifications/{id}/read` → `{notification}`.
- Reminder statuses include `scheduled,due,snoozed,delivered,dismissed,cancelled,failed`. Read/unread is represented by notification `readAt`, not a notification status.
- Reminder response contains target IDs and an optional delivered notification; it does not expose target title until notification data exists. The frontend resolves scheduled reminder titles from loaded schedule/occurrence lists.
- Agent 4's README requires a separate worker process and a migration; neither is deployed by this frontend PR.

Frontend reminder create and snooze now send the required `Idempotency-Key` header; the request bodies contain only reminder command fields.

## Source-level fixes made during this audit

- Focus group membership is derived from each returned session's `focusGroupId`, because Agent 1's current group payload has no `sessionIds`.
- Removed the unused wrapper for nonexistent `GET /tracking/focus-groups/current`.
- Schedule and recurrence creation now send the required `Idempotency-Key` headers.
- Reminder create and snooze send the required `Idempotency-Key` header; their JSON bodies contain only command fields.
- Custom recurrence now exposes weekday controls; weekly/custom rules require selected days.
- Failed reminder status is represented.
- Paused/completed duration is not rendered as zero when segment history is absent.
- Scheduled reminder titles are resolved from loaded schedule/occurrence records.

## Required next steps before approval

1. Agent 1 adds `serverNow` and segment history to state/session responses and confirms current group membership semantics.
2. Integrate Agents 1–4 and Agent 3 timeline into one backend deployment, including migrations, router registration and the reminder worker.
3. Provide a staging URL and test account/session with representative hierarchy nodes.
4. Run the seven browser scenarios above against that deployment; attach browser trace/network evidence, server response snapshots, and resulting DB/API state to PR #11.
5. Verify CI on the final frontend head after the adapter/test changes in this audit.

## Test doubles

The only explicit mock fixture adapter remains `front-end/react/src/features/tracking/testing/mockData.ts`, re-exported by `testing/index.ts`. It is test/development-only and is not used as evidence for any scenario in this record.
