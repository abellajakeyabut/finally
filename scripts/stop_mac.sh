#!/usr/bin/env bash
# Stop and remove the FinAlly container (macOS / Linux).
# Idempotent. Never touches db/ — your data persists.
set -euo pipefail

CONTAINER="finally"

if docker container inspect "$CONTAINER" >/dev/null 2>&1; then
  docker rm -f "$CONTAINER" >/dev/null
  echo "FinAlly stopped. Data in db/ is preserved."
else
  echo "FinAlly is not running."
fi
