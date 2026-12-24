#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

export LUREPROXY_DOMAIN=site.example.com
export LUREPROXY_UPSTREAM=private-origin:8000
export LUREPROXY_ORIGIN_NETWORK=unused-test-network
export LUREPROXY_PORT=8443
export LUREPROXY_HTTP_PORT=8080
scratch=$(mktemp -d)
cleanup() { rm -rf "$scratch"; }
trap cleanup EXIT

docker compose -f compose.private-origin.yaml -f compose.acme-staging.yaml config --format json > "$scratch/compose.json"
docker run --rm --network none --entrypoint caddy \
  -e LUREPROXY_DOMAIN -e LUREPROXY_UPSTREAM \
  -v "$PWD/proxy/Caddyfile.acme-staging:/etc/caddy/Caddyfile:ro" \
  -v "$PWD/proxy/decoy-routes.caddy:/etc/caddy/decoy-routes.caddy:ro" \
  lureproxy-caddy:local adapt --config /etc/caddy/Caddyfile --validate > "$scratch/caddy.json"
python3 - "$scratch" <<'PY'
import json
from pathlib import Path
import sys

scratch = Path(sys.argv[1])
compose = json.loads((scratch / "compose.json").read_text())
proxy = compose["services"]["proxy"]
ports = {(port["host_ip"], int(port["published"]), port["target"]) for port in proxy["ports"]}
assert ports == {("127.0.0.1", 8080, 80), ("127.0.0.1", 8443, 443)}, ports
assert proxy["read_only"] and "ALL" in proxy["cap_drop"]
assert proxy["entrypoint"] == ["/bin/sh", "/etc/caddy/validate-start.sh"]
assert any(volume["target"] == "/etc/caddy/validate-start.sh" and volume.get("read_only")
           for volume in proxy["volumes"])
assert any(volume["target"] == "/etc/caddy/Caddyfile" and
           volume["source"].endswith("/proxy/Caddyfile.acme-staging") for volume in proxy["volumes"])
assert compose["networks"]["origin"]["external"]
config = json.loads((scratch / "caddy.json").read_text())
assert config["admin"]["disabled"]
issuer = config["apps"]["tls"]["automation"]["policies"][0]["issuers"][0]
assert issuer["module"] == "acme"
assert issuer["ca"] == "https://acme-staging-v02.api.letsencrypt.org/directory"
server = config["apps"]["http"]["servers"]["srv0"]
assert server["listen"] == [":443"]
assert server["routes"][0]["match"][0]["host"] == ["site.example.com"]
assert not server.get("automatic_https", {}).get("disable_redirects", False)
encoder = config["logging"]["logs"]["log0"]["encoder"]
assert all(encoder["fields"][name]["filter"] == "delete" for name in ("request", "resp_headers", "user_id"))
assert '"dial": "private-origin:8000"' in json.dumps(config)
assert '"delete": ["Forwarded", "X-Real-IP"]' in json.dumps(config)
PY
echo 'Offline ACME staging configuration checks passed.'
