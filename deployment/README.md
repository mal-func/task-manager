# perOSn deployment

This directory contains the integrated runtime and operations layer for the perOSn personal operating system: Docker Compose, the Apache reverse proxy, deploy/rollback/health/HTTPS scripts and the shared Playwright end-to-end suite.

It supports two frontend implementations (React and Vue) and two backend implementations (Express and FastAPI). perOSn's supported production combination is React + FastAPI. The Compose overlays retain compatibility with Vue and Express for older deployments. The FastAPI overlay also runs a dedicated reminder worker that synchronizes recurrence reminders and delivers in-app notifications; it is started and restarted with the application stack.

## Architecture

The browser reaches the frontend and API through one public origin:

~~~text
Browser
   |
   v
Apache reverse proxy
   |-- /api/* and /health --> selected backend --> MySQL
   |-- /*                 --> selected frontend
~~~

The frontend uses the relative API base path /api/v1 in container builds. The proxy routes API requests to the backend, so the browser uses one origin. MySQL is on the internal Compose network in the full application stack; the database-only development Compose file exposes it on 127.0.0.1:3308.

## Important files

~~~text
deployment/
├── compose/
│   ├── compose.dev.yaml                 # MySQL only for host-based development
│   ├── compose.yaml                     # local full stack base
│   ├── compose.fastapi.yaml             # local FastAPI backend overlay
│   ├── compose.production.yaml          # production base
│   ├── compose.production.vue.yaml      # production Vue frontend overlay
│   ├── compose.production.fastapi.yaml  # production FastAPI backend overlay
│   ├── compose.https-init.yaml           # certificate bootstrap
│   └── compose.https.yaml                # steady-state HTTPS
├── reverse-proxy/apache/
├── scripts/
│   ├── e2e-up.sh
│   ├── deploy.sh
│   ├── rollback.sh
│   ├── health-check.sh
│   ├── resolve-failed-migration.sh
│   └── setup-https.sh
├── e2e/                                  # shared Playwright tests
└── env/production.env.example
~~~

## Local development database

From the repository root:

~~~bash
docker compose -f deployment/compose/compose.dev.yaml up -d --wait
~~~

This starts MySQL 8 on 127.0.0.1:3308 and creates the cdis and cdis_test databases on first initialization. It is for host-based development and integration tests; it is not the full application stack.

## Local integrated stack

Use Bash from the deployment directory (Linux/macOS, WSL or Git Bash with Docker Desktop integration).

1. Copy the example environment file:

~~~bash
cd deployment
cp env/production.env.example compose/.env
~~~

2. Set local values for PUBLIC_ORIGIN, DB_PASSWORD, DB_ROOT_PASSWORD and JWT_ACCESS_SECRET in compose/.env. The local E2E admin defaults are documented in compose.yaml; keep the stack bound to loopback and do not expose it publicly.

3. The default local application is React + FastAPI:

~~~bash
bash ./scripts/e2e-up.sh
~~~

To exercise the legacy Express backend instead:

~~~bash
CDIS_BACKEND=express ./scripts/e2e-up.sh
~~~

To use Vue, add this line to compose/.env before running the script:

~~~dotenv
FRONTEND_BUILD_CONTEXT=../../front-end/vue
~~~

Combine that setting with CDIS_BACKEND=fastapi to run Vue + FastAPI. The script runs the one-off migration and seed service first (which starts MySQL and waits for its health check), then builds and starts the application stack and waits for the API /health endpoint. The local proxy is available at http://localhost:8080.

To stop the default stack:

~~~bash
docker compose -f compose/compose.yaml down
~~~

If FastAPI was selected, include **-f compose/compose.fastapi.yaml** in the Compose command. Add **-v** only when you intentionally want to delete the local database volume.

## Shared browser tests

The Playwright suite in **e2e/** tests the integrated browser-to-frontend-to-backend path. From **deployment/**:

~~~bash
npm ci
npx playwright install --with-deps chromium
npm run test:e2e
~~~

Start the selected stack first with e2e-up.sh. The suite uses E2E_BASE_URL (default http://localhost:8080), E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD. The test environment must allow registration and provide the seeded admin account used by the suite.

The primary CI workflow runs frontend lint, tests and production build; FastAPI tests; MySQL migrations, downgrade/re-upgrade and API smoke checks. The integrated E2E job additionally builds and exercises the React + FastAPI + MySQL stack through the reverse proxy with Playwright on the release-candidate branch, pull requests to main, and main. Check the actual workflow run before treating a commit as passed.

## Production images

The root **.github/workflows/ci.yml** publish job runs on pushes to main only after frontend checks, FastAPI/MySQL integration and the browser E2E job succeed. It builds and pushes the production React frontend and FastAPI backend images to GHCR:

| Image | Production environment variable |
|---|---|
| `ghcr.io/mal-func/task-manager-frontend` | FRONTEND_IMAGE |
| `ghcr.io/mal-func/task-manager-backend` | BACKEND_IMAGE and BACKEND_IMAGE_FASTAPI |

Each image is tagged with the full commit SHA and `main`. Use the commit SHA for reproducible deployments. The example environment file contains the canonical image repository names; authenticate to GHCR on the deployment host before pulling private packages.

## Production configuration and deployment

On the server, copy **env/production.env.example** to **compose/.env.production** and set:
- PUBLIC_ORIGIN
- DB_PASSWORD and DB_ROOT_PASSWORD
- a unique JWT_ACCESS_SECRET
- FRONTEND_IMAGE and BACKEND_IMAGE
- FRONTEND_IMAGE_VUE and BACKEND_IMAGE_FASTAPI when those alternatives are selected
- optional SEED_ADMIN_EMAIL and SEED_ADMIN_PASSWORD for initial admin creation

The perOSn production stack defaults to React + FastAPI. Optional FRONTEND_STACK and BACKEND_STACK entries in .env.production set the selection; deploy.sh defaults to React and FastAPI when those entries are absent.

Deploy a pinned frontend/backend image version pair from **deployment/**:

~~~bash
./scripts/deploy.sh <frontend-version> <backend-version> [react|vue] [express|fastapi]
~~~

The third and fourth arguments select the frontend and backend implementation. If omitted, the script uses configured defaults or React + FastAPI. The Vue and FastAPI production overlays replace the relevant image and backend migration command.

The deploy script pulls the images, runs the selected backend's migration/seed job, records the previous versions, switches the services and performs health checks. Migrations run before the new application version is switched on, so schema changes must remain compatible with the version that is still serving.

Rollback:

~~~bash
./scripts/rollback.sh
~~~

Rollback redeploys the previous image pair and deliberately skips migrations; it does not downgrade the database schema. Design migrations to remain compatible with the version being rolled back to.

**Migration recovery:** resolve-failed-migration.sh is a Prisma-specific helper for Express migrations (Prisma P3009). It is not an Alembic recovery tool. For FastAPI/Alembic failures, inspect the database and Alembic revision state and follow a backend-specific recovery plan.

## Health checks

After deployment, deploy.sh calls health-check.sh. It checks:
- /health returns HTTP 200.
- / returns HTTP 200.
- unauthenticated /api/v1/auth/me returns HTTP 401.

Run it manually from **deployment/**:

~~~bash
./scripts/health-check.sh
./scripts/health-check.sh https://app.example.com
~~~

## HTTPS

After a first HTTP deployment, point the domain to the server and ensure public port 80 is reachable. Then run:

~~~bash
./scripts/setup-https.sh app.example.com admin@example.com
~~~

The script requests a Let's Encrypt certificate, renders the Apache TLS configuration and switches to the HTTPS Compose overlay. Certificate issuance requires a real public domain and reachable server. The HTTPS marker file is server state and should not be committed.

The HTTPS bootstrap reads the selected frontend/backend stack from `current-versions.env` and preserves the Vue and FastAPI overlays when obtaining and renewing certificates. Subsequent deploys and rollbacks retain the HTTPS overlay and the selected backend.

## Automatic deployment

Automatic deployment is not enabled in this repository. CI publishes immutable GHCR images after all checks pass; an operator deploys a pinned image pair with `scripts/deploy.sh`. This keeps production rollout explicit until a real server, self-hosted runner and deployment credentials have been configured.

## Legacy standalone exports

The root **scripts/export-to-repos.sh** script exports only the React frontend, Express backend and deployment directory to the older standalone repositories. It does not export Vue or FastAPI. The canonical CLI generator uses this modular template repository directly; these exports are a separate compatibility workflow.
