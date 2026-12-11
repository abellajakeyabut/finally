#!/usr/bin/env bash
# Start the FinAlly container (macOS / Linux).
#
# Usage: scripts/start_mac.sh [--build] [--no-open]
#   --build    Rebuild the Docker image even if it already exists
#   --no-open  Do not open the browser
#
# Idempotent: an existing "finally" container is removed and recreated.
# Data persists in <repo>/db (bind-mounted to /app/db).
set -euo pipefail

IMAGE="finally"
CONTAINER="finally"
PORT="${PORT:-8000}"
URL="http://localhost:${PORT}"

BUILD=0
OPEN=1
for arg in "$@"; do
  case "$arg" in
    --build) BUILD=1 ;;
    --no-open) OPEN=0 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

# Resolve the repo root regardless of the caller's working directory.
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if ! docker info >/dev/null 2>&1; then
  echo "Error: Docker is not running. Start Docker and try again." >&2
  exit 1
fi

# .env handling: create from the example if missing.
if [ ! -f .env ]; then
  echo "Warning: .env not found. Creating it from .env.example."
  echo "         Edit .env to add your OPENROUTER_API_KEY for real AI chat."
  cp .env.example .env
fi

# If no real OpenRouter key is configured, run the LLM in mock mode so chat still works.
EXTRA_ENV=()
key="$(grep -E '^[[:space:]]*OPENROUTER_API_KEY=' .env | tail -n1 | cut -d= -f2- | tr -d '[:space:]"'"'" || true)"
mock="$(grep -E '^[[:space:]]*LLM_MOCK=' .env | tail -n1 | cut -d= -f2- | tr -d '[:space:]"'"'" | tr '[:upper:]' '[:lower:]' || true)"
if [ "$mock" != "true" ] && { [ -z "$key" ] || [ "$key" = "your-openrouter-api-key-here" ]; }; then
  echo "Warning: OPENROUTER_API_KEY is not set in .env. Starting with LLM_MOCK=true (mock AI replies)."
  EXTRA_ENV=(-e LLM_MOCK=true)
fi

mkdir -p db

if [ "$BUILD" -eq 1 ] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "Building Docker image '$IMAGE'..."
  docker build -t "$IMAGE" .
fi

if docker container inspect "$CONTAINER" >/dev/null 2>&1; then
  echo "Removing existing container '$CONTAINER'..."
  docker rm -f "$CONTAINER" >/dev/null
fi

echo "Starting container '$CONTAINER'..."
docker run -d \
  --name "$CONTAINER" \
  -p "${PORT}:8000" \
  -v "${REPO_ROOT}/db:/app/db" \
  --env-file .env \
  ${EXTRA_ENV[@]+"${EXTRA_ENV[@]}"} \
  "$IMAGE" >/dev/null

# Wait for the health check endpoint (up to ~30s).
printf "Waiting for FinAlly to become ready"
ready=0
for _ in $(seq 1 30); do
  if curl -fsS "${URL}/api/health" >/dev/null 2>&1; then
    ready=1
    break
  fi
  printf "."
  sleep 1
done
echo

if [ "$ready" -eq 1 ]; then
  echo "FinAlly is running at ${URL}"
else
  echo "FinAlly did not respond yet. Check logs with: docker logs ${CONTAINER}" >&2
fi

if [ "$OPEN" -eq 1 ] && [ "$ready" -eq 1 ]; then
  if command -v open >/dev/null 2>&1; then
    open "$URL"
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$URL" >/dev/null 2>&1 || true
  fi
fi
