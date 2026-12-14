"""Generate synthetic HTTP traffic for local Compose measurements."""

from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import closing
from http.client import HTTPException
from math import ceil
import sys
import time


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


def generate(connection_factory, traffic, duration, rate, workers, *, measure_latency=False):
    started = time.monotonic()
    deadline = started + duration

    def worker(index):
        sent = failures = 0
        first_error = None
        latencies = []
        with closing(connection_factory()) as connection:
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
                before = time.perf_counter() if measure_latency else None
                try:
                    request(connection, *traffic[index % len(traffic)])
                except (OSError, HTTPException) as error:
                    failures += 1
                    first_error = first_error or str(error)
                    connection.close()
                else:
                    if before is not None:
                        latencies.append((time.perf_counter() - before) * 1000)
                index += workers
        return sent, failures, first_error, latencies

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
    summary = {
        "duration_seconds": round(elapsed, 2),
        "requests": sent,
        "errors": sum(result[1] for result in results),
        "requests_per_second": round(sent / elapsed, 2),
        "first_error": next((result[2] for result in results if result[2]), None),
    }
    if measure_latency:
        samples = sorted(value for result in results for value in result[3])
        summary["latency_ms"] = {
            f"p{p}": round(samples[ceil(len(samples) * p / 100) - 1], 3) if samples else None
            for p in (50, 95, 99)
        }
    return summary
