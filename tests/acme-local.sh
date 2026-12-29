#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

export COMPOSE_PROJECT_NAME="lureproxy-acme-${RANDOM}-$$"
export LUREPROXY_ORIGIN_NETWORK="${COMPOSE_PROJECT_NAME}-origin"
export LUREPROXY_UPSTREAM="private-origin:8000"
export LUREPROXY_DOMAIN=site.example.com
export LUREPROXY_PORT="${LUREPROXY_TEST_PORT:-18443}"
export LUREPROXY_HTTP_PORT="${LUREPROXY_TEST_HTTP_PORT:-18080}"
pebble_image='ghcr.io/letsencrypt/pebble:2.8.0@sha256:d9080f68f6cb6af8d82134ab26de0aaaf312ac9cba42aecc6d3aede6cb63007b'
origin="${COMPOSE_PROJECT_NAME}-origin"
seed="${COMPOSE_PROJECT_NAME}-seed"
scratch=$(mktemp -d)
chmod 755 "$scratch"
compose=(docker compose -f compose.private-origin.yaml -f compose.acme-staging.yaml -f "$scratch/override.yaml")
cleanup() {
  "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  docker rm -f "$origin" "$seed" >/dev/null 2>&1 || true
  docker network rm "$LUREPROXY_ORIGIN_NETWORK" >/dev/null 2>&1 || true
  rm -rf "$scratch"
}
trap cleanup EXIT

docker create --name "$seed" "$pebble_image" >/dev/null
docker cp "$seed":/test/certs/pebble.minica.pem "$scratch/pebble-ca.pem"
docker cp "$seed":/test/config/pebble-config.json "$scratch/pebble.json"
docker rm "$seed" >/dev/null
python3 - "$scratch/pebble.json" <<'PY'
import json
import os
from pathlib import Path
import sys

path = Path(sys.argv[1])
config = json.loads(path.read_text())
config["pebble"]["httpPort"] = 80
config["pebble"]["tlsPort"] = 443
if os.environ.get("LUREPROXY_TEST_RENEWAL") == "1":
    for profile in config["pebble"]["profiles"].values():
        profile["validityPeriod"] = 90
path.write_text(json.dumps(config))
PY
sed -e '/^[[:space:]]*acme_ca /d' \
    -e '/^{$LUREPROXY_DOMAIN} {/a\	tls {\n\t\tissuer acme https://pebble:14000/dir {\n\t\t\ttest_dir https://pebble:14000/dir\n\t\t\ttrusted_roots /etc/caddy/pebble-ca.pem\n\t\t\tdisable_tlsalpn_challenge\n\t\t}\n\t}' \
    proxy/Caddyfile.acme-staging > "$scratch/Caddyfile"
if [[ "${LUREPROXY_TEST_RENEWAL:-0}" == 1 ]]; then
  sed -i '/^[[:space:]]*admin off/a\	renew_interval 2s' "$scratch/Caddyfile"
fi
cat > "$scratch/override.yaml" <<YAML
services:
  proxy:
    volumes:
      - $scratch/Caddyfile:/etc/caddy/Caddyfile:ro
      - $scratch/pebble-ca.pem:/etc/caddy/pebble-ca.pem:ro
    networks:
      edge:
        aliases: [site.example.com]
      origin: {}
  pebble:
    image: $pebble_image
    command: [-config, /test/pebble.json, -dnsserver, '127.0.0.11:53']
    environment:
      PEBBLE_VA_NOSLEEP: '1'
      PEBBLE_WFE_NONCEREJECT: '0'
    volumes:
      - $scratch/pebble.json:/test/pebble.json:ro
    ports:
      - '127.0.0.1::15000'
    networks: [edge]
YAML

docker compose -f compose.yaml build origin
docker network create --internal "$LUREPROXY_ORIGIN_NETWORK" >/dev/null
docker run -d --name "$origin" --network "$LUREPROXY_ORIGIN_NETWORK" \
  --network-alias private-origin -v "$PWD/examples/server.py:/app/server.py:ro" \
  lureproxy-origin:local python -u /app/server.py >/dev/null
