# perOSn architecture

**Status:** implemented modular-monolith architecture, with some legacy compatibility code retained.

## Architecture decision

perOSn runs as one FastAPI application, one React application and one MySQL database. Backend domains are modular packages inside the FastAPI service; they are not separately deployed microservices. Alembic is the single migration system for the FastAPI schema.

The local integrated topology is:

```text
Browser
  |
  v
Apache reverse proxy (:8080)
  |-- / and static assets --> React frontend
  |-- /api/* and /health --> FastAPI (:4000)
                                |
                                v
                             MySQL 8
                                |
                                +--> Reminder worker
```

The browser uses the same origin for the frontend and API. In the Docker build, Vite's API base URL is `/api/v1`; Apache forwards API requests to FastAPI.

## Backend modules

| Module | Owns |
|---|---|
| `app.domains.tracking` | Sessions, focus groups, state transitions, time segments, inactivity review and historical corrections |
| `app.domains.planning` | One-off schedules, deadlines, target durations and user availability |
| `app.domains.recurrence` | Recurrence rules, occurrence generation, exceptions and lifecycle |
| `app.domains.events` | Append-only event model, transactional recorder and event queries |
| `app.domains.timeline` | Actual, planned and contextual timeline read models |
| `app.domains.reminders` | Reminder definitions, due state, delivery attempts and in-app notifications |

User-owned hierarchy nodes and relationships remain part of the existing memory model and API compatibility surface. The architecture is a modular monolith, not a collection of independently deployed services.

## Important invariants

- All user-owned reads and writes are scoped to the authenticated owner.
- Persist instants in UTC. Preserve IANA timezones for user-local schedules and recurrence rules.
- Tracking supports multiple simultaneous Focus and Background sessions. Do not reintroduce an exactly-one-active-context invariant.
- Paused and completed sessions are explicit states. Historical corrections are auditable.
- Unassigned time is derived as the complement of assigned intervals; it is not a mutually exclusive timer.
- Planning describes intent and never starts or mutates actual tracking sessions.
- Recurrence owns local-calendar generation; reminders consume materialized occurrences and do not generate them.
- Domain events are append-only. Corrections are represented by new events rather than rewriting history.
- Mutations that produce events share the same database transaction.

## API composition and persistence

The FastAPI application registers domain routers under `/api/v1`. Domain ORM models are imported before Alembic metadata is assembled. Revision `0004_perosna_domains` provisions tracking, planning, recurrence, event and reminder tables alongside the legacy schema.

The migration revision identifier and deterministic demo-seed idempotency namespaces are stable persistence identifiers. They intentionally remain unchanged when the visible product name changes; do not rename applied Alembic revisions or persisted idempotency keys.

## Frontend

The React application is organized around:
- `src/auth`: cookie-based authentication, sign-in/sign-up and route guards.
- `src/app`: providers and the authenticated application shell.
- `src/features`: home, hierarchy, explore, search, tracking and timeline experiences.
- `src/api`: typed HTTP client, error handling, CSRF and token refresh.
- `src/routes`: public and protected route composition.

The frontend is a client of the versioned API; domain rules belong in FastAPI services, not React components.

## Local verification

```bash
cd deployment
bash ./scripts/e2e-up.sh
```

This builds the React and FastAPI images, starts MySQL, applies Alembic migrations, seeds the local admin and sample workspace, starts the reminder worker and reverse proxy, and waits for the API health endpoint. Open `http://localhost:8080`.

For host-based development and individual test commands, see the root [README](../../README.md), [backend guide](../../back-end/fastapi/README.md) and [frontend guide](../../front-end/react/README.md).
