#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

export COMPOSE_PROJECT_NAME="lureproxy-private-${RANDOM}-$$"
export LUREPROXY_ORIGIN_NETWORK="${COMPOSE_PROJECT_NAME}-origin"
export LUREPROXY_UPSTREAM="private-origin:8000"
export LUREPROXY_PORT="${LUREPROXY_TEST_PORT:-18443}"
origin="${COMPOSE_PROJECT_NAME}-origin"
scratch=$(mktemp -d)
compose=(docker compose -f compose.private-origin.yaml)
cleanup() {
  "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  docker rm -f "$origin" >/dev/null 2>&1 || true
  docker network rm "$LUREPROXY_ORIGIN_NETWORK" >/dev/null 2>&1 || true
  rm -rf "$scratch"
}
trap cleanup EXIT

docker compose -f compose.yaml build origin
docker network create --internal "$LUREPROXY_ORIGIN_NETWORK" >/dev/null
docker run -d --name "$origin" --network "$LUREPROXY_ORIGIN_NETWORK" \
  --network-alias private-origin -v "$PWD/examples/server.py:/app/server.py:ro" \
  lureproxy-origin:local python -u /app/server.py >/dev/null
"${compose[@]}" up -d --build
ca="$scratch/root.crt"
for attempt in $(seq 1 40); do
  if "${compose[@]}" exec -T proxy cat /data/caddy/pki/authorities/local/root.crt > "$ca" 2>/dev/null &&
    curl --noproxy '*' -fsS --cacert "$ca" "https://localhost:${LUREPROXY_PORT}/" > "$scratch/response" 2>/dev/null; then
    break
  fi
  sleep 1
done
[[ "$(cat "$scratch/response")" == 'LureProxy example origin' ]]
curl --noproxy '*' -fsS --cacert "$ca" "https://localhost:${LUREPROXY_PORT}/admin-old" |
  grep -Fq 'The requested resource is unavailable.'
proxy_id=$("${compose[@]}" ps -q proxy)
[[ "$(docker inspect --format '{{(index (index .NetworkSettings.Ports "443/tcp") 0).HostIp}}' "$proxy_id")" == '127.0.0.1' ]]
[[ -z "$(docker port "$origin")" ]]
[[ "$(docker network inspect --format '{{.Internal}}' "$LUREPROXY_ORIGIN_NETWORK")" == 'true' ]]
echo 'Private origin integration passed.'
