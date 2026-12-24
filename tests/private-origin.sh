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
python3 proxy/check_private_origin.py --network "$LUREPROXY_ORIGIN_NETWORK" --proxy "$proxy_id" --origin "$origin"
if python3 proxy/check_private_origin.py --network "$LUREPROXY_ORIGIN_NETWORK" --proxy "$proxy_id" --origin "$proxy_id" \
  >"$scratch/wrong-origin.log" 2>&1; then
  echo 'Private origin check accepted the proxy as the origin.' >&2
  exit 1
fi
[[ "$(docker inspect --format '{{(index (index .NetworkSettings.Ports "443/tcp") 0).HostIp}}' "$proxy_id")" == '127.0.0.1' ]]
[[ -z "$(docker port "$origin")" ]]
[[ "$(docker network inspect --format '{{.Internal}}' "$LUREPROXY_ORIGIN_NETWORK")" == 'true' ]]
collector=(python3 events/collect.py --database "$scratch/events.sqlite" --site private
  --compose-file compose.private-origin.yaml --origin-container "$origin" --alert-cooldown 1
  --http-check-url "https://localhost:${LUREPROXY_PORT}/" --http-ca-file "$ca" --min-free-mib 1)
"${collector[@]}" >/dev/null
high_threshold=$(python3 - "$scratch" <<'PY'
import os
import sys
import tempfile

free = []
for path in (sys.argv[1], tempfile.gettempdir()):
    stats = os.statvfs(path)
    free.append(stats.f_bavail * stats.f_frsize)
print(max(free) // 1048576 + 1)
PY
)
python3 events/collect.py --database "$scratch/storage.sqlite" --site storage \
  --compose-file compose.private-origin.yaml --origin-container "$origin" \
  --min-free-mib "$high_threshold" --alert-cooldown 1 >/dev/null 2>"$scratch/storage-warning.log"
python3 - "$ca" "$LUREPROXY_PORT" <<'PY'
from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd() / "events"))
from collect import check_http

ca, port = sys.argv[1:]
assert check_http(f"https://localhost:{port}/", ca) == 1
assert check_http(f"https://wrong.example:{port}/", ca) == 0
PY
docker stop "$origin" >/dev/null
"${collector[@]}" >/dev/null 2>"$scratch/stopped.log"
docker start "$origin" >/dev/null
for attempt in $(seq 1 40); do
  if curl --noproxy '*' -fsS --cacert "$ca" "https://localhost:${LUREPROXY_PORT}/" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
"${collector[@]}" >/dev/null 2>"$scratch/recovered.log"
python3 - "$scratch" <<'PY'
import json
from pathlib import Path
import sqlite3
import sys

scratch = Path(sys.argv[1])
storage_warning = json.loads((scratch / "storage-warning.log").read_text())
assert storage_warning["issues"] == ["storage_low"], storage_warning
warning = json.loads((scratch / "stopped.log").read_text())
assert warning["state"] == "warning" and warning["issues"] == ["origin_stopped", "http_check_failed"], warning
recovered = json.loads((scratch / "recovered.log").read_text())
assert recovered["state"] == "recovered", recovered
with sqlite3.connect(scratch / "events.sqlite") as db:
    assert db.execute("SELECT collection_ok, proxy_running, origin_running FROM collection_status").fetchone() == (1, 1, 1)
    assert db.execute("SELECT http_ok FROM collection_http_status").fetchone() == (1,)
    assert db.execute("SELECT min_free_mib, database_free_bytes, temporary_free_bytes FROM collection_storage_status").fetchone()[0] == 1
PY
echo 'Private origin integration passed.'
