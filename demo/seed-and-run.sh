#!/usr/bin/env bash
set -euo pipefail

repo_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
port=${1:-8090}
if (( $# > 1 )) || [[ ! $port =~ ^[1-9][0-9]{0,4}$ ]] || (( port > 65535 )); then
    printf 'Usage: %s [port]\n' "$0" >&2
    exit 2
fi

php_options=()
if command -v php >/dev/null && ! php -r 'exit(extension_loaded("pdo_sqlite") ? 0 : 1);' && \
    php -d extension=pdo_sqlite -r 'exit(extension_loaded("pdo_sqlite") ? 0 : 1);' 2>/dev/null; then
    php_options=(-d extension=pdo_sqlite)
fi
if ! command -v php >/dev/null || ! php "${php_options[@]}" -r 'exit(PHP_VERSION_ID >= 80401 && extension_loaded("pdo_sqlite") ? 0 : 1);'; then
    printf 'The panel requires PHP 8.4.1 or later with pdo_sqlite enabled.\n' >&2
    exit 1
fi
if [[ ! -f "$repo_root/panel/vendor/autoload.php" ]]; then
    printf 'Install panel dependencies first with composer install --working-dir=panel.\n' >&2
    exit 1
fi

umask 077
demo_dir=$(mktemp -d /tmp/lureproxy-demo.XXXXXXXX)
server_pid=
seed_pid=
cleanup() {
    trap - EXIT
    for pid in "$server_pid" "$seed_pid"; do
        [[ -n $pid ]] || continue
        kill "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    done
    rm -rf -- "$demo_dir"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

export LUREPROXY_PANEL_DATABASE="$demo_dir/events.sqlite"
export LUREPROXY_PUBLISH_STATE="$demo_dir/publish"
export APP_CONFIG_CACHE="$demo_dir/config.php"
LUREPROXY_PANEL_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')
export LUREPROXY_PANEL_PASSWORD
mkdir "$LUREPROXY_PUBLISH_STATE"
python3 -B "$repo_root/events/import_logs.py" --database "$LUREPROXY_PANEL_DATABASE" \
    --site synthetic-demo </dev/null >/dev/null

python3 -u - "$demo_dir" <<'PY' &
import random
import sqlite3
import sys
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

demo_dir = Path(sys.argv[1])
rng = random.Random()
decoys = ("/admin-old", "/backup.zip", "/.env")
legitimate = (
    ("GET", "/", 200),
    ("GET", "/assets/site.css", 200),
    ("GET", "/products", 200),
    ("GET", "/health", 200),
    ("HEAD", "/", 200),
    ("POST", "/api/contact", 201),
    ("GET", "/favicon.ico", 404),
)
visitors = [f"192.0.2.{host}" for host in range(10, 31)]


def event(at, ip, method, path, status, rule=None):
    timestamp = at.isoformat(timespec="microseconds").replace("+00:00", "Z")
    return uuid4().hex, timestamp, "synthetic-demo", ip, method, path, status, rule


def visit(at):
    return event(at, rng.choice(visitors), *rng.choice(legitimate))


def scan(end, ip, count):
    rows = []
    midnight = end.replace(hour=0, minute=0, second=0, microsecond=0)
    for index in range(count):
        status, rule = 200, None
        if index >= 9:
            status, rule = 429, "demo-rate-limit"
        elif index >= 6:
            status, rule = 403, "demo-decoy-block"
        delay = timedelta(milliseconds=120 * (count - 1 - index))
        at = max(midnight, end - delay)
        rows.append(event(at, ip, "GET", decoys[index % len(decoys)], status, rule))
    return rows


def save(db, rows):
    with db:
        db.executemany(
            """
            INSERT INTO access_events
                (event_key, occurred_at, site, client_ip, method, path, status, rule_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )


with closing(sqlite3.connect(demo_dir / "events.sqlite")) as db:
    now = datetime.now(timezone.utc)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start = max(midnight, now - timedelta(minutes=95))
    span = now - start
    history = [visit(start + span * rng.random()) for _ in range(240)]
    for fraction, ip, count in (
        (0.20, "198.51.100.24", 18),
        (0.50, "203.0.113.41", 11),
        (0.75, "198.51.100.24", 21),
        (0.96, "203.0.113.77", 17),
    ):
        history.extend(scan(start + span * fraction, ip, count))
    save(db, history)
    (demo_dir / "ready").touch()

    tick = 0
    while True:
        time.sleep(4)
        tick += 1
        now = datetime.now(timezone.utc)
        rows = [visit(now) for _ in range(rng.randint(1, 4))]
        if tick % 5 == 0:
            ip = rng.choice(("198.51.100.24", "203.0.113.41", "203.0.113.77"))
            rows.extend(scan(now, ip, rng.randint(10, 16)))
        save(db, rows)
PY
seed_pid=$!

until [[ -f "$demo_dir/ready" ]]; do
    kill -0 "$seed_pid" 2>/dev/null || { wait "$seed_pid"; exit 1; }
    sleep 0.1
done

unset PHP_CLI_SERVER_WORKERS
php "${php_options[@]}" -S "127.0.0.1:$port" -t "$repo_root/panel/public" &
server_pid=$!

printf 'Synthetic demo: http://127.0.0.1:%s\nUser: lureproxy\nPassword: %s\n' \
    "$port" "$LUREPROXY_PANEL_PASSWORD"
printf 'Press Ctrl+C to stop the demo and delete its temporary database.\n'
wait -n "$server_pid" "$seed_pid"
