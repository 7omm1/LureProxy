#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_PROJECT_NAME="lureproxy-smoke-${RANDOM}"
export LUREPROXY_PORT="${LUREPROXY_TEST_PORT:-18443}"
cleanup() { docker compose down -v --remove-orphans >/dev/null 2>&1 || true; }
trap cleanup EXIT

docker compose up -d
for attempt in $(seq 1 40); do
  if curl -ksS --max-time 2 "https://localhost:${LUREPROXY_PORT}/" >/dev/null 2>&1; then break; fi
  sleep 1
done
origin=$(curl -ksS --fail "https://localhost:${LUREPROXY_PORT}/")
[[ "$origin" == 'LureProxy example origin' ]]
decoy=$(curl -ksS --fail -H 'Cookie: session=secret-cookie-xyz' -H 'Authorization: Bearer secret-token-xyz' "https://localhost:${LUREPROXY_PORT}/admin-old?secret=secret-query-xyz")
[[ "$decoy" == *'The requested resource is unavailable.'* ]]
[[ -z "$(docker compose port origin 8000 2>/dev/null)" ]]
# Structured log writes can be asynchronous; poll briefly.
for attempt in $(seq 1 20); do
  logs=$(docker compose logs --no-color proxy)
  [[ "$logs" == *'"path":"/admin-old"'* ]] && break
  sleep 1
done
printf '%s\n' "$logs" | grep -Fq '"path":"/admin-old"'
for secret in secret-cookie-xyz secret-token-xyz secret-query-xyz; do
  if printf '%s\n' "$logs" | grep -Fq "$secret"; then
    echo "Sensitive value found in proxy logs" >&2
    exit 1
  fi
done
# Origin never emits request logs, but prove decoys bypass it by stopping it.
docker compose stop origin >/dev/null
curl -ksS --fail "https://localhost:${LUREPROXY_PORT}/.env" | grep -Fq 'The requested resource is unavailable.'
echo 'Smoke tests passed.'
