#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

export COMPOSE_PROJECT_NAME="lureproxy-compat-${RANDOM}-$$"
export LUREPROXY_PORT="${LUREPROXY_TEST_PORT:-18443}"
override=$(mktemp)
compose=(docker compose -f compose.yaml -f "$override")
cleanup() {
  "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  rm -f "$override"
}
trap cleanup EXIT

cat > "$override" <<'YAML'
services:
  origin:
    command: ["python", "-u", "/app/origin-compat.py", "serve"]
    volumes:
      - ./tests/origin-compat.py:/app/origin-compat.py:ro
YAML

"${compose[@]}" up -d
for attempt in $(seq 1 40); do
  if curl -kfsS --max-time 2 "https://localhost:${LUREPROXY_PORT}/" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
python3 tests/origin-compat.py "$LUREPROXY_PORT"
