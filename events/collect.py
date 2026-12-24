"""Collect locally retained Caddy access logs from a Compose project."""

import argparse
from contextlib import closing
from datetime import datetime, timedelta
from http.client import HTTPSConnection, HTTPException
import json
import os
import re
import selectors
import socket
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

from import_logs import LABEL, SCHEMA, add_retention_option, import_snapshot, retention_days

LOGS_TIMEOUT = 60
MAX_SNAPSHOT_BYTES = 64 * 1024 * 1024


def capture_logs(command, snapshot, max_bytes):
    deadline = time.monotonic() + LOGS_TIMEOUT
    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                size = 0
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise RuntimeError(f"docker compose logs timed out after {LOGS_TIMEOUT} seconds")
                    chunk = os.read(process.stdout.fileno(), 65536)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > max_bytes:
                        raise RuntimeError(f"docker compose logs exceeded {max_bytes} bytes")
                    snapshot.write(chunk)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError(f"docker compose logs timed out after {LOGS_TIMEOUT} seconds")
            try:
                status = process.wait(timeout=remaining)
            except subprocess.TimeoutExpired as error:
                raise RuntimeError(f"docker compose logs timed out after {LOGS_TIMEOUT} seconds") from error
            if status:
                raise RuntimeError(f"docker compose logs exited with status {status}")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


def collect(database, site, compose, days=None, max_snapshot_bytes=MAX_SNAPSHOT_BYTES):
    # Some Compose versions can reuse an existing project even when an explicit
    # configuration file has disappeared. Treat that as a failed capture.
    for index, value in enumerate(compose):
        if value == "-f" and not os.path.isfile(compose[index + 1]):
            raise RuntimeError(f"Compose file is unavailable: {compose[index + 1]}")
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
    # Capture to a temporary file so a failed or stalled Docker command cannot
    # leave a partial snapshot in the database or block the collector forever.
    with tempfile.TemporaryFile() as snapshot:
        capture_logs([*command, "proxy"], snapshot, max_snapshot_bytes)
        snapshot.seek(0)
        counts, latest = import_snapshot(database, snapshot, site, days)
    if latest is not None:
        with database:
            database.execute("""
                INSERT INTO collection_checkpoints (site, latest) VALUES (?, ?)
                ON CONFLICT(site) DO UPDATE SET latest = excluded.latest
                WHERE excluded.latest > collection_checkpoints.latest
            """, (site, latest))
    return counts


class LocalHTTPSConnection(HTTPSConnection):
    def connect(self):
        self.sock = socket.create_connection(("127.0.0.1", self.port), self.timeout, self.source_address)
        try:
            self.sock = self._context.wrap_socket(self.sock, server_hostname=self.host)
        except Exception:
            self.sock.close()
            self.sock = None
            raise


def check_http(url, ca_file=None):
    parts = urlsplit(url)
    try:
        context = ssl.create_default_context(cafile=ca_file)
        connection = LocalHTTPSConnection(parts.hostname, parts.port or 443, timeout=5, context=context)
        try:
            connection.request("GET", parts.path or "/")
            return int(connection.getresponse().status == 200)
        finally:
            connection.close()
    except (OSError, HTTPException, ValueError):
        return 0


def storage_free_bytes(database):
    row = database.execute("PRAGMA database_list").fetchone()
    database_path = row[2] if row else ""

    def available(path):
        if not path:
            return None
        try:
            stats = os.statvfs(path)
            return min(stats.f_bavail * stats.f_frsize, sys.maxsize)
        except OSError:
            return None

    return available(database_path), available(tempfile.gettempdir())


