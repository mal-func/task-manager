# Tracking persistence and migration contract

This document is the schema handoff for Agent 0. The ORM in
`app.domains.tracking.models` is authoritative for the tracking projection.
The tracking domain intentionally uses a separate `tracking_session_state`
table rather than adding current-state columns to `memory_sessions`.

## Source-of-truth split

- `memory_sessions` remains the stable session identity/legacy compatibility
  record: id, ownerId, nodeId, title, startedAt, endedAt, context fields and
  legacy timer columns. New tracking sessions write inert legacy timer values
  (`timerState="completed"`, no legacy stateStartedAt) so old timer routes
   do not treat them as legacy running timers.
- `tracking_session_state` is the sole current tracking-state projection.
  Do **not** also add `currentStatus`, `currentStateSince`, or
  `focusGroupId` columns to `memory_sessions`; that would create two
  competing projections.
- `tracking_session_segments` is the source of elapsed Focus/Background
  intervals. Open intervals have `endedAt=NULL`.
- `tracking_session_corrections` is an append-only correction overlay over
  original segments. It is not a second event log.
- `domain_events` is the sole canonical transition/audit event store and is
  owned by the events integration.

## Required tables and columns

| Table | Columns / constraints |
|---|---|
| `tracking_session_state` | `sessionId` PK/FK → `memory_sessions.id` (CASCADE); `ownerId` FK → `users.id` (CASCADE); `status` varchar(20) NOT NULL; `currentStateSince` nullable datetime; `focusGroupId` nullable FK → `tracking_focus_groups.id` (SET NULL); `persistentBackground` bool NOT NULL default false; `inactivityReviewedAt` nullable datetime; `revision` integer NOT NULL default 0; indexes: `ownerId` and (`ownerId`, `status`). |
| `tracking_session_segments` | `id` PK; `ownerId` FK → users; `sessionId` FK → memory_sessions; `mode` varchar(20); `startedAt` datetime NOT NULL; `endedAt` nullable datetime; `createdAt` datetime; indexes: `ownerId`, `sessionId`, (`ownerId`, `startedAt`, `endedAt`), and (`sessionId`, `startedAt`). At most one open segment per session; service enforces this under the user lock. |
| `tracking_focus_groups` | `id` PK; `ownerId` FK → users; nullable `title` varchar(160); `startedAt` NOT NULL; nullable `endedAt`; `createdAt`; indexes: `ownerId` and (`ownerId`, `endedAt`). |
| `tracking_focus_group_memberships` | `id` PK; `ownerId` FK → users; `focusGroupId` FK → tracking_focus_groups; `sessionId` FK → memory_sessions; `joinedAt` NOT NULL; nullable `leftAt`; indexes: `ownerId`, `focusGroupId`, `sessionId`, (`focusGroupId`, `leftAt`), and (`sessionId`, `leftAt`). |
| `user_tracking_state` | `userId` PK/FK → users; nullable `trackingStartedAt`; nullable `currentFocusGroupId` FK → tracking_focus_groups (SET NULL); `revision` integer NOT NULL default 0; `updatedAt` datetime. This is the per-user InnoDB serialization row. |
| `tracking_session_corrections` | `id` PK; `ownerId` FK → users; `sessionId` FK → memory_sessions; `reason` text NOT NULL; `segments` JSON NOT NULL; `correctedAt` datetime NOT NULL; indexes: `ownerId`, `sessionId`, and (`sessionId`, `correctedAt`). |

Use the repository's UUID-string convention, UTC datetimes, and MySQL-compatible
index/foreign-key syntax. Preserve the ORM's exact physical column names and
nullability/defaults. The MySQL concurrency suite expects InnoDB
`REPEATABLE-READ`.

## Transaction and recovery requirements

1. Lock the owning `users` row, then `user_tracking_state` with
   `SELECT ... FOR UPDATE` and refresh the ORM identity map.
2. In one transaction, mutate `tracking_session_state`, segments,
   memberships/groups, and append the matching `domain_events` event.
3. Never impose a one-active-session-per-user constraint. Multiple Focus and
   Background sessions may be open simultaneously.
4. A process restart must recover active/paused/completed status, open segment
   boundaries, memberships, correction overlays and metrics from these tables;
   no in-memory timer is authoritative.
5. Do not add a timer row or session for unclassified gaps. Unassigned duration
   is derived as the complement of the union of assigned intervals.

## Verification evidence and release gate

- PR #7's MySQL race test exercises row-lock serialization and concurrent
  requests under MySQL 8 InnoDB REPEATABLE-READ.
- The API restart test creates a session, disposes the first engine/application
  context, constructs a fresh FastAPI app and SQLAlchemy engine, then reads the
  session through `GET /tracking/state` against MySQL.
- Migration acceptance must create these six tracking tables and run that
  restart test against the migrated schema. The migration must not create
  duplicate current-state fields on `memory_sessions`.
