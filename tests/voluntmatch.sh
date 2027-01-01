#!/usr/bin/env bash
# Exercise a trusted VoluntMatch checkout without mounting its live working tree.
set -euo pipefail
source_dir=$(realpath "${1:?Pass a VoluntMatch checkout with Composer dependencies installed}")
cd "$(dirname "$0")/.."
revision=$(git -C "$source_dir" rev-parse HEAD)
test -f "$source_dir/vendor/autoload.php"
git -C "$source_dir" diff --quiet HEAD -- composer.json composer.lock
scratch=$(mktemp -d)
export COMPOSE_PROJECT_NAME="lureproxy-vm-${scratch##*.}"
COMPOSE_PROJECT_NAME=${COMPOSE_PROJECT_NAME,,}
export LUREPROXY_ORIGIN_NETWORK="$COMPOSE_PROJECT_NAME-origin"
export LUREPROXY_UPSTREAM="voluntmatch:8000"
export LUREPROXY_PORT="${LUREPROXY_TEST_PORT:-19443}"
origin="$COMPOSE_PROJECT_NAME-app"
compose=(docker compose -f compose.private-origin.yaml)
cleanup() {
  "${compose[@]}" down -v >/dev/null 2>&1 || true
  docker rm -f "$origin" >/dev/null 2>&1 || true
  docker network rm "$LUREPROXY_ORIGIN_NETWORK" >/dev/null 2>&1 || true
  rm -rf "$scratch"
}
trap cleanup EXIT
mkdir "$scratch/app"
git -C "$source_dir" archive "$revision" app artisan bootstrap config database lang public resources routes storage composer.json composer.lock |
  tar -x -C "$scratch/app"
cp -a "$source_dir/vendor" "$scratch/app/"
url="https://localhost:$LUREPROXY_PORT"
echo "Testing VoluntMatch $revision with LureProxy $(git rev-parse HEAD)"
docker network create --internal "$LUREPROXY_ORIGIN_NETWORK" >/dev/null
docker run -d --pull never --name "$origin" --network "$LUREPROXY_ORIGIN_NETWORK" \
  --network-alias voluntmatch --user "$(id -u):$(id -g)" --cap-drop ALL \
  -v "$scratch/app:/app" -w /app -e APP_ENV=testing -e APP_URL="$url" \
  -e DB_CONNECTION=sqlite -e DB_DATABASE=/app/test.sqlite -e SESSION_DRIVER=file \
  -e SESSION_SECURE_COOKIE=true -e CACHE_STORE=array -e MAIL_MAILER=array \
  -e QUEUE_CONNECTION=sync php:8.5-cli sh -ec '
    APP_KEY=base64:$(php -r "echo base64_encode(random_bytes(32));")
    export APP_KEY
    touch test.sqlite
    php artisan migrate --force
    exec php -S 0.0.0.0:8000 -t public public/index.php
  ' >/dev/null
"${compose[@]}" up -d --build --wait
ca="$scratch/root.crt"
for attempt in {1..30}; do
  if "${compose[@]}" exec -T proxy cat /data/caddy/pki/authorities/local/root.crt > "$ca" 2>/dev/null; then
    break
  fi
  sleep 1
done
test -s "$ca"
https=(curl --noproxy '*' --cacert "$ca" --max-time 8 -sS)
check_site() {
  python3 proxy/check_private_origin.py --network "$LUREPROXY_ORIGIN_NETWORK" --proxy "$1" --origin "$origin"
  for path in / /login /contacto /politica-privacidad /oportunidades /ongs; do
    status=$("${https[@]}" --retry 5 --retry-connrefused --retry-delay 1 -o "$scratch/page" -w '%{http_code}' "$url$path")
    [[ "$status" == 200 ]] || { echo "$path returned $status" >&2; return 1; }
  done
  for path in /admin-old /backup.zip /.env; do
    "${https[@]}" -f "$url$path" | grep -Fq 'The requested resource is unavailable.'
  done
}
contact_token() {
  "${https[@]}" -f "$@" "$url/contacto" |
    python3 -c 'import re, sys; print(re.search(r"name=\"_token\"\s+value=\"([^\"]+)\"", sys.stdin.read())[1])'
}
before=$("${compose[@]}" ps -q proxy)
check_site "$before"
token=$(contact_token -c "$scratch/cookies")
independent=$(contact_token)
[[ "$token" != "$independent" ]]
"${compose[@]}" up -d --force-recreate --wait proxy
after=$("${compose[@]}" ps -q proxy)
[[ -n "$after" && "$before" != "$after" ]]
check_site "$after"
restored=$(contact_token -b "$scratch/cookies")
[[ "$token" == "$restored" ]]
echo 'VoluntMatch passed: six routes, three decoys, original CA and session continuity across proxy recreation.'
