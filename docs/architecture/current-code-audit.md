# Current code audit

Baseline: main at 5a879ad4e16596dfd2f4f17d0487ba095e95368f

## Backend

### Current structure
- app/models.py contains User, MemoryNode, MemoryRelationship and MemorySession alongside unrelated application/demo models.
- app/schemas.py contains memory node, relationship, session and timer request schemas alongside auth/role schemas.
- app/routers/memory.py contains node CRUD, relationship CRUD, graph/session queries and the complete timer state machine.
- app/main.py directly imports and registers memory.router.
- migrations currently include 0001_initial, 0002_personal_memory and 0003_session_timer_state.

### Existing tracking persistence
MemorySession currently stores:
- node_id (nullable, allowing General / Unassigned)
- started_at and ended_at
- timer_state (active, paused, break, completed)
- state_started_at
- accumulated_seconds
- break_seconds
- break_started_at
- context_before, notes, next_step

This schema models one current active/break timer per user. It does not store independently queryable focus/background segments, focus groups, or an immutable transition history.

### Existing timer behaviour
- GET /memory/timer selects one active/break session, creating General / Unassigned when none exists.
- POST /memory/timer/start pauses the previously selected active/break session and starts or resumes one target session.
- POST /memory/timer/break changes the selected active session to break.
- POST /memory/timer/resume resumes the selected break session.
- POST /memory/timer/stop completes the selected active/break session.
- These handlers use separate selects and updates; no explicit per-user lock/serialization mechanism is visible in the current implementation.
- The current API shape returns one active session and a paused list.

The new design must replace this single-current-session assumption. A new transaction/locking strategy is required to avoid race conditions when concurrent requests start, pause or change the mode of sessions.

### Existing hierarchy
- MemoryNode has a flexible node_type, title, description, JSON properties and status.
- MemoryRelationship stores source, target, relationship_type and properties.
- The router interprets "part of" and "contains" as primary hierarchy relationships and checks for one parent/cycles.
- Other relationship types are explicit graph edges.

Preserve this flexible model initially. Do not force a rigid schema rewrite of node types during the timer/planning work.

## Frontend

### Current structure
The personal-memory experience currently lives under:
- front-end/react/src/features/dashboard/api/memoryApi.ts
- front-end/react/src/features/dashboard/pages/DashboardPage.tsx
- front-end/react/src/features/dashboard/components/
- front-end/react/src/features/dashboard/data/

There are not yet separate feature directories for tracking, planning, reminders, hierarchy, search or timeline. Agents must create their owned feature folders incrementally and extract existing dashboard functionality rather than assuming those folders already exist.

### Current timer client contract
memoryApi.ts declares:
- MemorySession.timerState as active | paused | break | completed
- TimerState as { active: MemorySession; paused: MemorySession[] }
- getTimer polling every 5 seconds
- startTimer(node_id), startBreak(), resumeTimer(), stopTimer()

This contract cannot represent multiple concurrent Focus or Background sessions.

### Current dashboard coupling
DashboardPage.tsx currently combines:
- navigation (Home, Explore, Activities, Timeline, Inbox)
- graph layout and interactions
- node/relationship selection
- creation/editing forms
- activity/task hierarchy presentation
- timer queries and mutations
- recent/home summary presentation

This is a strong reason to extract domain feature modules. Do not replace the whole page in one pass; preserve working graph and creation behaviour while extracting.

### Known behaviour requiring correction
- Home recent activities currently derive from node creation time in the existing implementation rather than recent session use.
- Current timer UI assumes one active session and paused sessions.
- Current timeline UI is not yet a complete historical actual-session timeline or planned chronology.
- Task creation currently does not provide full schedule/recurrence configuration.

## Migration and integration risks

1. Legacy MemorySession records must be backfilled into the new session/segment representation without losing accumulated_seconds or break_seconds.
2. Existing timer endpoints may be used by the current UI; preserve compatibility adapters until the new client ships.
3. app/models.py is imported by migrations and other routers. Moving models must preserve metadata registration and avoid circular imports.
4. Alembic migration files must be coordinated centrally.
5. Current frontend dashboard feature is a shared integration hotspot. Keep Agent 5 and Agent 6 in disjoint new feature directories; only the coordinator should update the route composition/shared navigation when necessary.
6. The app uses UTC-normalised serialization in memory.py, but SQLAlchemy DateTime columns are currently declared without timezone=True. The new schema and database dialect behaviour need explicit tests.
7. Existing GET /memory/timer creates a session as a read side effect. The new GET /tracking/state should be read-only; initialization of tracking boundaries/default state must be an explicit command or idempotent service operation.

## Immediate next engineering decisions

- Adopt session segments as the authoritative duration record.
- Keep session current state as a query-optimised projection.
- Use a per-user transactional serialization strategy for state transitions (e.g. lock the owning user row or a dedicated tracking-state row).
- Treat Unassigned as derived uncovered elapsed time after a user's tracking boundary, not as a competing exclusive session.
- Define focus group membership as optional grouping metadata; multiple sessions may be Focus concurrently.
- Store recurrence in local calendar semantics with an IANA timezone; materialize occurrences idempotently.
- Keep timeline endpoints read-oriented and derive their output from source domains.
