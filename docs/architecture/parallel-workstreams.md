# Parallel implementation ownership

Repository: mal-func/task-manager  
Integration branch: integration/perosna-release-candidate

## Agent 0 — Architecture and integration

Owns:
- docs/architecture/**
- app/main.py
- app/core/**
- app/shared/**
- Alembic migrations
- final integration and CI

Deliverables: current-code audit, shared contracts, database/migration plan, route registration and cross-domain integration.

## Agent 1 — Tracking

Owns:
- app/domains/tracking/**
- tracking tests

Must not edit migrations, core/shared, main.py, planning, recurrence, events, reminders, or frontend.

## Agent 2 — Planning and recurrence

Owns:
- app/domains/planning/**
- app/domains/recurrence/**
- planning/recurrence tests

Must not edit migrations, core/shared, main.py, tracking, events, reminders, or frontend.

## Agent 3 — Events and timelines

Owns:
- app/domains/events/**
- app/domains/timeline/**
- event/timeline tests

Must implement against the event and timeline contracts. Must not edit migrations, core/shared, main.py, tracking, planning, recurrence, reminders, or frontend.

## Agent 4 — Reminders

Owns:
- app/domains/reminders/**
- app/workers/reminder_worker.py
- reminder tests

Consumes occurrence contracts from planning/recurrence. Must not implement recurrence or edit migrations/core/shared/main.py.

## Agent 5 — Hierarchy and navigation UI

Current frontend memory feature is concentrated in front-end/react/src/features/dashboard, especially DashboardPage.tsx. The following target feature folders do not yet exist and should be introduced incrementally.

Owns:
- front-end/react/src/features/home/**
- front-end/react/src/features/hierarchy/**
- front-end/react/src/features/explore/**
- front-end/react/src/features/search/**
- front-end/react/src/features/inbox/**
- relevant navigation components and tests

May refactor DashboardPage.tsx and dashboard.module.tsx for navigation and hierarchy composition. Must not implement timer/planning/reminder business logic or edit backend files. Integrate Agent 6 components through documented props/contracts; do not duplicate them.

## Agent 6 — Tracking and planning UI

Target feature folders do not yet exist and should be introduced incrementally.

Owns:
- front-end/react/src/features/tracking/**
- front-end/react/src/features/focus/**
- front-end/react/src/features/planning/**
- front-end/react/src/features/recurrence/**
- front-end/react/src/features/reminders/**
- front-end/react/src/features/timeline/**

Must not edit DashboardPage.tsx, dashboard.module.tsx, shared navigation, or backend files. Build isolated feature components, API clients, hooks, types and tests. Agent 5 or Agent 0 integrates these components into application routes after their interfaces are stable. Uses shared API contracts or mock adapters.

## Shared-file rules

Only Agent 0 edits:
- app/main.py
- Alembic migration files
- shared database configuration and base metadata
- shared auth/dependency infrastructure
- cross-domain shared contracts under app/shared

If an agent needs a shared contract change, it opens an issue/PR comment and waits for coordinator approval. Do not solve conflicts by copying or redefining a shared type.

## Branch names

- feature/perosna-domain-architecture — coordinator
- feature/perosna-concurrent-tracking
- feature/perosna-planning-recurrence
- feature/perosna-events-timeline
- feature/perosna-reminders
- feature/perosna-hierarchy-ui
- feature/perosna-planning-tracking-ui

## Required PR checklist

- Scope limited to owned paths.
- No migration files unless explicitly assigned.
- Unit tests added for domain rules.
- Integration tests added for database/API behaviour.
- Existing API behaviour preserved or adapter documented.
- No destructive changes.
- PR description documents contracts and integration steps.

## Integration order

1. Architecture/contracts.
2. Tracking and planning/recurrence domain foundations.
3. Event recorder and timeline integration.
4. Reminder integration.
5. Frontend workstreams.
6. Full integration, migration tests, frontend tests/build, backend CI.

Frontend agents can work in parallel using mocked responses before backend endpoints are merged.


## Coordinator handoff update (2026-12-08)

The release candidate is assembled on `integration/perosna-release-candidate`. PRs #7–#12 have been merged into that branch after their individual CI checks passed. The coordinator owns the integration migration, model metadata imports, FastAPI router registration, event producer completion, availability alignment and global Tracking/Timeline route exposure. The feature branches remain available for audit; `main` has not been changed by this integration pass.


## Release integration (2026-12-08)

The PerOSna release candidate was merged into `main` as PR #13 (merge commit `9d5929427313c06e48f83486d68898fe26f7e77f`). The merged release includes the six-domain FastAPI architecture, the React hierarchy workspace, concurrent tracking, planning and recurrence, reminders, the event store, global timeline and the React + FastAPI production deployment path.

The release-candidate CI passed frontend lint, unit tests and production build; FastAPI/Ruff and MySQL integration; migration upgrade/downgrade/re-upgrade; concurrent reminder idempotency; production Compose validation; reminder-worker startup; and Playwright browser end-to-end tests. Production image publication is gated on the main-branch CI run.
