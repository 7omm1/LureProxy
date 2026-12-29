#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_PROJECT_NAME="lureproxy-reload-${RANDOM}-$$"
export LUREPROXY_PORT="${LUREPROXY_TEST_PORT:-18443}"
export LUREPROXY_PUBLISH_STATE
LUREPROXY_PUBLISH_STATE=$(mktemp -d)
overlay=proxy/publisher.compose.yaml
compose=(docker compose -f compose.yaml -f "$overlay")
cleanup() {
  "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$LUREPROXY_PUBLISH_STATE"
}
trap cleanup EXIT

# Simulate an inherited grant masked by the private directory mode.
setfacl -m 'g:10002:rwx,m::---,d:g:10002:rwx' "$LUREPROXY_PUBLISH_STATE"
python3 proxy/publish.py --prepare-state
if getfacl -cn "$LUREPROXY_PUBLISH_STATE" | grep -q 'group:10002:'; then
  echo 'Publisher state retained an unrelated ACL grant' >&2
  exit 1
fi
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
wait_for_proxy() {
  for attempt in $(seq 1 40); do
    if status 200 / >/dev/null 2>&1; then return; fi
    sleep 1
  done
  status 200 /
}
wait_for_proxy
status 200 /reload-check
ca="$LUREPROXY_PUBLISH_STATE/test-root.crt"
"${compose[@]}" exec -T proxy cat /data/caddy/pki/authorities/local/root.crt > "$ca"
verify_tls() {
  local body
  body=$(curl -fsS --noproxy '*' --max-time 5 --cacert "$ca" "https://localhost:${LUREPROXY_PORT}/")
  [[ "$body" == 'LureProxy example origin' ]]
}
verify_tls

write_blocked_config() {
  "${compose[@]}" exec -T proxy sh -ec '
  awk '"'"'$1 == "import" && $2 == "/etc/caddy/decoy-routes.caddy" {
    while ((getline line < "/dev/stdin") > 0) print line
  } { print }'"'"' \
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
}

validate() {
  "${compose[@]}" exec -T proxy caddy validate --adapter caddyfile --config "/run/lureproxy/$1.caddy"
}
reload() {
  "${compose[@]}" exec -T proxy timeout 10 caddy reload --adapter caddyfile \
    --address unix//run/lureproxy/admin.sock --config "/run/lureproxy/$1.caddy"
}
write_blocked_config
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

publisher=(python3 proxy/publish.py --compose-file compose.yaml --compose-file "$overlay")
publish=("${publisher[@]}" --allow-path / --block-path /reload-check)
expires_at=$(( $(date +%s) + 40 ))
proposal=$(cat <<JSON
{
  "base_version": 0,
  "author": "integration-test",
  "reason": "Verify a generated temporary rule and an exception",
  "rules": [
    {"id": "block-v4", "path": "/reload-check", "ip": "127.0.0.1", "except_ips": [], "expires_at": $expires_at},
    {"id": "block-v6", "path": "/reload-check", "ip": "::1", "except_ips": [], "expires_at": $expires_at},
    {"id": "except-v4", "path": "/", "ip": "127.0.0.1", "except_ips": ["127.0.0.0/8"], "expires_at": $expires_at},
    {"id": "except-v6", "path": "/", "ip": "::1", "except_ips": ["::1"], "expires_at": $expires_at}
  ]
}
JSON
)
mkdir "$LUREPROXY_PUBLISH_STATE/requests"
queued_publish=11111111111111111111111111111111
printf '{"proposal":%s,"rollback_to":null}\n' "$proposal" > "$LUREPROXY_PUBLISH_STATE/requests/$queued_publish.json"
[[ "$("${publish[@]}" --submission "$queued_publish")" == 'Confirmed version 1' ]]
grep -Fq "\"submission_id\": \"$queued_publish\"" "$LUREPROXY_PUBLISH_STATE/current/proposal.json"
status 403 /reload-check
status 200 /reload-check-extra
status 200 /
python3 tests/check-legitimate-requests.py "${compose[@]}"

if failure=$("${publish[@]}" <<<"$proposal" 2>&1); then
  echo 'Publisher accepted a stale proposal' >&2
  exit 1
fi
[[ "$failure" == *'stale proposal, expected base_version 1'* ]]

# A valid reload with a failed HTTP check must restore the confirmed version.
if failure=$("${publish[@]}" 2>&1 <<'JSON'
{"base_version":1,"author":"integration-test","reason":"Force a failed block check","rules":[]}
JSON
); then
  echo 'Publisher confirmed a configuration after a failed probe' >&2
  exit 1
fi
[[ "$failure" == *'expected HTTP 403 for /reload-check'* ]]
status 403 /reload-check

# Simulate an interrupted publication after reload and before confirmation.
attempts=("$LUREPROXY_PUBLISH_STATE"/v2-*)
ln -s "${attempts[0]##*/}" "$LUREPROXY_PUBLISH_STATE/pending"
reload base
status 200 /reload-check
if failure=$("${publish[@]}" <<<"$proposal" 2>&1); then
  echo 'Publisher accepted a stale proposal after recovery' >&2
  exit 1
fi
[[ "$failure" == *'stale proposal, expected base_version 1'* ]]
[[ ! -L "$LUREPROXY_PUBLISH_STATE/pending" ]]
status 403 /reload-check