def record_status(database, site, compose, interval, counts, alert_cooldown=None, origin_container=None,
                  http_check_url=None, http_ca_file=None, min_free_mib=None):
    collected = counts is not None
    proxy_running = origin_running = None
    try:
        requested_services = ["proxy"] if origin_container else ["proxy", "origin"]
        services = subprocess.run(
            [*compose, "ps", "--status", "running", "--services", *requested_services],
            capture_output=True, text=True, check=True, timeout=5,
        ).stdout.splitlines()
        proxy_running = int("proxy" in services)
        if not origin_container:
            origin_running = int("origin" in services)
    except (OSError, subprocess.SubprocessError) as error:
        print(f"Service state unavailable: {error}", file=sys.stderr, flush=True)

    if origin_container:
        try:
            state = subprocess.run(
                ["docker", "inspect", "--format", "{{.State.Running}}", "--", origin_container],
                capture_output=True, text=True, check=True, timeout=5,
            ).stdout.strip()
            if state not in ("true", "false"):
                raise ValueError("unexpected container state")
            origin_running = int(state == "true")
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            print(f"Origin state unavailable: {error}", file=sys.stderr, flush=True)

    http_ok = check_http(http_check_url, http_ca_file) if http_check_url else None
    storage = storage_free_bytes(database) if min_free_mib is not None else None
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
        CREATE TABLE IF NOT EXISTS collection_http_status (
            site TEXT PRIMARY KEY,
            observed_at INTEGER NOT NULL,
            http_ok INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS collection_storage_status (
            site TEXT PRIMARY KEY,
            observed_at INTEGER NOT NULL,
            min_free_mib INTEGER NOT NULL,
            database_free_bytes INTEGER,
            temporary_free_bytes INTEGER
        );
    """)
    alert = None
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
        if status.rowcount:
            if http_ok is None:
                database.execute("DELETE FROM collection_http_status WHERE site = ?", (site,))
            else:
                database.execute("""
                    INSERT INTO collection_http_status (site, observed_at, http_ok) VALUES (?, ?, ?)
                    ON CONFLICT(site) DO UPDATE SET observed_at = excluded.observed_at, http_ok = excluded.http_ok
                    WHERE excluded.observed_at >= collection_http_status.observed_at
                """, (site, now, http_ok))
            if storage is None:
                database.execute("DELETE FROM collection_storage_status WHERE site = ?", (site,))
            else:
                database.execute("""
                    INSERT INTO collection_storage_status
                        (site, observed_at, min_free_mib, database_free_bytes, temporary_free_bytes)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(site) DO UPDATE SET
                        observed_at = excluded.observed_at, min_free_mib = excluded.min_free_mib,
                        database_free_bytes = excluded.database_free_bytes,
                        temporary_free_bytes = excluded.temporary_free_bytes
                    WHERE excluded.observed_at >= collection_storage_status.observed_at
                """, (site, now, min_free_mib, *storage))
        if status.rowcount and alert_cooldown is not None:
            issues = []
            if not collected:
                issues.append("collection_failed")
            if proxy_running is None or origin_running is None:
                issues.append("service_state_unavailable")
            if proxy_running == 0:
                issues.append("proxy_stopped")
            if origin_running == 0:
                issues.append("origin_stopped")
            if http_ok == 0:
                issues.append("http_check_failed")
            if storage is not None:
                if None in storage:
                    issues.append("storage_state_unavailable")
                if any(value is not None and value < min_free_mib * 1024 * 1024 for value in storage):
                    issues.append("storage_low")
            alert = record_alert(database, site, now, issues, alert_cooldown)
    if alert is not None:
        print(json.dumps(alert), file=sys.stderr, flush=True)


def record_alert(database, site, now, issues, cooldown):
    database.execute("""
        CREATE TABLE IF NOT EXISTS collection_alerts (
            site TEXT PRIMARY KEY,
            last_alert_at INTEGER NOT NULL,
            active INTEGER NOT NULL
        )
    """)
    if issues:
        change = database.execute("""
            INSERT INTO collection_alerts (site, last_alert_at, active) VALUES (?, ?, 1)
            ON CONFLICT(site) DO UPDATE SET last_alert_at = excluded.last_alert_at, active = 1
            WHERE collection_alerts.last_alert_at <= ?
        """, (site, now, now - cooldown))
    else:
        change = database.execute(
            "UPDATE collection_alerts SET active = 0 WHERE site = ? AND active = 1", (site,)
        )
    if change.rowcount:
        return {"type": "collection_alert", "site": site, "observed_at": now,
                "state": "warning" if issues else "recovered", "issues": issues}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--site", required=True)
    parser.add_argument("--compose-file", action="append", default=[])
    parser.add_argument("--origin-container", metavar="NAME_OR_ID",
                        help="inspect a separately managed Docker container for origin state")
    parser.add_argument("--http-check-url", metavar="URL",
                        help="check an HTTPS hostname on local loopback for an HTTP 200 response")
    parser.add_argument("--http-ca-file", metavar="FILE", help="CA certificate for the local HTTPS check")
    parser.add_argument("--interval", type=int, help="repeat every N seconds (default: collect once)")
    parser.add_argument("--max-snapshot-mib", type=int, default=MAX_SNAPSHOT_BYTES // (1024 * 1024), metavar="MIB",
                        help="maximum temporary capture size in MiB (1–1024; default: 64)")
    parser.add_argument("--alert-cooldown", type=int, metavar="SECONDS",
                        help="emit local warnings at most once per site per SECONDS")
    parser.add_argument("--min-free-mib", type=int, metavar="MIB",
                        help="warn below MIB free in the database and temporary filesystems")
    add_retention_option(parser)
    args = parser.parse_args()
    days = retention_days(parser, args)
    if not LABEL.fullmatch(args.site):
        parser.error("--site must contain 1–64 ASCII letters, digits, underscores or hyphens")
    if args.interval is not None and args.interval < 1:
        parser.error("--interval must be at least one second")
    if not 1 <= args.max_snapshot_mib <= 1024:
        parser.error("--max-snapshot-mib must be between 1 and 1024")
    if args.alert_cooldown is not None and not 1 <= args.alert_cooldown <= sys.maxsize:
        parser.error("--alert-cooldown must be a positive number of seconds")
    if args.min_free_mib is not None and not 1 <= args.min_free_mib <= sys.maxsize // (1024 * 1024):
        parser.error("--min-free-mib must be a positive number of MiB")
    if args.origin_container is not None and not args.origin_container.strip():
        parser.error("--origin-container must not be empty")
    if args.http_ca_file and not args.http_check_url:
        parser.error("--http-ca-file requires --http-check-url")
    if args.http_check_url:
        try:
            url = urlsplit(args.http_check_url)
            port = url.port
            host = url.hostname or ""
            labels = host.split(".")
            valid_host = len(host) <= 253 and all(
                re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label, re.ASCII) for label in labels
            )
            if (url.scheme != "https" or not valid_host or url.username is not None
                    or url.password is not None or url.query or url.fragment or port == 0):
                raise ValueError
        except ValueError:
            parser.error("--http-check-url must be an HTTPS URL with an ASCII hostname and without credentials, query or fragment")
    compose = ["docker", "compose"]
    for file in args.compose_file:
        compose.extend(["-f", file])
    os.umask(0o077)
    try:
        while True:
            try:
                with closing(sqlite3.connect(args.database)) as database:
                    try:
                        counts = collect(database, args.site, compose, days,
                                         max_snapshot_bytes=args.max_snapshot_mib * 1024 * 1024)
                    except (OSError, RuntimeError, sqlite3.Error):
                        database.rollback()
                        try:
                            record_status(database, args.site, compose, args.interval,
                                          counts=None, alert_cooldown=args.alert_cooldown,
                                          origin_container=args.origin_container, http_check_url=args.http_check_url,
                                          http_ca_file=args.http_ca_file, min_free_mib=args.min_free_mib)
                        except sqlite3.Error as error:
                            print(f"Could not save collection status: {error}", file=sys.stderr, flush=True)
                        raise
                    record_status(database, args.site, compose, args.interval, counts, args.alert_cooldown,
                                  origin_container=args.origin_container, http_check_url=args.http_check_url,
                                  http_ca_file=args.http_ca_file, min_free_mib=args.min_free_mib)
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
