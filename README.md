# perOSn

**perOSn is a personal operating system for organising life, connecting the things you do, and understanding how you spend your time.**

It brings life areas, activities, tasks, actual time, plans, recurring work and personal history into one workspace. The application is in active development; this repository contains the React + FastAPI implementation and its local integrated runtime.

## What it does

- **Organise:** build a hierarchy of life areas, activities and tasks, with explicit relationships between things.
- **Track:** record concurrent Focus and Background sessions, pause and resume work, group related sessions, and correct historical intervals.
- **Understand time:** inspect actual and planned timelines, including overlaps and unclassified gaps rather than treating unassigned time as another timer.
- **Plan:** create periods, time blocks and deadlines; define recurring work and manage generated occurrences.
- **Remember:** retain chronological events and session history; create reminders and receive in-app notifications.
- **Explore:** navigate your workspace through home, hierarchy, search and activity views.

## Technology

| Layer | Implementation |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS |
| Backend | FastAPI, Python 3.12+, SQLAlchemy 2 |
| Database | MySQL 8 / InnoDB |
| Migrations | Alembic |
| Authentication | HTTP-only access/refresh cookies, CSRF protection, rotating refresh tokens |
| Background work | Dedicated reminder worker |
| Tests | Pytest, Ruff, Vitest, Playwright |

The supported local application stack is **React + FastAPI + MySQL**. Some CDIS-era infrastructure names and compatibility files remain for technical continuity; they are not the product name or the recommended application entry point.

## Run the complete application locally

### Requirements

- Docker Desktop with its Linux container engine running
- Git
- On Windows: Git Bash or WSL with Docker Desktop integration
- A free local port 8080

### 1. Configure the local environment

From the repository root:

```bash
cp deployment/env/production.env.example deployment/compose/.env
```

On PowerShell:

```powershell
Copy-Item deployment/env/production.env.example deployment/compose/.env
```

Edit `deployment/compose/.env`. Set distinct local values for `DB_PASSWORD`, `DB_ROOT_PASSWORD`, and `JWT_ACCESS_SECRET` (at least 32 random characters). Keep `PUBLIC_ORIGIN=http://localhost:8080`.

Do not commit this file. It is gitignored. The example values are placeholders, not working secrets.

### 2. Build, migrate, seed and start

From the repository root, in Git Bash/WSL:

```bash
cd deployment
bash ./scripts/e2e-up.sh
```

The script builds the React and FastAPI images, starts MySQL, waits for its health check, applies Alembic migrations, seeds the local administrator and sample perOSn workspace, starts the API, frontend and reminder worker, then waits for the health endpoint.

Open **http://localhost:8080**.

The local-only seeded administrator defaults to:
- Email: `e2e-admin@example.com`
- Password: `e2e-admin-password`

The local reverse proxy binds to loopback. Do not expose this development stack to the public internet.

### 3. Stop the application

From `deployment/`:

```bash
docker compose -f compose/compose.yaml -f compose/compose.fastapi.yaml down
```

This removes containers but preserves the MySQL volume. Add `-v` only if you deliberately want to erase the local database and all local test data.

## Develop individual layers on the host

For hot reload while coding, run the database in Docker and run the API/frontend on the host.

Start MySQL from the repository root:

```bash
docker compose -f deployment/compose/compose.dev.yaml up -d --wait
```

Then follow the dedicated guides:
- [FastAPI backend development](back-end/fastapi/README.md)
- [React frontend development](front-end/react/README.md)

The React development server uses `http://localhost:5173`; the FastAPI API uses `http://localhost:4000`.

## Tests and quality checks

Run backend checks from `back-end/fastapi/`:

```bash
python -m pip install -e ".[dev]"
pytest
ruff check .
```

Run frontend checks from `front-end/react/`:

```bash
npm ci
npm run lint
npm test
npm run build
```

Run the browser suite from `deployment/` after starting the integrated stack:

```bash
npm ci
npx playwright install chromium
npm run test:e2e
```

CI additionally exercises MySQL migrations, backend/MySQL integration, full Compose startup and browser-level flows. Check the workflow run for the commit you are using rather than assuming a local change has passed CI.

## Repository map

```text
back-end/fastapi/       FastAPI application, domain services, migrations and tests
front-end/react/        React application, auth, features and frontend tests
deployment/             Docker Compose, reverse proxy, scripts and Playwright suite
docs/architecture/      Architecture and security documentation
.github/workflows/      CI and image publishing
```

## Documentation

- [Deployment and local Compose operations](deployment/README.md)
- [Backend setup and API development](back-end/fastapi/README.md)
- [Frontend setup and UI development](front-end/react/README.md)
- [Architecture overview](docs/architecture/README.md)
- [Authentication model](docs/architecture/authentication.md)

## Security

Use unique secrets outside local testing, keep `.env` files out of version control, use HTTPS in production, and do not enable local-only MySQL public-key retrieval settings on an untrusted network. The seeded credentials are intentionally public and must never be used on a public deployment.
