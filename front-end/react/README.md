# React frontend

The default CDIS frontend implementation: React 19, TypeScript and Vite. It is one of two selectable frontends in the canonical template. The application uses the shared CDIS HTTP API contract and can be paired with either Express or FastAPI as declared in the root manifest.

## Stack

- React 19, TypeScript and Vite
- React Router
- TanStack Query and TanStack Table
- React Hook Form and Zod
- Axios with cookie credentials and coordinated token refresh
- Tailwind CSS, Recharts and React-Leaflet
- Vitest and React Testing Library

## Requirements and setup

- Node.js 22 or newer
- npm
- A reachable CDIS-compatible backend; the supplied local backend setup uses MySQL

From the repository root, start the local MySQL service:

~~~bash
docker compose -f deployment/compose/compose.dev.yaml up -d --wait
~~~

Then configure and install the React application:

~~~bash
cd front-end/react
cp .env.example .env
npm ci
npm run dev
~~~

The Vite development server normally listens on http://localhost:5173.

## Environment

The checked-in example contains:

| Variable | Example/default | Purpose |
|---|---|---|
| VITE_APP_NAME | CDIS | UI and browser title |
| VITE_APP_ENV | development | Frontend environment label |
| VITE_API_BASE_URL | http://localhost:4000/api/v1 | Backend API base URL |

Set VITE_API_BASE_URL to the selected backend's API base URL. The Express and FastAPI development examples both use port 4000. Set the backend's CORS_ORIGIN to the exact frontend origin, normally http://localhost:5173.

Vite variables are embedded in the browser bundle. Never put secrets, database credentials or private tokens in frontend environment variables.

## Commands

Run these from **front-end/react**:

~~~bash
npm ci
npm run dev
npm run lint
npm test
npm run test:coverage
npm run build
npm run preview
~~~

The build script runs TypeScript project checks and then creates the production Vite bundle in dist/.

## Source layout

~~~text
src/
├── api/          API client, interceptors, error normalization and types
├── app/          application shell, providers and app entry
├── auth/         authentication state, forms, route guards and permissions
├── config/       environment and navigation configuration
├── features/     dashboard, users, charts, graphs, tables and settings
├── layouts/      public and protected layouts
├── lib/          shared utilities
├── routes/       route tree and route-guard composition
└── shared/       cross-feature components and utilities
~~~

The dashboard, charts, graphs and tables are demonstration features backed by the demo API. Authentication, API infrastructure and shared components are foundational. Before removing or changing a feature, inspect its frontend routes and the matching backend demo endpoints.

## Integrated testing and deployment

The shared Playwright suite lives in **deployment/e2e/** and tests the full browser-to-frontend-to-backend flow. The repository CI exercises React + Express; the FastAPI backend workflow exercises React + FastAPI.

For the local containerized stack and production image deployment, see [deployment/README.md](../../deployment/README.md). The Vue implementation has its own [README](../vue/README.md).
