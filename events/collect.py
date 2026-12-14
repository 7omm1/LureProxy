"""Collect locally retained Caddy access logs from a Compose project."""

import argparse
from contextlib import closing
from datetime import datetime, timedelta
import json
import os
import sqlite3
import subprocess
import sys
import time

from import_logs import LABEL, SCHEMA, add_retention_option, import_snapshot, retention_days


def collect(database, site, compose, days=None):
    database.execute("""
        CREATE TABLE IF NOT EXISTS collection_checkpoints (
            site TEXT PRIMARY KEY,
            latest TEXT NOT NULL
        )
    """)
    checkpoint = database.execute(
        "SELECT latest FROM collection_checkpoints WHERE site = ?", (site,),
    ).fetchone()
    command = [*compose, "logs", "--timestamps", "--no-log-prefix", "--no-color"]
    if checkpoint:
        # Use a short overlap and let the event key deduplicate replayed rows.
        seconds = datetime.fromisoformat(checkpoint[0][:19]) - timedelta(seconds=2)
        command.extend(["--since", seconds.isoformat() + "Z"])
    with subprocess.Popen([*command, "proxy"], stdout=subprocess.PIPE) as logs:
        try:
            counts, latest = import_snapshot(database, logs.stdout, site, days)
            if logs.wait():
                raise RuntimeError(f"docker compose logs exited with status {logs.returncode}")
        finally:
            if logs.poll() is None:
                logs.kill()
    if latest is not None:
        with database:
            database.execute("""
                INSERT INTO collection_checkpoints (site, latest) VALUES (?, ?)
                ON CONFLICT(site) DO UPDATE SET latest = excluded.latest
                WHERE excluded.latest > collection_checkpoints.latest
            """, (site, latest))
    return counts


def record_status(database, site, compose, interval, counts):
    collected = counts is not None
    proxy_running = origin_running = None
    try:
        services = subprocess.run(
            [*compose, "ps", "--status", "running", "--services", "proxy", "origin"],
            capture_output=True, text=True, check=True, timeout=5,
        ).stdout.splitlines()
        proxy_running = int("proxy" in services)
        origin_running = int("origin" in services)
    except (OSError, subprocess.SubprocessError) as error:
        print(f"Service state unavailable: {error}", file=sys.stderr, flush=True)

    now = int(time.time())
    database.executescript(SCHEMA + """
        CREATE TABLE IF NOT EXISTS collection_status (
            site TEXT PRIMARY KEY,
            observed_at INTEGER NOT NULL,
            last_success INTEGER,
            interval_seconds INTEGER,
            collection_ok INTEGER NOT NULL,
            proxy_running INTEGER,
            origin_running INTEGER
        );
        CREATE TABLE IF NOT EXISTS collection_metrics (
            site TEXT PRIMARY KEY,
            collected_at INTEGER NOT NULL,
            imported INTEGER NOT NULL,
            duplicate INTEGER NOT NULL,
            ignored INTEGER NOT NULL,
            invalid INTEGER NOT NULL,
            pruned INTEGER,
            expired INTEGER
        );
    """)
    with database:
        status = database.execute("""
            INSERT INTO collection_status (site, observed_at, last_success, interval_seconds,
                                           collection_ok, proxy_running, origin_running)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(site) DO UPDATE SET
                observed_at = excluded.observed_at,
                last_success = COALESCE(excluded.last_success, collection_status.last_success),
                interval_seconds = excluded.interval_seconds,
                collection_ok = excluded.collection_ok,
                proxy_running = excluded.proxy_running,
                origin_running = excluded.origin_running
            WHERE excluded.observed_at >= collection_status.observed_at
        """, (site, now, now if collected else None, interval, int(collected), proxy_running, origin_running))
        if collected and status.rowcount:
            database.execute("""
                INSERT INTO collection_metrics (site, collected_at, imported, duplicate, ignored,
                                                invalid, pruned, expired)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(site) DO UPDATE SET
                    collected_at = excluded.collected_at,
                    imported = excluded.imported,
                    duplicate = excluded.duplicate,
                    ignored = excluded.ignored,
                    invalid = excluded.invalid,
                    pruned = excluded.pruned,
                    expired = excluded.expired
            """, (site, now, counts["imported"], counts["duplicate"], counts["ignored"],
                  counts["invalid"], counts.get("pruned"), counts.get("expired")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--site", required=True)
    parser.add_argument("--compose-file", action="append", default=[])
    parser.add_argument("--interval", type=int, help="repeat every N seconds (default: collect once)")
    add_retention_option(parser)
    args = parser.parse_args()
    days = retention_days(parser, args)
    if not LABEL.fullmatch(args.site):
        parser.error("--site must contain 1–64 ASCII letters, digits, underscores or hyphens")
    if args.interval is not None and args.interval < 1:
        parser.error("--interval must be at least one second")
    compose = ["docker", "compose"]
    for file in args.compose_file:
        compose.extend(["-f", file])
    os.umask(0o077)
    try:
        while True:
            try:
                with closing(sqlite3.connect(args.database)) as database:
                    try:
                        counts = collect(database, args.site, compose, days)
                    except (OSError, RuntimeError, sqlite3.Error):
                        database.rollback()
                        try:
                            record_status(database, args.site, compose, args.interval, counts=None)
                        except sqlite3.Error as error:
                            print(f"Could not save collection status: {error}", file=sys.stderr, flush=True)
                        raise
                    record_status(database, args.site, compose, args.interval, counts)
                print(json.dumps(counts), flush=True)
            except (OSError, RuntimeError, sqlite3.Error) as error:
                if args.interval is None:
                    sys.exit(f"Collection failed: {error}")
                print(f"Collection failed: {error}", file=sys.stderr, flush=True)
            if args.interval is None:
                return
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return


if __name__ == "__main__":
    main()
