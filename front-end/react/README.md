# perOSn web — React

The React application is the primary web interface for perOSn. It provides the personal workspace for navigating life areas and activities, tracking time, reviewing timelines, planning work and managing account settings.

## Stack

- React 19, TypeScript and Vite
- React Router
- TanStack Query and TanStack Table
- React Hook Form and Zod
- Axios with cookie credentials, CSRF handling and coordinated token refresh
- Tailwind CSS, Recharts, React-Leaflet and Lucide icons
- Vitest and React Testing Library

## Choose a development workflow

For the **complete application**, use the Docker workflow in the [root README](../../README.md). It builds React and FastAPI together and serves the application through the local reverse proxy at `http://localhost:8080`.

For frontend hot reload, run MySQL and FastAPI separately, then run Vite on the host.

## Host-based local setup

Start MySQL from the repository root:

```bash
docker compose -f deployment/compose/compose.dev.yaml up -d --wait
```

Start FastAPI by following [back-end/fastapi/README.md](../../back-end/fastapi/README.md). It normally listens on `http://localhost:4000`.

Then configure and install React:

```bash
cd front-end/react
cp .env.example .env
npm ci
npm run dev
```

Vite normally listens on [http://localhost:5173](http://localhost:5173).

## Environment

| Variable | Example | Purpose |
|---|---|---|
| `VITE_APP_NAME` | `perOSn` | Browser title and visible product name |
| `VITE_APP_ENV` | `development` | Frontend environment label |
| `VITE_API_BASE_URL` | `http://localhost:4000/api/v1` | Backend API base URL |

Set `VITE_API_BASE_URL` to the selected backend's API base URL. The local FastAPI setup uses port `4000`. Set the backend's `CORS_ORIGIN` to the exact frontend origin, normally `http://localhost:5173`.

Vite variables are embedded in the browser bundle. Never put secrets, database credentials or private tokens in frontend environment variables.

## Commands

Run these from `front-end/react/`:

```bash
npm ci
npm run dev
npm run lint
npm test
npm run test:coverage
npm run build
npm run preview
```

The build script runs TypeScript project checks and creates the production Vite bundle in `dist/`.

## Source layout

```text
src/
├── api/          API client, interceptors, error normalization and types
├── app/          application providers and shell
├── auth/         branded sign-in/sign-up, session state and route guards
├── config/       environment and navigation configuration
├── features/     home, hierarchy, explore, search, tracking and timelines
├── layouts/      shared page layouts
├── routes/       route tree and route guards
└── shared/       cross-feature components and utilities
```

The authentication screens use the same cookie/CSRF API contract as the backend. Registration is shown only when the backend's public auth-options endpoint enables self-registration.

## Integrated browser tests

The shared Playwright suite lives in `deployment/e2e/` and exercises the browser-to-React-to-FastAPI path. Start the integrated stack first:

```bash
cd deployment
bash ./scripts/e2e-up.sh
npm ci
npx playwright install chromium
npm run test:e2e
```

See [deployment/README.md](../../deployment/README.md) for the Compose topology and CI workflow.
