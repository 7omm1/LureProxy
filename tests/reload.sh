#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_PROJECT_NAME="lureproxy-reload-${RANDOM}-$$"
export LUREPROXY_PORT="${LUREPROXY_TEST_PORT:-18443}"
override=$(mktemp)
compose=(docker compose -f compose.yaml -f "$override")
cleanup() {
  "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  rm -f "$override"
}
trap cleanup EXIT

# Enable administration only in this isolated Compose project.
cat >"$override" <<'YAML'
services:
  proxy:
    command:
      - /bin/sh
      - -ec
      - |
        mkdir -m 700 /run/lureproxy
        sed 's|admin off|admin unix//run/lureproxy/admin.sock|' /etc/caddy/Caddyfile > /run/lureproxy/base.caddy
        exec caddy run --config /run/lureproxy/base.caddy --adapter caddyfile
YAML

"${compose[@]}" up -d
status() {
  local expected=$1 path=$2 output
  output=$("${compose[@]}" exec -T proxy wget -T 5 --no-check-certificate -S -O /dev/null \
    "https://localhost${path}" 2>&1) || true
  if [[ "$output" != *"HTTP/1.1 ${expected} "* ]]; then
    printf 'Expected %s for %s. Got:\n%s\n' "$expected" "$path" "$output" >&2
    return 1
  fi
}
for attempt in $(seq 1 40); do
  if status 200 /reload-check >/dev/null 2>&1; then break; fi
  sleep 1
done
status 200 /reload-check

"${compose[@]}" exec -T proxy sh -ec '
  awk '"'"'/@decoy path/ { while ((getline line < "/dev/stdin") > 0) print line } { print }'"'"' \
    /run/lureproxy/base.caddy > /run/lureproxy/blocked.caddy
' <<'CADDY'
	@blocked {
		path /reload-check
		remote_ip 127.0.0.1 ::1
	}
	handle @blocked {
		log_append rule_id smoke-block
		respond 403
	}
CADDY

validate() {
  "${compose[@]}" exec -T proxy caddy validate --adapter caddyfile --config "/run/lureproxy/$1.caddy"
}
reload() {
  "${compose[@]}" exec -T proxy timeout 10 caddy reload --adapter caddyfile \
    --address unix//run/lureproxy/admin.sock --config "/run/lureproxy/$1.caddy"
}
validate blocked
reload blocked
status 403 /reload-check
status 200 /
curl -kfsS --max-time 5 "https://localhost:${LUREPROXY_PORT}/reload-check" >/dev/null

# A JSON candidate with an unknown handler reaches the admin API and is rejected.
if rejection=$("${compose[@]}" exec -T proxy sh -ec '
  printf "%s\n" "$1" > /run/lureproxy/invalid.json
  timeout 10 caddy reload --address unix//run/lureproxy/admin.sock --config /run/lureproxy/invalid.json
' sh '{"admin":{"listen":"unix//run/lureproxy/admin.sock"},"apps":{"http":{"servers":{"test":{"routes":[{"handle":[{"handler":"unknown_test_handler"}]}]}}}}}' 2>&1); then
  echo 'Caddy accepted the invalid candidate' >&2
  exit 1
fi
if [[ "$rejection" != *'HTTP 400:'*'unknown module: http.handlers.unknown_test_handler'* ]]; then
  printf 'Unexpected reload failure:\n%s\n' "$rejection" >&2
  exit 1
fi
status 403 /reload-check
status 200 /
validate base
reload base
status 200 /reload-check

# Caddy must stop enforcing the rule when it expires without another reload.
expires_at=$(( $(date +%s) + 12 ))
"${compose[@]}" exec -T proxy sh -ec '
  sed "/remote_ip 127.0.0.1 ::1/a\    expression int({time.now.unix}) < $1" \
    /run/lureproxy/blocked.caddy > /run/lureproxy/temporary.caddy
  caddy fmt --overwrite /run/lureproxy/temporary.caddy
' sh "$expires_at"
validate temporary
reload temporary
status 403 /reload-check
status 200 /
while (( $(date +%s) < expires_at )); do
  sleep 1
done
status 200 /reload-check
echo 'Reload, rollback, and rule expiration tests passed.'
