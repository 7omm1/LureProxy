"""Measure access log retention in a disposable, loopback-only Compose project."""

import argparse
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import closing
from datetime import datetime, timezone
from http.client import HTTPSConnection, HTTPException
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import time
from uuid import uuid4


START = "/log-retention-start"
END = "/log-retention-end"
TRAFFIC = (
    [("GET", "/", 200)] * 8
    + [("GET", "/articles", 200)] * 5
    + [("GET", "/assets/main.css", 200)] * 3
    + [("POST", "/api/contact", 204)]
    + [("GET", "/admin-old", 200), ("GET", "/backup.zip", 200), ("GET", "/.env", 200)]
)


def request(connection, method, path, expected):
    body = b'{"message":"synthetic traffic"}' if method == "POST" else None
    connection.request(method, path, body=body)
    reply = connection.getresponse()
    reply.read()
    if reply.status != expected:
        raise HTTPException(f"{method} {path} returned {reply.status}, expected {expected}")


def mark(port, context, path):
    with closing(HTTPSConnection("localhost", port, context=context, timeout=4)) as connection:
        request(connection, "GET", path, 200)


def generate(port, duration, rate, workers, context):
    started = time.monotonic()
    deadline = started + duration

    def worker(index):
        sent = failures = 0
        first_error = None
        with closing(HTTPSConnection("localhost", port, context=context, timeout=4)) as connection:
            while time.monotonic() < deadline:
                due = started + index / rate
                if due >= deadline:
                    break
                delay = due - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                if time.monotonic() >= deadline:
                    break
                sent += 1
                try:
                    request(connection, *TRAFFIC[index % len(TRAFFIC)])
                except (OSError, HTTPException) as error:
                    failures += 1
                    first_error = first_error or str(error)
                    connection.close()
                index += workers
        return sent, failures, first_error

    with ThreadPoolExecutor(max_workers=workers) as executor:
        jobs = [executor.submit(worker, index) for index in range(workers)]
        pending = jobs
        while pending:
            _, pending = wait(pending, timeout=60)
            if pending:
                print(f"Traffic running for {time.monotonic() - started:.0f} seconds", file=sys.stderr, flush=True)
        results = [job.result() for job in jobs]
    elapsed = time.monotonic() - started
    sent = sum(result[0] for result in results)
    return {
        "duration_seconds": round(elapsed, 2),
        "requests": sent,
        "errors": sum(result[1] for result in results),
        "requests_per_second": round(sent / elapsed, 2),
        "first_error": next((result[2] for result in results if result[2]), None),
    }


def measure_logs(proxy, started_at):
    for _ in range(20):
        tail = subprocess.check_output(["docker", "logs", "--tail", "20", proxy], stderr=subprocess.STDOUT)
        if f'"path":"{END}"'.encode() in tail:
            break
        time.sleep(0.25)
    else:
        raise RuntimeError("the end marker never appeared in Docker logs")

    oldest = newest = None
    start_visible = False
    count = 0
    with subprocess.Popen(["docker", "logs", proxy], stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as logs:
        for line in logs.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not event.get("logger", "").startswith("http.log.access.") or event["ts"] < started_at:
                continue
            timestamp = event["ts"]
            oldest = timestamp if oldest is None else min(oldest, timestamp)
            newest = timestamp if newest is None else max(newest, timestamp)
            count += 1
            start_visible |= event.get("path") == START
        if logs.wait() or oldest is None:
            raise RuntimeError("could not read retained access logs")

    path = subprocess.check_output(["docker", "inspect", "--format", "{{.LogPath}}", proxy], text=True).strip()
    files = subprocess.check_output([
        "docker", "run", "--rm", "--network", "none", "-v", f"{Path(path).parent}:/logs:ro", "python:3.13-alpine",
        "python", "-c", "from pathlib import Path; import json; "
        "print(json.dumps(sorted(p.stat().st_size for p in Path('/logs').glob('*-json.log*'))))",
    ], text=True)
    sizes = json.loads(files)
    return {
        "retained_access_events": count,
        "oldest_access_utc": datetime.fromtimestamp(oldest, timezone.utc).isoformat(),
        "newest_access_utc": datetime.fromtimestamp(newest, timezone.utc).isoformat(),
        "retained_seconds": round(newest - oldest, 2),
        "start_marker_retained": start_visible,
        "log_file_sizes_bytes": sizes,
        "log_total_bytes": sum(sizes),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--rate", type=int, default=400)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--port", type=int, default=18446)
    args = parser.parse_args()
    if min(args.seconds, args.rate, args.workers) < 1 or not 1 <= args.port <= 65535:
        parser.error("duration, rate and workers must be positive, and the port must be valid")

    root = Path(__file__).resolve().parent.parent
    compose = ["docker", "compose", "-f", str(root / "compose.yaml"),
               "-p", f"lureproxy-retention-{uuid4().hex[:12]}"]
    env = dict(os.environ, LUREPROXY_PORT=str(args.port))
    context = ssl._create_unverified_context()  # The isolated project issues a test CA.
    try:
        subprocess.run([*compose, "up", "-d"], env=env, check=True)
        for _ in range(40):
            try:
                with closing(HTTPSConnection("localhost", args.port, context=context, timeout=2)) as connection:
                    request(connection, "GET", "/", 200)
                break
            except (OSError, HTTPException):
                time.sleep(1)
        else:
            raise RuntimeError("the isolated proxy did not start")

        started_at = time.time()
        mark(args.port, context, START)
        traffic = generate(args.port, args.seconds, args.rate, args.workers, context)
        mark(args.port, context, END)
        proxy = subprocess.check_output([*compose, "ps", "-q", "proxy"], env=env, text=True).strip()
        retained = measure_logs(proxy, started_at)
        print(json.dumps({"target_requests_per_second": args.rate, "workers": args.workers, **traffic, **retained}, indent=2))
        if traffic["errors"] or not traffic["requests"]:
            sys.exit(1)
    finally:
        subprocess.run([*compose, "down", "-v", "--remove-orphans"], env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
