#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_PROJECT_NAME="lureproxy-rotation-${RANDOM}-$$"
export LUREPROXY_PORT="${LUREPROXY_TEST_PORT:-18443}"
override=$(mktemp)
cleanup() {
  docker compose -f compose.yaml -f "$override" down -v --remove-orphans >/dev/null 2>&1 || true
  rm -f "$override"
}
trap cleanup EXIT
cat >"$override" <<'YAML'
services:
  proxy:
    logging:
      options:
        max-size: "4k"
        max-file: "3"
YAML
docker compose -f compose.yaml -f "$override" up -d
for attempt in $(seq 1 40); do
  if curl -ksS --max-time 2 "https://localhost:${LUREPROXY_PORT}/" >/dev/null 2>&1; then break; fi
  sleep 1
done
python3 - <<'PY'
import os
import ssl
import urllib.request

url = f'https://localhost:{os.environ["LUREPROXY_PORT"]}/admin-old'
context = ssl._create_unverified_context()
for _ in range(200):
    with urllib.request.urlopen(url, context=context, timeout=5) as response:
        assert response.status == 200
PY
proxy_id=$(docker compose -f compose.yaml -f "$override" ps -q proxy)
log_path=$(docker inspect --format '{{.LogPath}}' "$proxy_id")
docker run --rm --network none -v "$(dirname "$log_path"):/logs:ro" python:3.13-alpine \
  python -c 'import glob, os; files = glob.glob("/logs/*-json.log*"); print("Log files:", len(files)); assert len(files) == 3, files; assert all(os.path.getsize(f) <= 8192 for f in files), files'
echo 'Log rotation test passed.'
