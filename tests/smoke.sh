#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_PROJECT_NAME="lureproxy-smoke-${RANDOM}"
export LUREPROXY_PORT="${LUREPROXY_TEST_PORT:-18443}"
scratch=$(mktemp -d)
cleanup() {
  docker compose down -v --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$scratch"
}
trap cleanup EXIT

docker compose up -d
ca="$scratch/caddy-root.crt"
https=(curl -sS --noproxy '*' --cacert "$ca")
for attempt in $(seq 1 40); do
  if docker compose exec -T proxy cat /data/caddy/pki/authorities/local/root.crt > "$ca" 2>/dev/null &&
    "${https[@]}" --fail --max-time 2 "https://localhost:${LUREPROXY_PORT}/" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
origin=$("${https[@]}" --fail --max-time 5 "https://localhost:${LUREPROXY_PORT}/")
[[ "$origin" == 'LureProxy example origin' ]]
# Assert the negotiated protocol so an HTTP/2 fallback cannot pass the test.
header_response() {
  local version=$1 size=$2 padding
  printf -v padding '%*s' "$size" ''
  printf 'X-Test-Padding: %s\n' "${padding// /x}" |
    "${https[@]}" --max-time 5 "--http${version}" --header @- \
      --write-out '\n%{http_version} %{http_code}' "https://localhost:${LUREPROXY_PORT}/"
}
for version in 1.1 2; do
  result=$(header_response "$version" 8192)
  [[ "$result" == "LureProxy example origin"$'\n\n'"${version} 200" ]]
done
result=$(header_response 1.1 65536)
[[ "$result" == *$'\n1.1 431' ]]

body_status() {
  head -c "$1" /dev/zero |
    "${https[@]}" --max-time 10 --http1.1 -H 'Expect:' --data-binary @- \
      -o /dev/null -w '%{http_code}' "https://localhost:${LUREPROXY_PORT}/"
}
[[ "$(body_status 1048576)" == '204' ]]
[[ "$(body_status 1048577)" == '413' ]]

python3 - "$LUREPROXY_PORT" "$ca" <<'PY'
import socket
import ssl
import sys
import time

context = ssl.create_default_context(cafile=sys.argv[2])


def check_read_timeout(request, minimum, maximum):
    with socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=maximum) as tcp:
        with context.wrap_socket(tcp, server_hostname="localhost") as client:
            start = time.monotonic()
            client.sendall(request)
            try:
                while client.recv(4096):
                    pass
            except ConnectionResetError:
                pass
            elapsed = time.monotonic() - start
            assert minimum <= elapsed <= maximum, f"Unexpected close after {elapsed:.2f}s"


check_read_timeout(b"GET / HTTP/1.1\r\nHost: localhost\r\n", 4, 10)
check_read_timeout(
    b"POST / HTTP/1.1\r\nHost: localhost\r\nContent-Length: 2\r\n\r\nx", 13, 22
)
PY

decoy=$("${https[@]}" --fail -H 'Cookie: session=secret-cookie-xyz' -H 'Authorization: Bearer secret-token-xyz' "https://localhost:${LUREPROXY_PORT}/admin-old?secret=secret-query-xyz")
[[ "$decoy" == *'The requested resource is unavailable.'* ]]
for route in /backup.zip /.env; do
  "${https[@]}" --fail "https://localhost:${LUREPROXY_PORT}${route}" | grep -Fq 'The requested resource is unavailable.'
done
status=$("${https[@]}" -o /dev/null -w '%{http_code}' -X POST -H 'X-Forwarded-For: 203.0.113.123' \
  --data 'secret-body-xyz' "https://localhost:${LUREPROXY_PORT}/admin-old")
[[ "$status" == '405' ]]
[[ -z "$(docker compose port origin 8000 2>/dev/null)" ]]
proxy_id=$(docker compose ps -q proxy)
origin_id=$(docker compose ps -q origin)
[[ "$(docker inspect --format '{{.HostConfig.LogConfig.Type}}' "$proxy_id")" == 'json-file' ]]
[[ "$(docker inspect --format '{{index .HostConfig.LogConfig.Config "max-size"}}' "$proxy_id")" == '10m' ]]
[[ "$(docker inspect --format '{{index .HostConfig.LogConfig.Config "max-file"}}' "$proxy_id")" == '3' ]]
[[ "$(docker inspect --format '{{(index (index .NetworkSettings.Ports "443/tcp") 0).HostIp}}' "$proxy_id")" == '127.0.0.1' ]]
[[ "$(docker inspect --format '{{len .NetworkSettings.Networks}}' "$origin_id")" == '1' ]]
[[ "$(docker network inspect --format '{{.Internal}}' "${COMPOSE_PROJECT_NAME}_backend")" == 'true' ]]
[[ "$(docker inspect --format '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}}{{end}}' "$origin_id")" == "${COMPOSE_PROJECT_NAME}_backend" ]]
docker network inspect "${COMPOSE_PROJECT_NAME}_edge" | python3 -c 'import json, sys; network = json.load(sys.stdin)[0]; origin = sys.argv[1]; assert origin not in network["Containers"], "Origin is connected to edge"' "$origin_id"

