# PerOSna backend architecture

Status: proposed implementation contract  
Baseline: main at 5a879ad4e16596dfd2f4f17d0487ba095e95368f

## Architecture decision

Use a modular monolith: one FastAPI deployment, one SQL database, one SQLAlchemy metadata/migration system, and domain-owned packages. Do not split into microservices.

The current application is not domain-modular:
- SQLAlchemy entities are centralised in app/models.py.
- Pydantic contracts are centralised in app/schemas.py.
- Personal-memory CRUD, graph queries, sessions and timer transitions live in app/routers/memory.py.
- app/main.py registers routers.
- The React memory experience is concentrated in features/dashboard, including a large DashboardPage.tsx.

Refactor incrementally. Preserve authentication, users, role/permission infrastructure, deployment configuration, and existing memory data. Do not rewrite unrelated parts.

## Target backend layout

    app/
      main.py
      core/                 # infrastructure only
      shared/               # cross-domain primitives
      domains/
        hierarchy/          # nodes, parentage, explicit relationships
        tracking/           # sessions, focus groups, transitions, time
        planning/           # planned periods, deadlines, target durations
        recurrence/         # recurrence rules and occurrences
        events/              # append-only event history and recorder
        reminders/           # reminder state and delivery orchestration
        timeline/            # read models joining events, sessions and schedules
        search/              # global and contextual search
        analytics/           # duration and schedule aggregations
        context/             # session context and re-entry information
      workers/               # scheduled jobs calling domain services
    migrations/
    tests/

Each domain may contain models.py, schemas.py, repository.py, service.py, router.py, and focused modules for complex rules. Do not create empty files just to match the diagram.

## Domain ownership

| Domain | Owns | Must not own |
|---|---|---|
| hierarchy | Memory nodes, hierarchy parentage, explicit graph relationships | Timer durations, recurrence generation |
| tracking | Sessions, focus groups, state transitions, interval accounting | Planned dates, notification delivery |
| planning | Planned periods, deadlines, target duration, schedule comparison | Actual session state |
| recurrence | Recurrence definitions, occurrence generation and exceptions | Reminder delivery |
| events | Event schema, append-only recording/querying | Mutable current state of other domains |
| reminders | Reminder definitions, due state, delivery and retries | Recurrence calculation |
| timeline | Read/query models for actual, planned and contextual chronology | Owning source-of-truth domain records |
| search | Global and scoped retrieval | Duplicating domain business rules |
| analytics | Aggregations and derived metrics | Writing tracking transitions |
| context | Context notes, accomplishments, next steps and re-entry data | Session lifecycle |

## Dependency direction

- Routers call domain services.
- Services call their own repositories and explicit interfaces from other domains.
- Domain services record events through the events recorder interface.
- Timeline and analytics are read-oriented consumers of domain data/events.
- Workers call services; they do not directly mutate domain tables.
- Avoid circular imports. Shared types belong in app/shared only when genuinely cross-domain.
- main.py is composition and registration only.

## Shared infrastructure

Keep the existing database, authentication and security implementation. Move infrastructure into core only as a controlled refactor; do not change authentication behaviour as part of the timer redesign.

Alembic remains centrally owned. Domain agents may propose model changes but must not independently edit migration history.

## Integration rules

1. Each agent works on a dedicated branch.
2. No agent edits another agent's domain.
3. Agent 0 owns main.py, shared core, Alembic migrations, and final route registration.
4. New domain code must not depend on import side effects.
5. Keep compatibility adapters for existing /memory/* routes until frontend migration is complete.
6. Every transition that changes user-visible state is transactional and idempotent where retries are possible.
7. All user-owned queries scope by authenticated user ID.
8. Use UTC timestamps in persistence; retain IANA timezone for user-local schedules and recurrence.

## Migration strategy

1. Introduce domain modules without moving all existing models in one destructive change.
2. Add new tables and nullable/compatible columns through Alembic.
3. Backfill legacy session state into the new representation.
4. Dual-read or provide compatibility serializers while old endpoints remain.
5. Switch frontend/API consumers.
6. Remove legacy timer fields/routes only after compatibility and data migration are verified.

Do not rename or drop memory_sessions or its current columns in the first migration. Existing data must remain recoverable.

## Current implementation audit

At the baseline commit:
- MemoryNode, MemoryRelationship, and MemorySession are in app/models.py.
- MemorySession stores timer_state, state_started_at, accumulated_seconds, break_seconds, and break_started_at.
- The frontend API declares a single active session plus paused[] in TimerState.
- memoryApi.getTimer() polls the existing timer endpoint.
- DashboardPage.tsx owns navigation, graph, forms, activity detail, and timer UI in one component.
- app/main.py directly registers memory.router.

This baseline does not support concurrent focus sessions or independent planning/recurrence domains. The new contracts supersede the old single-active timer semantics.
