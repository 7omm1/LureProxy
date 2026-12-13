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
for route in /backup.zip /.env; do
  curl -ksS --fail "https://localhost:${LUREPROXY_PORT}${route}" | grep -Fq 'The requested resource is unavailable.'
done
status=$(curl -ksS -o /dev/null -w '%{http_code}' -X POST -H 'X-Forwarded-For: 203.0.113.123' \
  --data 'secret-body-xyz' "https://localhost:${LUREPROXY_PORT}/admin-old")
[[ "$status" == '405' ]]
[[ -z "$(docker compose port origin 8000 2>/dev/null)" ]]
proxy_id=$(docker compose ps -q proxy)
[[ "$(docker inspect --format '{{(index (index .NetworkSettings.Ports "443/tcp") 0).HostIp}}' "$proxy_id")" == '127.0.0.1' ]]
# Structured log writes can be asynchronous; poll briefly.
for attempt in $(seq 1 20); do
  logs=$(docker compose logs --no-color proxy)
  [[ "$logs" == *'"path":"/admin-old"'* ]] && break
  sleep 1
done
printf '%s\n' "$logs" | grep -Fq '"path":"/admin-old"'
for secret in secret-cookie-xyz secret-token-xyz secret-query-xyz secret-body-xyz 203.0.113.123; do
  if printf '%s\n' "$logs" | grep -Fq "$secret"; then
    echo "Sensitive value found in proxy logs" >&2
    exit 1
  fi
done
# Origin never emits request logs, but prove decoys bypass it by stopping it.
docker compose stop origin >/dev/null
curl -ksS --fail "https://localhost:${LUREPROXY_PORT}/.env" | grep -Fq 'The requested resource is unavailable.'
echo 'Smoke tests passed.'
