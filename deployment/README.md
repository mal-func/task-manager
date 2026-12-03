# CDIS deployment

This directory contains the integrated runtime and operations layer for the canonical CDIS template: Docker Compose, the Apache reverse proxy, deploy/rollback/health/HTTPS scripts and the shared Playwright end-to-end suite.

It supports two frontend implementations (React and Vue) and two backend implementations (Express and FastAPI). The base Compose files default to React + Express; overlays select Vue and/or FastAPI.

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
│   ├── compose.yaml                     # local full stack, React + Express defaults
│   ├── compose.fastapi.yaml             # local FastAPI backend overlay
│   ├── compose.production.yaml          # production base, React + Express defaults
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

3. The default is React + Express:

~~~bash
./scripts/e2e-up.sh
~~~

To use React + FastAPI:

~~~bash
CDIS_BACKEND=fastapi ./scripts/e2e-up.sh
~~~

To use Vue, add this line to compose/.env before running the script:

~~~dotenv
FRONTEND_BUILD_CONTEXT=../../front-end/vue
~~~

Combine that setting with CDIS_BACKEND=fastapi to run Vue + FastAPI. The script builds and starts the stack, waits for /health, then runs the one-off migration and seed service. The local proxy is available at http://localhost:8080.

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

The repository workflows exercise these integrated combinations:
- React + Express in the primary CI workflow.
- React + FastAPI in the FastAPI backend integration workflow.
- Vue + Express and Vue + FastAPI in the Vue backend matrix workflow.

These workflows provide automated validation; check the actual workflow run before treating a particular commit as passed.

## Production images

The root **.github/workflows/ci.yml** publish job runs on pushes to main after the primary CI and additional-stack validation jobs succeed. It builds and pushes multi-platform images to GHCR for all four implementations:

| Implementation | Production environment variable |
|---|---|
| React frontend | FRONTEND_IMAGE |
| Vue frontend | FRONTEND_IMAGE_VUE |
| Express backend | BACKEND_IMAGE |
| FastAPI backend | BACKEND_IMAGE_FASTAPI |

The image repository names are derived from the lowercased GitHub owner/repository name. The publish job tags each image with the commit SHA and main. Use the commit SHA for reproducible deployments. The deployment env example provides placeholder image names; replace them with the actual names printed by the CI publish job.

## Production configuration and deployment

On the server, copy **env/production.env.example** to **compose/.env.production** and set:
- PUBLIC_ORIGIN
- DB_PASSWORD and DB_ROOT_PASSWORD
- a unique JWT_ACCESS_SECRET
- FRONTEND_IMAGE and BACKEND_IMAGE
- FRONTEND_IMAGE_VUE and BACKEND_IMAGE_FASTAPI when those alternatives are selected
- optional SEED_ADMIN_EMAIL and SEED_ADMIN_PASSWORD for initial admin creation

The production stack defaults to React + Express. Optional FRONTEND_STACK and BACKEND_STACK entries in .env.production set the default selection; otherwise deploy.sh defaults to React and Express.

Deploy a pinned frontend/backend image version pair from **deployment/**:

~~~bash
./scripts/deploy.sh <frontend-version> <backend-version> [react|vue] [express|fastapi]
~~~

The third and fourth arguments select the frontend and backend implementation. If omitted, the script uses configured defaults or React + Express. The Vue and FastAPI production overlays replace the relevant image and backend migration command.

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

**Current stack-selection limitation:** setup-https.sh currently invokes Compose with compose.production.yaml plus the HTTPS overlays, but does not add compose.production.vue.yaml or compose.production.fastapi.yaml. Until the script is updated to preserve those selected overlays, use this HTTPS bootstrap only with the default React + Express production stack. Do not assume that enabling HTTPS on a Vue or FastAPI deployment will preserve that selected stack.

## Automatic deployment (CD)

**.github/workflows/deploy.yml** listens for a successful CI workflow on main and supports manual workflow dispatch. It is gated off until the repository variable DEPLOY_ENABLED is set to true. The job runs on a self-hosted GitHub Actions runner on the deployment server.

Before enabling it:
1. Configure the server and complete a successful manual deployment.
2. Register and run a self-hosted Actions runner with Docker access.
3. Create deployment/compose/.env.production on the runner's persistent checkout.
4. Set DEPLOY_ENABLED=true in repository Actions variables.

The workflow supports stack selection through DEPLOY_FRONTEND_STACK and DEPLOY_BACKEND_STACK repository variables, with React and Express as defaults. Manual dispatch also provides frontend/backend stack choices.

## Legacy standalone exports

The root **scripts/export-to-repos.sh** script exports only the React frontend, Express backend and deployment directory to the older standalone repositories. It does not export Vue or FastAPI. The canonical CLI generator uses this modular template repository directly; these exports are a separate compatibility workflow.
