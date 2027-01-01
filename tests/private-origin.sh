#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

export COMPOSE_PROJECT_NAME="lureproxy-private-${RANDOM}-$$"
export LUREPROXY_ORIGIN_NETWORK="${COMPOSE_PROJECT_NAME}-origin"
export LUREPROXY_UPSTREAM="private-origin:8000"
export LUREPROXY_PORT="${LUREPROXY_TEST_PORT:-18443}"
export LUREPROXY_DOMAIN="site.example.com"
origin="${COMPOSE_PROJECT_NAME}-origin"
scratch=$(mktemp -d)
compose=(docker compose -f compose.private-origin.yaml)
public_compose=("${compose[@]}" -f compose.public.yaml)
cleanup() {
  "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  docker rm -f "$origin" >/dev/null 2>&1 || true
  docker network rm "$LUREPROXY_ORIGIN_NETWORK" >/dev/null 2>&1 || true
  rm -rf "$scratch"
}
trap cleanup EXIT

"${compose[@]}" config --format json > "$scratch/private.json"
"${public_compose[@]}" config --format json > "$scratch/public.json"
python3 - "$scratch" "$LUREPROXY_PORT" <<'PY'
import json
from pathlib import Path
import sys

scratch = Path(sys.argv[1])
private = json.loads((scratch / "private.json").read_text())["services"]["proxy"]
public = json.loads((scratch / "public.json").read_text())["services"]["proxy"]
for proxy in (private, public):
    assert proxy["user"] == "10001:10001"
    assert proxy["build"]["target"] == "pilot"
    assert proxy["read_only"] and proxy["cap_drop"] == ["ALL"] and not proxy.get("cap_add")
    assert proxy["sysctls"]["net.ipv4.ip_unprivileged_port_start"] == "80"
    assert float(proxy["cpus"]) == 1.0
    assert int(proxy["mem_limit"]) == 256 * 1024**2
    assert proxy["pids_limit"] == 128
    assert {port["protocol"] for port in proxy["ports"]} == {"tcp"}
assert [(port["host_ip"], int(port["published"]), port["target"]) for port in private["ports"]] == [
    ("127.0.0.1", int(sys.argv[2]), 443)
]
assert {(port.get("host_ip"), int(port["published"]), port["target"]) for port in public["ports"]} == {
    (None, 80, 80), (None, 443, 443)
}
PY

docker compose -f compose.yaml build origin
docker network create --internal "$LUREPROXY_ORIGIN_NETWORK" >/dev/null
docker run -d --name "$origin" --network "$LUREPROXY_ORIGIN_NETWORK" \
  --network-alias private-origin -v "$PWD/examples/server.py:/app/server.py:ro" \
  -w /app lureproxy-origin:local python -u -c '
from time import sleep
from server import Handler, ThreadingHTTPServer


class SlowOrigin(Handler):
    def do_GET(self):
        if self.path == "/stream":
            prefix = b"x" * 65536
            self.send_response(200)
            self.send_header("Content-Length", str(len(prefix) + 4))
            self.end_headers()
            self.wfile.write(prefix)
            self.wfile.flush()
            sleep(3)
            self.wfile.write(b"done")
            return
        if self.path == "/slow-headers":
            sleep(30)
            self.send_response(204)
            self.end_headers()
            return
        super().do_GET()


ThreadingHTTPServer(("0.0.0.0", 8000), SlowOrigin).serve_forever()
' >/dev/null
"${compose[@]}" up -d --build
"${compose[@]}" exec -T proxy caddy validate --adapter caddyfile --config /etc/caddy/Caddyfile
docker run --rm --network none --entrypoint caddy \
  -e LUREPROXY_DOMAIN -e LUREPROXY_UPSTREAM \
  -v "$PWD/proxy/Caddyfile.public:/etc/caddy/Caddyfile:ro" \
  -v "$PWD/proxy/decoy-routes.caddy:/etc/caddy/decoy-routes.caddy:ro" \
  lureproxy-pilot:local validate --adapter caddyfile --config /etc/caddy/Caddyfile
