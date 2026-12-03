# Start here: working on the CDIS template

This guide is for contributors working on the canonical **mal-func/cdis-template-edit** repository. The project is a modular template with two frontend implementations and two backend implementations; React + Express is the default, not the only supported stack.

## 1. Understand the repository

~~~text
.
├── front-end/react/     React implementation
├── front-end/vue/       Vue implementation
├── back-end/express/    Express implementation
├── back-end/fastapi/    FastAPI implementation
├── deployment/          Compose, reverse proxy, scripts and Playwright E2E
├── docs/                Architecture, development and engineering standards
└── cdis-template.json   Manifest consumed by the CDIS CLI
~~~

The manifest is the source of truth for technology IDs, defaults, component paths, compatibility and tooling options. Before changing a stack, inspect the manifest and the generated-project workflow.

## 2. Requirements

- Git
- Node.js 22+ and npm for React, Vue, Express and deployment tooling
- Python 3.12+ for FastAPI
- Docker Engine/Desktop with Compose v2 for database and integrated-stack testing
- Bash for deployment scripts (Linux/macOS, WSL or Git Bash)

## 3. Choose a local development path

### React + Express (default)

Start MySQL from the repository root:

~~~bash
docker compose -f deployment/compose/compose.dev.yaml up -d --wait
~~~

Install and configure the Express backend:

~~~bash
cd back-end/express
npm ci
cp .env.example .env
npx prisma generate
npx prisma migrate deploy
npm run prisma:seed
npm run dev
~~~

In a second terminal, install and start React:

~~~bash
cd front-end/react
npm ci
cp .env.example .env
npm run dev
~~~

The backend defaults to port 4000 and React's Vite server defaults to port 5173. The backend CORS_ORIGIN must match the frontend origin.

### Other combinations

- Vue + Express: follow [Vue](../front-end/vue/README.md) and [Express](../back-end/express/README.md).
- React + FastAPI: follow [React](../front-end/react/README.md) and [FastAPI](../back-end/fastapi/README.md).
- Vue + FastAPI: follow the Vue and FastAPI guides.

Each app's README contains its stack-specific setup and checks. For a containerized full-stack run, see [deployment/README.md](../deployment/README.md).

## 4. Validate before opening a PR

Run the checks for the implementation you changed:
- React: npm run lint, npm test, npm run build.
- Vue: npm run lint, npm test, npm run build.
- Express: npm run lint, npm run build, npm test; run npm run test:all when the MySQL test database is prepared.
- FastAPI: ruff check ., pytest and alembic upgrade head.
- Integrated stack: run the shared Playwright suite against the relevant frontend/backend combination.

The GitHub workflows provide additional validation. Read the workflow file itself to see exactly which combinations and checks are run for the commit under review.

## 5. Template and CLI relationship

This repository is the canonical template source. The CLI in [mal-func/package-manager](https://github.com/mal-func/package-manager) reads **cdis-template.json**, downloads the selected frontend and backend implementations, adds the shared deployment/docs components and copies the generated-project CI workflow.

When changing paths, manifest IDs, tooling options or included files, verify that the CLI can still generate a project from the updated manifest. Keep generated-project instructions accurate for all supported combinations.

## 6. Production and exports

The root CI workflow validates the template and publishes the four stack-specific images to GHCR after its required checks succeed. Production deployment still needs server configuration and a registered self-hosted runner; automatic CD is disabled until DEPLOY_ENABLED is set to true.

The optional **scripts/export-to-repos.sh** script exports only the older React, Express and deployment directories to standalone repositories. It does not represent the modular CLI generation path and does not export Vue or FastAPI.

## 7. Further reading

- [Template README](../README.md)
- [React frontend](../front-end/react/README.md)
- [Vue frontend](../front-end/vue/README.md)
- [Express backend](../back-end/express/README.md)
- [FastAPI backend](../back-end/fastapi/README.md)
- [Deployment](../deployment/README.md)
- [Architecture documentation](architecture/)
- [Engineering standards](standards/)
