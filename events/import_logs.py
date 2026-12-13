"""Import a snapshot from `docker compose logs --timestamps --no-log-prefix` into SQLite."""

import argparse
from datetime import datetime
import hashlib
import ipaddress
import json
import os
import re
import sqlite3
import sys


MAX_LOG_LINE = 128 * 1024
TIMESTAMP = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?Z")
LABEL = re.compile(r"[a-zA-Z0-9_-]{1,64}")
METHOD = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]{1,32}")

SCHEMA = """
CREATE TABLE IF NOT EXISTS access_events (
    event_key TEXT PRIMARY KEY,
    occurred_at TEXT NOT NULL,
    site TEXT NOT NULL,
    client_ip TEXT NOT NULL,
    method TEXT NOT NULL,
    path TEXT NOT NULL,
    status INTEGER NOT NULL,
    rule_id TEXT
);
CREATE INDEX IF NOT EXISTS access_events_site_time ON access_events (site, occurred_at DESC);
"""


def access_event(line, site):
    timestamp, _, payload = line.partition(b" ")
    event = json.loads(payload)
    if not isinstance(event, dict):
        raise ValueError("log entry must be an object")
    logger = event.get("logger", "")
    if not isinstance(logger, str) or not logger.startswith("http.log.access."):
        return None

    match = TIMESTAMP.fullmatch(timestamp.decode("ascii"))
    if match is None:
        raise ValueError("missing Docker UTC timestamp")
    seconds, fraction = match.groups()
    datetime.fromisoformat(seconds)
    occurred_at = f"{seconds}.{(fraction or '').ljust(9, '0')}Z"

    address = event["client_ip"]
    if not isinstance(address, str) or "%" in address:
        raise ValueError("invalid connection address")
    client_ip = str(ipaddress.ip_address(address))
    method, path, status = event["method"], event["path"], event["status"]
    rule_id = event.get("rule_id")
    if not isinstance(method, str) or not METHOD.fullmatch(method):
        raise ValueError("invalid HTTP method")
    if not isinstance(path, str):
        raise ValueError("invalid request path")
    path = path.partition("?")[0]
    if not path.startswith("/") or len(path.encode("utf-8")) > 32768 or any(
        ord(char) < 32 or ord(char) == 127 for char in path
    ):
        raise ValueError("invalid request path")
    if type(status) is not int or not 100 <= status <= 599:
        raise ValueError("invalid HTTP status")
    if rule_id is not None and (not isinstance(rule_id, str) or not LABEL.fullmatch(rule_id)):
        raise ValueError("invalid rule identifier")

    fields = (occurred_at, site, client_ip, method, path, status, rule_id)
    key = hashlib.sha256(json.dumps(fields, ensure_ascii=True).encode("ascii")).hexdigest()
    return (key, *fields)


def import_snapshot(database, stream, site):
    database.executescript(SCHEMA)
    counts = dict(imported=0, duplicate=0, ignored=0, invalid=0)
    latest = None
    for number, line in enumerate(iter(lambda: stream.readline(MAX_LOG_LINE + 1), b""), 1):
        if len(line) > MAX_LOG_LINE:
            while line and not line.endswith(b"\n"):
                line = stream.readline(MAX_LOG_LINE + 1)
            counts["invalid"] += 1
        else:
            try:
                event = access_event(line, site)
            except (KeyError, ValueError, RecursionError):
                counts["invalid"] += 1
            else:
                if event is None:
                    counts["ignored"] += 1
                else:
                    if latest is None or event[1] > latest:
                        latest = event[1]
                    insert = database.execute(
                        "INSERT INTO access_events "
                        "(event_key, occurred_at, site, client_ip, method, path, status, rule_id) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(event_key) DO NOTHING", event,
                    )
                    counts["imported" if insert.rowcount else "duplicate"] += 1
        if number % 500 == 0:
            database.commit()
    database.commit()
    return counts, latest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--site", required=True)
    args = parser.parse_args()
    if not LABEL.fullmatch(args.site):
        parser.error("--site must contain 1–64 ASCII letters, digits, underscores or hyphens")
    os.umask(0o077)
    try:
        with sqlite3.connect(args.database) as database:
            counts, _ = import_snapshot(database, sys.stdin.buffer, args.site)
    except (OSError, sqlite3.Error) as error:
        sys.exit(f"Import failed: {error}")
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