ca="$scratch/root.crt"
for attempt in $(seq 1 40); do
  if "${compose[@]}" exec -T proxy cat /data/caddy/pki/authorities/local/root.crt > "$ca" 2>/dev/null &&
    curl --noproxy '*' -fsS --cacert "$ca" "https://localhost:${LUREPROXY_PORT}/" > "$scratch/response" 2>/dev/null; then
    break
  fi
  sleep 1
done
[[ "$(cat "$scratch/response")" == 'LureProxy example origin' ]]
"${compose[@]}" exec -T proxy sh -ec '
  test "$(id -u):$(id -g)" = 10001:10001
  grep -Eq "^Uid:[[:space:]]+10001[[:space:]]+10001" /proc/1/status
  grep -Eq "^CapEff:[[:space:]]+0+$" /proc/1/status
  grep -Eq "^NoNewPrivs:[[:space:]]+1$" /proc/1/status
  for dir in /data/caddy /config/caddy; do
    test "$(stat -c %u:%g:%a "$dir")" = 10001:10001:700
    test -w "$dir"
  done
  for file in /etc/caddy/Caddyfile /etc/caddy/decoy-routes.caddy /srv/decoys/index.html; do
    test -r "$file" && test ! -w "$file"
  done
'
url="https://localhost:${LUREPROXY_PORT}"
https=(curl --noproxy '*' --silent --show-error --max-time 10 --cacert "$ca")
truncate -s 1048577 "$scratch/body"
for path in /admin-old /backup.zip /.env; do
  "${https[@]}" --fail "$url$path" | grep -Fq 'The requested resource is unavailable.'
  [[ "$("${https[@]}" --output /dev/null --write-out '%{http_code}' \
    --data-binary "@$scratch/body" "$url$path")" == 413 ]]
done
[[ "$("${https[@]}" --output /dev/null --write-out '%{http_code}' \
  --data-binary "@$scratch/body" "$url/")" == 413 ]]
truncate -s 1048576 "$scratch/body"
[[ "$("${https[@]}" --output /dev/null --write-out '%{http_code}' \
  --data-binary "@$scratch/body" "$url/")" == 204 ]]
[[ "$("${https[@]}" --output /dev/null --write-out '%{http_code}' "$url/slow-headers")" == 504 ]]
[[ "$("${https[@]}" --fail "$url/")" == 'LureProxy example origin' ]]
proxy_id=$("${compose[@]}" ps -q proxy)
[[ "$(docker inspect --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.PidsLimit}}' "$proxy_id")" \
  == '1000000000 268435456 128' ]]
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
# Reuse existing certificate state after migrating root-owned pilot volumes.
"${compose[@]}" stop proxy
maintenance=("${compose[@]}" run --rm --no-deps --user 0:0 --cap-add CHOWN
  --cap-add DAC_OVERRIDE --cap-add FOWNER --entrypoint /bin/sh proxy -ec)
"${maintenance[@]}" 'chown -R 0:0 /data/caddy /config/caddy'
"${maintenance[@]}" '
  for dir in /data/caddy /config/caddy; do
    test ! -L "$dir"
    mkdir -p "$dir"
    chmod 700 "$dir"
    chown -R 10001:10001 "$dir"
  done'

# Use small limits to exercise saturation without generating heavy traffic.
sed -e 's/pilot_connections 128/pilot_connections 2/' \
    -e 's/pilot_limits 200 100 32/pilot_limits 1 2 1/' \
    proxy/Caddyfile.private-origin > "$scratch/Caddyfile"
chmod 644 "$scratch/Caddyfile"
cat > "$scratch/limits.yaml" <<YAML
services:
  proxy:
    volumes:
      - $scratch/Caddyfile:/etc/caddy/Caddyfile:ro
