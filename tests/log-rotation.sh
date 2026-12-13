#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_PROJECT_NAME="lureproxy-rotation-${RANDOM}-$$"
export LUREPROXY_PORT="${LUREPROXY_TEST_PORT:-18443}"
compose_files=(-f compose.yaml)
override=
requests=200
rotation_bytes=4000
record_allowance=4096
cleanup() {
  docker compose "${compose_files[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  if [[ -n "$override" ]]; then rm -f "$override"; fi
}
trap cleanup EXIT
if [[ "${1:-}" == --default-limit ]]; then
  requests=4200
  rotation_bytes=10000000
  record_allowance=16384
else
  override=$(mktemp)
  compose_files+=(-f "$override")
  cat >"$override" <<'YAML'
services:
  proxy:
    logging:
      options:
        max-size: "4k"
        max-file: "3"
YAML
fi
docker compose "${compose_files[@]}" up -d
for attempt in $(seq 1 40); do
  if curl -kfsS --max-time 2 "https://localhost:${LUREPROXY_PORT}/" >/dev/null 2>&1; then break; fi
  sleep 1
done
proxy_id=$(docker compose "${compose_files[@]}" ps -q proxy)
log_path=$(docker inspect --format '{{.LogPath}}' "$proxy_id")
previous_marker=
for round in 1 2 3; do
  marker="/rotation-check-${round}"
  python3 - "$marker" "$requests" <<'PY'
from concurrent.futures import ThreadPoolExecutor
import os
import ssl
import sys
import urllib.request

base_url = f'https://localhost:{os.environ["LUREPROXY_PORT"]}'
context = ssl._create_unverified_context()

def request(path):
    with urllib.request.urlopen(base_url + path, context=context, timeout=5) as response:
        assert response.status == 200
        return response.read()

count = int(sys.argv[2])
path = "/admin-old" if count == 200 else "/rotation-load/" + "x" * 8192
expected = (b"The requested resource is unavailable." if count == 200
            else b"LureProxy example origin")
with ThreadPoolExecutor(max_workers=8) as workers:
    for body in workers.map(request, [path] * count):
        assert expected in body

assert request(sys.argv[1]).strip() == b"LureProxy example origin"
PY

  marker_field="\"path\":\"$marker\""
  for attempt in $(seq 1 20); do
    logs=$(docker logs --tail 10 "$proxy_id" 2>&1)
    [[ "$logs" == *"$marker_field"* ]] && break
    sleep 1
  done
  if [[ "$logs" != *"$marker_field"* ]]; then
    echo "Missing access log marker in round $round" >&2
    exit 1
  fi
  docker run --rm -i --network none -v "$(dirname "$log_path"):/logs:ro" python:3.13-alpine \
    python - "$rotation_bytes" "$record_allowance" "$previous_marker" <<'PY'
from pathlib import Path
import sys

files = sorted(Path("/logs").glob("*-json.log*"))
assert len(files) == 3, files
sizes = [file.stat().st_size for file in files]
# Docker can finish writing a record that crosses the rotation threshold.
assert max(sizes) <= int(sys.argv[1]) + int(sys.argv[2]), sizes
previous_marker = sys.argv[3].replace('"', r'\"').encode()
if previous_marker:
    for file in files:
        with file.open("rb") as records:
            assert not any(previous_marker in record for record in records), file
print(f"Log sizes in bytes: {sizes} (total: {sum(sizes)})")
PY
  previous_marker=$marker_field
done
echo 'Log rotation test passed.'