# Probe from edge with the same Docker DNS and routing available to its peers.
origin_ip=$(docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$origin_id")
[[ -n "$origin_ip" ]]
probe_image=$(docker inspect --format '{{.Image}}' "$origin_id")
docker run --rm -i --network "${COMPOSE_PROJECT_NAME}_edge" "$probe_image" python - "$origin_ip" <<'PY'
import errno
import socket
import sys

with socket.create_connection(("proxy", 443), timeout=3):
    pass

try:
    with socket.create_connection((sys.argv[1], 8000), timeout=3):
        raise SystemExit("Origin port is reachable from edge")
except TimeoutError:
    pass
except OSError as error:
    if error.errno not in {errno.ECONNREFUSED, errno.EHOSTUNREACH, errno.ENETUNREACH}:
        raise
PY

# Structured log writes can be asynchronous; poll briefly.
for attempt in $(seq 1 20); do
  logs=$(docker compose logs --no-color proxy)
  [[ "$logs" == *'"method":"POST"'* && "$logs" == *'"path":"/admin-old"'* ]] && break
  sleep 1
done
LOGS="$logs" python3 - <<'PY'
import ipaddress
import json
import os

events = []
for line in os.environ["LOGS"].splitlines():
    payload = line.partition(" | ")[2]
    if payload:
        event = json.loads(payload)
        if event.get("method") == "POST" and event.get("path") == "/admin-old":
            events.append(event)
assert len(events) == 1, "Expected one structured POST event"
event = events[0]
assert event["status"] == 405
assert ipaddress.ip_address(event["client_ip"]) != ipaddress.ip_address("203.0.113.123")
assert not {"request", "resp_headers", "user_id"} & event.keys()
PY
printf '%s\n' "$logs" | grep -Fq '"path":"/admin-old"'
for secret in secret-cookie-xyz secret-token-xyz secret-query-xyz secret-body-xyz 203.0.113.123; do
  if printf '%s\n' "$logs" | grep -Fq "$secret"; then
    echo "Sensitive value found in proxy logs" >&2
    exit 1
  fi
done

docker compose logs --no-color --no-log-prefix --timestamps proxy > "$scratch/access.log"
import_logs=(python3 events/import_logs.py --database "$scratch/events.sqlite" --site integration)
first_import=$("${import_logs[@]}" < "$scratch/access.log")
python3 - "$scratch/access.log" <<'PY'
from pathlib import Path
import sys

with Path(sys.argv[1]).open("ab") as snapshot:
    snapshot.write(b"x" * (129 * 1024) + b"\n")
    snapshot.write(b"invalid json\n")
    snapshot.write(
        b'2026-01-01T00:00:00.000000001Z {"logger":"http.log.access.log0",'
        b'"client_ip":"::1","method":"GET","path":"/blocked?secret=discard-me",'
        b'"status":403,"rule_id":"test-rule","request":{"headers":{"Cookie":["discard-me"]}}}\n'
    )
PY
second_import=$("${import_logs[@]}" < "$scratch/access.log")
python3 - "$scratch/events.sqlite" "$first_import" "$second_import" <<'PY'
import json
from pathlib import Path
import sqlite3
import sys

first, second = map(json.loads, sys.argv[2:])
assert first["imported"] > 1 and first["duplicate"] == 0, first
assert second["imported"] == 1 and second["duplicate"] == first["imported"], second
assert second["invalid"] == first["invalid"] + 2, (first, second)
with sqlite3.connect(sys.argv[1]) as db:
    assert db.execute("SELECT COUNT(*) FROM access_events").fetchone() == (first["imported"] + 1,)
    assert db.execute(
        "SELECT site, method, status FROM access_events WHERE path = '/admin-old' AND method = 'POST'"
    ).fetchall() == [("integration", "POST", 405)]
    assert db.execute("SELECT path, rule_id FROM access_events WHERE status = 403").fetchall() == [
        ("/blocked", "test-rule")
    ]
assert b"discard-me" not in Path(sys.argv[1]).read_bytes()
PY

collect=(python3 events/collect.py --database "$scratch/collector.sqlite" --site integration)
"${collect[@]}" >/dev/null
python3 - "$scratch/collector.sqlite" <<'PY'
import sqlite3
import sys

with sqlite3.connect(sys.argv[1]) as db:
    db.execute("""
        INSERT INTO access_events (event_key, occurred_at, site, client_ip, method, path, status)
        VALUES ('expired-integration', '2000-01-01T00:00:00.000000000Z',
                'integration', '127.0.0.1', 'GET', '/expired', 200)
    """)
PY
collect+=(--retention-days 30)
retention=$("${collect[@]}")
"${https[@]}" --fail "https://localhost:${LUREPROXY_PORT}/collection-resume-check" >/dev/null
for attempt in $(seq 1 20); do
  result=$("${collect[@]}")
  [[ "$result" == *'"imported": 1'* ]] && break
  sleep 1
done
replay=$("${collect[@]}")
python3 - "$scratch/collector.sqlite" "$retention" "$result" "$replay" <<'PY'
import json
import sqlite3
import sys

retained, resumed, replayed = map(json.loads, sys.argv[2:])
assert retained["pruned"] == 1, retained
assert resumed["imported"] == 1, resumed
assert replayed["imported"] == 0 and replayed["duplicate"] > 0 and replayed["pruned"] == 0, replayed
with sqlite3.connect(sys.argv[1]) as db:
    assert db.execute("SELECT 1 FROM access_events WHERE event_key = 'expired-integration'").fetchone() is None
    events = db.execute("SELECT occurred_at FROM access_events WHERE path = '/collection-resume-check'").fetchall()
    checkpoint = db.execute("SELECT latest FROM collection_checkpoints WHERE site = 'integration'").fetchall()
    assert len(events) == 1 and checkpoint == events, (events, checkpoint)
PY

# Restore the event store and verify that collection can resume from the copy.
python3 events/backup.py "$scratch/collector.sqlite" "$scratch/snapshot.sqlite"
python3 events/backup.py "$scratch/snapshot.sqlite" "$scratch/restored.sqlite"
collect=(python3 events/collect.py --database "$scratch/restored.sqlite" --site integration --retention-days 30)
restored=$("${collect[@]}")
if "${collect[@]}" --compose-file "$scratch/missing.yaml" >/dev/null 2>&1; then
  echo 'Collection unexpectedly succeeded with a missing Compose file' >&2
  exit 1
fi
python3 - "$restored" "$scratch/restored.sqlite" <<'PY'
import json
import sqlite3
import sys

result = json.loads(sys.argv[1])
assert result["imported"] == 0 and result["duplicate"] > 0, result
with sqlite3.connect(sys.argv[2]) as db:
    status = db.execute(
        "SELECT collection_ok FROM collection_status WHERE site = 'integration'"
    ).fetchone()
    assert status == (0,), status
    metrics = db.execute("""
        SELECT imported, duplicate, ignored, invalid, pruned, expired
        FROM collection_metrics WHERE site = 'integration'
    """).fetchone()
    assert metrics == tuple(result[key] for key in (
        "imported", "duplicate", "ignored", "invalid", "pruned", "expired",
    )), metrics
PY

# Origin never emits request logs, but prove decoys bypass it by stopping it.
docker compose stop origin >/dev/null
"${https[@]}" --fail "https://localhost:${LUREPROXY_PORT}/.env" | grep -Fq 'The requested resource is unavailable.'
status=$("${https[@]}" -o /dev/null -w '%{http_code}' "https://localhost:${LUREPROXY_PORT}/")
[[ "$status" == '502' ]]
collect+=(--alert-cooldown 300)
"${collect[@]}" >/dev/null 2>"$scratch/warning.log"
"${collect[@]}" >/dev/null 2>"$scratch/suppressed.log"
python3 - "$scratch/restored.sqlite" <<'PY'
import sqlite3
import sys

with sqlite3.connect(sys.argv[1]) as db:
    sample = db.execute(
        "SELECT collection_ok, proxy_running, origin_running FROM collection_status WHERE site = 'integration'"
    ).fetchone()
    assert sample == (1, 1, 0), sample
PY
docker compose start origin >/dev/null
recovered=false
for attempt in $(seq 1 40); do
  if [[ "$("${https[@]}" --max-time 2 "https://localhost:${LUREPROXY_PORT}/" 2>/dev/null || true)" == 'LureProxy example origin' ]]; then
    recovered=true
    break
  fi
  sleep 1
done
[[ "$recovered" == 'true' ]]
"${collect[@]}" >/dev/null 2>"$scratch/recovered.log"
python3 - "$scratch" <<'PY'
import json
from pathlib import Path
import sys

directory = Path(sys.argv[1])
warning = json.loads((directory / "warning.log").read_text())
assert warning["type"] == "collection_alert" and warning["site"] == "integration", warning
assert warning["state"] == "warning" and warning["issues"] == ["origin_stopped"], warning
assert not (directory / "suppressed.log").read_text()
recovered = json.loads((directory / "recovered.log").read_text())
assert recovered["state"] == "recovered" and recovered["issues"] == [], recovered
PY
echo 'Smoke tests passed.'