YAML
"${compose[@]}" -f "$scratch/limits.yaml" up -d --wait
curl --noproxy '*' --retry 10 --retry-delay 1 --retry-all-errors --max-time 3 \
  -fsS --cacert "$ca" "$url/" >/dev/null
sleep 1
python3 tests/pilot-limits.py "$LUREPROXY_PORT" "$ca"
python3 events/collect.py --database "$scratch/limits.sqlite" --site limits \
  --compose-file compose.private-origin.yaml --origin-container "$origin" >/dev/null
python3 - "$scratch/limits.sqlite" <<'PY'
import sqlite3
import sys

with sqlite3.connect(sys.argv[1]) as db:
    rows = db.execute("SELECT path, rule_id FROM access_events WHERE status = 429").fetchall()
    assert sorted(rows) == [
        ("/", "pilot-concurrency"), ("/", "pilot-rate"),
        ("/admin-old", "pilot-concurrency"), ("/backup.zip", "pilot-rate"),
    ], rows
PY
# Roll back the temporary limits while keeping the original trust anchor.
limited_id=$("${compose[@]}" ps -q proxy)
"${compose[@]}" up -d --force-recreate --wait proxy
restored_id=$("${compose[@]}" ps -q proxy)
[[ -n "$limited_id" && -n "$restored_id" && "$limited_id" != "$restored_id" ]]
python3 proxy/check_private_origin.py --network "$LUREPROXY_ORIGIN_NETWORK" \
  --proxy "$restored_id" --origin "$origin"
"${compose[@]}" exec -T proxy cat /etc/caddy/Caddyfile | cmp - proxy/Caddyfile.private-origin
"${https[@]}" --fail --retry 10 --retry-delay 1 --retry-all-errors \
  --output "$scratch/restored" "$url/"
[[ "$(cat "$scratch/restored")" == 'LureProxy example origin' ]]
for path in /admin-old /backup.zip /.env; do
  "${https[@]}" --fail "$url$path" | grep -Fq 'The requested resource is unavailable.'
done
if [[ "${LUREPROXY_TEST_RECREATE:-0}" == 1 ]]; then
  for trial in 1 2 3; do
    python3 tests/measure-recreation.py "$LUREPROXY_PORT" "$ca"
    next_id=$("${compose[@]}" ps -q proxy)
    [[ -n "$next_id" && "$next_id" != "$restored_id" ]]
    python3 proxy/check_private_origin.py --network "$LUREPROXY_ORIGIN_NETWORK" \
      --proxy "$next_id" --origin "$origin"
    restored_id=$next_id
  done

  # Use a disposable file mount. Keep its inode when changing the trial header.
  cp proxy/Caddyfile.private-origin "$scratch/Caddyfile"
  "${compose[@]}" -f "$scratch/limits.yaml" up -d --wait proxy
  reload_id=$("${compose[@]}" ps -q proxy)
  "${https[@]}" --fail --retry 10 --retry-delay 1 --retry-all-errors "$url/" >/dev/null
  for trial in 1 2 3; do
    sed "/tls internal/a\    header X-Pilot-Trial $trial" proxy/Caddyfile.private-origin > "$scratch/Caddyfile"
    "${compose[@]}" exec -T proxy caddy validate --adapter caddyfile --config /etc/caddy/Caddyfile
    python3 tests/measure-recreation.py "$LUREPROXY_PORT" "$ca" "$trial"
    [[ "$("${compose[@]}" ps -q proxy)" == "$reload_id" ]]
    [[ "$(docker inspect --format '{{.RestartCount}}' "$reload_id")" == 0 ]]
    python3 proxy/check_private_origin.py --network "$LUREPROXY_ORIGIN_NETWORK" \
      --proxy "$reload_id" --origin "$origin"
  done
fi
echo 'Private origin integration passed, including configuration rollback with the original CA.'
