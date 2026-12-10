# perOSn API — FastAPI

The FastAPI service is the primary backend for perOSn. It provides cookie-based authentication and APIs for the personal workspace, hierarchy, concurrent time tracking, planning, recurrence, event history, timelines and reminders.

## Stack

- Python 3.12+
- FastAPI and Pydantic Settings
- SQLAlchemy 2 async ORM with MySQL 8 through asyncmy
- Alembic migrations
- JWT access cookies and rotating opaque refresh tokens
- CSRF double-submit protection, account lockout, rate limiting and security headers
- Pytest and Ruff

## Choose a development workflow

For the **complete application**, use the repository-level Docker workflow in the [root README](../../README.md) or [deployment guide](../../deployment/README.md). It builds the frontend and backend together, applies migrations and seeds a sample perOSn workspace.

For backend hot reload, run MySQL in Docker and FastAPI on the host as described below.

## Host-based local setup

Start MySQL from the repository root:

```bash
docker compose -f deployment/compose/compose.dev.yaml up -d --wait
```

Create a virtual environment from this directory.

macOS/Linux/Git Bash:

```bash
cd back-end/fastapi
python -m venv .venv
source .venv/bin/activate
```

Windows PowerShell:

```powershell
cd back-end/fastapi
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Install dependencies and create the environment file:

```bash
python -m pip install -e ".[dev]"
cp .env.example .env
```

Configure `.env`:
- Set `JWT_ACCESS_SECRET` to a unique random value of at least 32 characters.
- The example `DATABASE_URL` connects to local MySQL on port `3308`.
- Set `CORS_ORIGIN=http://localhost:5173` when using the Vite frontend.
- `MYSQL_ALLOW_PUBLIC_KEY_RETRIEVAL=true` is a local MySQL development convenience only. Do not enable it for untrusted or production connections.
- Set `SEED_PEROSN_DEMO_DATA=true` if you want the optional sample hierarchy, tracking history, schedules and recurrence data in addition to the base demo records.

Apply migrations, seed and run the API:

```bash
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --port 4000
```

API documentation: [http://localhost:4000/docs](http://localhost:4000/docs)  
Health endpoint: [http://localhost:4000/health](http://localhost:4000/health)

## Implemented domains

The FastAPI application is a modular monolith. Domain packages share one SQLAlchemy/Alembic database.

| Domain | Responsibility |
|---|---|
| Hierarchy and memory | User-owned nodes and explicit relationships |
| Tracking | Concurrent Focus/Background sessions, focus groups, explicit state transitions, inactivity safeguards and historical corrections |
| Planning | One-off periods, time blocks, deadlines and availability |
| Recurrence | Rules, materialized occurrences, local-time/DST handling and occurrence lifecycle |
| Events | Append-only domain events and idempotent transactional recording |
| Timeline | Actual, planned and contextual chronological read models |
| Reminders | Reminder lifecycle, delivery retries and persisted in-app notifications |

The API is mounted under `/api/v1`. Interactive OpenAPI documentation is available at `/docs` when the service is running.

## Authentication and security

Access and refresh tokens are issued as HTTP-only cookies. Refresh tokens are opaque values stored as hashes and rotated on refresh; reuse of a revoked token revokes the user's active sessions. The readable CSRF cookie must be echoed in `X-CSRF-Token` for protected state-changing requests.

SlowAPI's default in-memory rate-limit storage is suitable only for a single-process deployment. Multi-worker or multi-instance deployments need shared rate-limit storage or an upstream gateway policy. Configure `TRUST_PROXY_HOPS` only for proxies you control.

## Tests and quality checks

Run from `back-end/fastapi/` with the virtual environment active:

```bash
pytest
ruff check .
```

The suite includes SQLite-backed domain/unit tests and MySQL integration coverage. MySQL concurrency tests require an isolated MySQL 8 test database configured through `MYSQL_TEST_DATABASE_URL`; never point this variable at a database containing data you need.

Useful focused commands:

```bash
pytest tests/test_perosn_seed.py
pytest tests/test_reminders_mysql_integration.py
alembic current
alembic history
```

## Docker and production

The integrated local stack combines `deployment/compose/compose.yaml` with `deployment/compose/compose.fastapi.yaml`. Use `deployment/scripts/e2e-up.sh` to build, migrate, seed and start it.

Production uses the FastAPI overlay and pinned images. See [deployment/README.md](../../deployment/README.md) for image publishing, deployment, rollback, health checks and HTTPS. FastAPI migrations are Alembic migrations; the Prisma-specific migration recovery helper applies only to the legacy Express path.