if failure=$("${publisher[@]}" --allow-path / --rollback-to 2 2>&1 <<'JSON'
{"base_version":1,"author":"integration-test","reason":"Reject an unconfirmed target"}
JSON
); then
  echo 'Publisher rolled back to an unconfirmed attempt' >&2
  exit 1
fi
[[ "$failure" == *'version 2 has not been confirmed'* ]]
queued_rollback=22222222222222222222222222222222
cat > "$LUREPROXY_PUBLISH_STATE/requests/$queued_rollback.json" <<'JSON'
{"proposal":{"base_version":1,"author":"integration-test","reason":"Restore base rules"},"rollback_to":0}
JSON
[[ "$("${publisher[@]}" --allow-path /reload-check --submission "$queued_rollback")" == 'Confirmed version 2' ]]
grep -Fq "\"submission_id\": \"$queued_rollback\"" "$LUREPROXY_PUBLISH_STATE/current/proposal.json"
status 200 /reload-check

# Lose the command response either before or after Caddy receives the reload.
export LUREPROXY_REAL_DOCKER
LUREPROXY_REAL_DOCKER=$(command -v docker)
test_bin="$LUREPROXY_PUBLISH_STATE/test-bin"
mkdir "$test_bin"
cat > "$test_bin/docker" <<'SH'
#!/usr/bin/env bash
set -euo pipefail
for argument in "$@"; do
  if [[ "$argument" == reload && -f "$LUREPROXY_PUBLISH_STATE/lost-reload" ]]; then
    mode=$(cat "$LUREPROXY_PUBLISH_STATE/lost-reload")
    rm "$LUREPROXY_PUBLISH_STATE/lost-reload"
    if [[ "$mode" == applied ]]; then "$LUREPROXY_REAL_DOCKER" "$@"; fi
    echo 'Simulated lost reload response' >&2
    exit 124
  fi
done
exec "$LUREPROXY_REAL_DOCKER" "$@"
SH
chmod +x "$test_bin/docker"
restore_live=$(cat <<'JSON'
{"base_version":2,"author":"integration-test","reason":"Restore the live rules in version 1"}
JSON
)
printf '%s\n' dropped > "$LUREPROXY_PUBLISH_STATE/lost-reload"
if failure=$(PATH="$test_bin:$PATH" "${publish[@]}" --rollback-to 1 <<<"$restore_live" 2>&1); then
  echo 'Publisher confirmed a reload that Caddy did not receive' >&2
  exit 1
fi
[[ "$failure" == *'active configuration differs'* ]]
status 200 /reload-check

printf '%s\n' applied > "$LUREPROXY_PUBLISH_STATE/lost-reload"
[[ "$(PATH="$test_bin:$PATH" "${publish[@]}" --rollback-to 1 <<<"$restore_live")" == 'Confirmed version 3' ]]
[[ ! -e "$LUREPROXY_PUBLISH_STATE/lost-reload" ]]
status 403 /reload-check

# Restart while the confirmed version still blocks loopback.
"${compose[@]}" restart proxy
wait_for_proxy
if (( $(date +%s) >= expires_at )); then
  echo "Rule expired before the restart check" >&2
  exit 1
fi
status 403 /reload-check
"${compose[@]}" exec -T --user 10001:10001 proxy sh -ec '
  cat /publisher/current/caddy.json >/dev/null
  test ! -r /publisher/current/proposal.json
'

# Caddy must stop enforcing the rule when it expires without another reload.
while (( $(date +%s) < expires_at )); do
  sleep 1
done
status 200 /reload-check
# Simulate an unconfirmed reload before the next container startup.
write_blocked_config
reload blocked
status 403 /reload-check
"${compose[@]}" up -d --force-recreate --no-deps proxy
wait_for_proxy
status 200 /reload-check
verify_tls

[[ "$("${publisher[@]}" --allow-path /reload-check --rollback-to 1 <<'JSON'
{"base_version":3,"author":"integration-test","reason":"Skip expired rules in version 1"}
JSON
)" == 'Confirmed version 4' ]]
python3 - "$LUREPROXY_PUBLISH_STATE" <<'PY'
import json
from pathlib import Path
import sys

record = json.loads((Path(sys.argv[1]) / "current" / "proposal.json").read_text())
assert record["rollback_to"] == 1 and record["rules"] == [], record
PY
expect_startup_failure() {
  local startup
  if startup=$(timeout 15 "${compose[@]}" run --rm --no-deps -T proxy 2>&1); then
    echo 'Proxy started with an unreadable confirmed configuration' >&2
    exit 1
  fi
  if [[ "$startup" != *"$1"* ]]; then
    printf 'Unexpected startup failure:\n%s\n' "$startup" >&2
    exit 1
  fi
}

# A confirmed but inaccessible configuration must never start the base server.
chmod 600 "$LUREPROXY_PUBLISH_STATE/current/caddy.json"
expect_startup_failure 'Cannot read confirmed /publisher/current/caddy.json'
chmod 700 "$LUREPROXY_PUBLISH_STATE"
expect_startup_failure 'Cannot traverse /publisher'
python3 proxy/publish.py --prepare-state
"${compose[@]}" exec -T proxy cat /publisher/current/caddy.json >/dev/null
echo 'Reload, rollback, rule expiration, and restart recovery tests passed.'
