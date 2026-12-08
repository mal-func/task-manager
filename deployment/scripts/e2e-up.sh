#!/usr/bin/env bash
# Prepares the database before starting the PerOSna application stack.
# Set CDIS_BACKEND=express to exercise the legacy backend through the
# same frontend and browser suite; FastAPI is the PerOSna default.
#
# Usage: ./scripts/e2e-up.sh or CDIS_BACKEND=express ./scripts/e2e-up.sh
# Requires compose/.env to exist first.

set -euo pipefail
cd "$(dirname "$0")/../compose"

COMPOSE_FILES=(-f compose.yaml)
case "${CDIS_BACKEND:-fastapi}" in
  express) ;;
  fastapi) COMPOSE_FILES+=(-f compose.fastapi.yaml) ;;
  *)
    echo "CDIS_BACKEND must be 'express' or 'fastapi'." >&2
    exit 2
    ;;
esac

echo "==> Starting MySQL..."
docker compose "${COMPOSE_FILES[@]}" up -d mysql

echo "==> Waiting for MySQL to accept connections..."
MYSQL_HEALTHY=0
for _ in $(seq 1 45); do
  if docker compose "${COMPOSE_FILES[@]}" exec -T mysql sh -c 'mysqladmin ping -h 127.0.0.1 -u root -p"$MYSQL_ROOT_PASSWORD"' > /dev/null 2>&1; then
    MYSQL_HEALTHY=1
    break
  fi
  sleep 2
done

if [ "$MYSQL_HEALTHY" -ne 1 ]; then
  echo "==> MySQL never became healthy — dumping Compose logs:" >&2
  docker compose "${COMPOSE_FILES[@]}" logs mysql >&2
  exit 1
fi

echo "==> Building and running migrations before application startup..."
docker compose "${COMPOSE_FILES[@]}" build migrate
docker compose "${COMPOSE_FILES[@]}" run --no-deps --rm migrate

echo "==> Building and starting the ${CDIS_BACKEND:-fastapi} application stack..."
docker compose "${COMPOSE_FILES[@]}" up -d --build

echo "==> Waiting for the backend to answer /health..."
HEALTHY=0
for _ in $(seq 1 30); do
  if curl -sf -m 2 "http://localhost:8080/health" > /dev/null 2>&1; then
    HEALTHY=1
    break
  fi
  sleep 2
done

if [ "$HEALTHY" -ne 1 ]; then
  echo "==> Backend never became healthy — dumping Compose logs:" >&2
  docker compose "${COMPOSE_FILES[@]}" logs >&2
  exit 1
fi

echo "==> Stack is up: http://localhost:8080"
