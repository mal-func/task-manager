# FastAPI backend

The alternative CDIS backend implementation: Python 3.12+, FastAPI, SQLAlchemy and Alembic. It is located at **back-end/fastapi/** and implements the same versioned API contract as the Express backend so either React or Vue can use it.

## Stack

- Python 3.12+
- FastAPI and Pydantic Settings
- SQLAlchemy 2 async ORM with MySQL through asyncmy
- Alembic migrations
- JWT access tokens, bcrypt password hashes and SHA-256-hashed opaque refresh tokens
- CSRF double-submit cookies, account lockout, rate limiting and security headers
- Pytest and Ruff

## Local setup

Start the local MySQL service from the repository root:

~~~bash
docker compose -f deployment/compose/compose.dev.yaml up -d --wait
~~~

Then create and activate a virtual environment in **back-end/fastapi**.

macOS/Linux:

~~~bash
cd back-end/fastapi
python -m venv .venv
source .venv/bin/activate
~~~

Windows PowerShell:

~~~powershell
cd back-end/fastapi
python -m venv .venv
.venv\Scripts\Activate.ps1
~~~

Install the project and development dependencies, then configure the environment:

~~~bash
python -m pip install -e ".[dev]"
cp .env.example .env
~~~

In **.env**, set JWT_ACCESS_SECRET to a unique random value of at least 32 characters. The example DATABASE_URL points to the local MySQL service on port 3308. Set CORS_ORIGIN to the frontend's origin.

Apply migrations, seed the database and start the API:

~~~bash
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --port 4000
~~~

Interactive API documentation is available at http://localhost:4000/docs.

## API and security behaviour

The implementation provides the CDIS health, authentication, user, role and demo endpoints. Success and error response envelopes, cookie names and paths, CSRF header, permission keys and safe-user response shape are intended to match Express.

Access tokens are stored in httpOnly cookies. Refresh tokens are random opaque values stored as SHA-256 hashes and rotated on refresh; reuse of a revoked refresh token revokes the user's active sessions. The refresh cookie is scoped to the authentication API path. The readable CSRF cookie must be echoed in X-CSRF-Token for protected state-changing requests.

SlowAPI's default in-memory rate-limit storage is suitable only for a single-process deployment. Multi-worker or multi-instance deployments need shared rate-limit storage or an upstream gateway policy. Configure TRUST_PROXY_HOPS only for proxies you control.

## Commands and tests

Run these from **back-end/fastapi**:

~~~bash
pytest
ruff check .
ruff format --check .   # only when Ruff formatting was enabled
alembic upgrade head
python -m app.seed
~~~

Ruff formatting is optional in the generated project. The CLI can add the Ruff format configuration when the user selects that option.

## Compose and production deployment

The local integrated stack uses **deployment/compose/compose.fastapi.yaml** as an overlay:

~~~bash
cd deployment
CDIS_BACKEND=fastapi ./scripts/e2e-up.sh
~~~

The canonical CI publish job builds and publishes a FastAPI image. The production FastAPI overlay is **deployment/compose/compose.production.fastapi.yaml** and uses BACKEND_IMAGE_FASTAPI from **deployment/compose/.env.production**. The same publish job also publishes Vue, React and Express images. Deploy the selected image pair with:

~~~bash
./scripts/deploy.sh <frontend-version> <backend-version> [react|vue] [express|fastapi]
~~~

The deploy script runs the selected backend's migration/seed job before switching the application version. The FastAPI migration command is Alembic, not Prisma. The Prisma-specific resolve-failed-migration.sh helper does not resolve Alembic migration failures; investigate and recover FastAPI migration state using an Alembic/database procedure appropriate to the failure.

Production deployment still requires real image names, server secrets, a configured server and an enabled self-hosted runner for automatic CD. See [deployment/README.md](../../deployment/README.md).
