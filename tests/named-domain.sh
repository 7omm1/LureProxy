#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

export COMPOSE_PROJECT_NAME="lureproxy-domain-${RANDOM}-$$"
export LUREPROXY_ORIGIN_NETWORK="${COMPOSE_PROJECT_NAME}-origin"
export LUREPROXY_UPSTREAM="private-origin:8000"
export LUREPROXY_PORT="${LUREPROXY_TEST_PORT:-18443}"
origin="${COMPOSE_PROJECT_NAME}-origin"
scratch=$(mktemp -d)
chmod 755 "$scratch"
sed 's/^https:\/\/localhost {/https:\/\/site.example.test {/' \
  proxy/Caddyfile.private-origin > "$scratch/Caddyfile"
cat > "$scratch/override.yaml" <<YAML
services:
  proxy:
    volumes:
      - $scratch/Caddyfile:/etc/caddy/Caddyfile:ro
YAML
compose=(docker compose -f compose.private-origin.yaml -f "$scratch/override.yaml")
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
    curl --noproxy '*' -fsS --cacert "$ca" --resolve "site.example.test:${LUREPROXY_PORT}:127.0.0.1" \
      "https://site.example.test:${LUREPROXY_PORT}/" > "$scratch/response" 2>/dev/null; then
    break
  fi
  sleep 1
done
[[ "$(cat "$scratch/response")" == 'LureProxy example origin' ]]
python3 - "$ca" "$LUREPROXY_PORT" <<'PY'
from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd() / "events"))
from collect import check_http

ca, port = sys.argv[1:]
assert check_http(f"https://site.example.test:{port}/", ca) == 1
assert check_http(f"https://wrong.example.test:{port}/", ca) == 0
assert check_http(f"https://site.example.test:{port}/") == 0
PY
echo 'Named-domain HTTPS integration passed.'