# Caddy waits a minute to retry if Pebble is still generating its CA at startup.
"${compose[@]}" up -d pebble
pebble_address=$("${compose[@]}" port pebble 15000)
pebble_port=${pebble_address##*:}
for attempt in $(seq 1 30); do
  if curl --noproxy '*' -fsS --max-time 3 --cacert "$scratch/pebble-ca.pem" \
      --resolve "pebble:${pebble_port}:127.0.0.1" "https://pebble:${pebble_port}/roots/0" \
      --output "$scratch/root.pem" 2>"$scratch/pebble-error"; then
    break
  fi
  if (( attempt == 30 )); then
    cat "$scratch/pebble-error" >&2
    "${compose[@]}" logs pebble >&2
    exit 1
  fi
  sleep 1
done
"${compose[@]}" up -d --build proxy
issued=false
for attempt in $(seq 1 60); do
  if curl --noproxy '*' -fsS --max-time 3 --cacert "$scratch/root.pem" \
      --resolve "site.example.com:${LUREPROXY_PORT}:127.0.0.1" \
      "https://site.example.com:${LUREPROXY_PORT}/" > "$scratch/response" 2>/dev/null; then
    issued=true
    break
  fi
  sleep 1
done
if [[ "$issued" != true ]]; then
  "${compose[@]}" logs proxy pebble >&2
  echo 'Local ACME issuance failed.' >&2
  exit 1
fi
[[ "$(cat "$scratch/response")" == 'LureProxy example origin' ]]
# Drain Compose output before matching so an early grep exit cannot break the pipe.
"${compose[@]}" logs proxy > "$scratch/proxy.log"
if ! grep -q '"challenge_type":"http-01"' "$scratch/proxy.log"; then
  echo 'Missing HTTP-01 challenge in the proxy log.' >&2
  exit 1
fi

certificate_serial() {
  python3 - "$scratch/root.pem" "$LUREPROXY_PORT" <<'PY'
import socket
import ssl
import sys

context = ssl.create_default_context(cafile=sys.argv[1])
with socket.create_connection(("127.0.0.1", int(sys.argv[2])), timeout=5) as sock:
    with context.wrap_socket(sock, server_hostname="site.example.com") as tls:
        print(tls.getpeercert()["serialNumber"])
PY
}

serial_before=$(certificate_serial)
"${compose[@]}" restart proxy >/dev/null
recovered=false
for attempt in $(seq 1 40); do
  if curl --noproxy '*' -fsS --max-time 2 --cacert "$scratch/root.pem" \
    --resolve "site.example.com:${LUREPROXY_PORT}:127.0.0.1" \
    "https://site.example.com:${LUREPROXY_PORT}/" >/dev/null 2>&1; then
    recovered=true
    break
  fi
  sleep 1
done
[[ "$recovered" == true ]]
serial_after=$(certificate_serial)
if [[ "${LUREPROXY_TEST_RENEWAL:-0}" == 1 ]]; then
  serial_before=$serial_after
  echo 'Local ACME HTTP-01 issuance and restart passed.'
  renewed=false
  for attempt in $(seq 1 150); do
    if serial_current=$(certificate_serial) && [[ "$serial_current" != "$serial_before" ]] &&
      curl --noproxy '*' -fsS --max-time 2 --cacert "$scratch/root.pem" \
        --resolve "site.example.com:${LUREPROXY_PORT}:127.0.0.1" \
        "https://site.example.com:${LUREPROXY_PORT}/" >/dev/null 2>&1; then
      renewed=true
      break
    fi
    sleep 1
  done
  if [[ "$renewed" != true ]]; then
    "${compose[@]}" logs proxy pebble >&2
    echo 'Local ACME automatic renewal failed.' >&2
    exit 1
  fi
  echo 'Local ACME automatic renewal passed.'
else
  [[ "$serial_before" == "$serial_after" ]]
  echo 'Local ACME HTTP-01 issuance and certificate persistence passed.'
fi
