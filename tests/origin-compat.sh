#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

export COMPOSE_PROJECT_NAME="lureproxy-compat-${RANDOM}-$$"
export LUREPROXY_PORT="${LUREPROXY_TEST_PORT:-18443}"
override=$(mktemp)
export LUREPROXY_DECOY_ROUTES
LUREPROXY_DECOY_ROUTES=$(mktemp)
chmod a+r "$LUREPROXY_DECOY_ROUTES"
sed 's|^@decoy path .*|@decoy path /old-console /sample-backup /retired-login|' \
  proxy/decoy-routes.caddy > "$LUREPROXY_DECOY_ROUTES"
compose=(docker compose -f compose.yaml -f "$override")
cleanup() {
  "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  rm -f "$override" "$LUREPROXY_DECOY_ROUTES"
}
trap cleanup EXIT

cat > "$override" <<'YAML'
services:
  origin:
    command: ["python", "-u", "/app/origin-compat.py", "serve"]
    volumes:
      - ./tests/origin-compat.py:/app/origin-compat.py:ro
YAML
if [[ "${LUREPROXY_TEST_PRIVATE_TEMPLATE:-0}" == 1 ]]; then
  cat >> "$override" <<'YAML'
  proxy:
    environment:
      LUREPROXY_UPSTREAM: origin:8000
    volumes:
      - ./proxy/Caddyfile.private-origin:/etc/caddy/Caddyfile:ro
YAML
fi

"${compose[@]}" up -d
for attempt in $(seq 1 40); do
  if curl -kfsS --max-time 2 "https://localhost:${LUREPROXY_PORT}/" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
for path in /old-console /sample-backup /retired-login; do
  curl -kfsS "https://localhost:${LUREPROXY_PORT}${path}" |
    grep -Fq 'The requested resource is unavailable.'
done
for path in /admin-old /backup.zip /.env; do
  [[ -z "$(curl -kfsS "https://localhost:${LUREPROXY_PORT}${path}")" ]]
done
python3 tests/origin-compat.py "$LUREPROXY_PORT"
