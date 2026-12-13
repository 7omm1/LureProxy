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

from import_logs import LABEL, import_snapshot


def collect(database, site, compose):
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
            counts, latest = import_snapshot(database, logs.stdout, site)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--site", required=True)
    parser.add_argument("--compose-file", action="append", default=[])
    parser.add_argument("--interval", type=int, help="repeat every N seconds (default: collect once)")
    args = parser.parse_args()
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
                    counts = collect(database, args.site, compose)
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
