"""Compare the example origin and two Caddy configurations on loopback."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection, HTTPSConnection, HTTPException
import json
import os
from pathlib import Path
import platform
import ssl
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
import time
from uuid import uuid4

from local_traffic import TRAFFIC, generate, request


BASELINE = """{
    admin off
    skip_install_trust
    auto_https disable_redirects
}
https://localhost {
    tls internal
    reverse_proxy origin:8000
}
"""
READY = "/benchmark-ready"
FINISHED = "/benchmark-finished"
MEASURED_PATHS = {path for _, path, _ in TRAFFIC}


def memory_bytes(usage):
    value = usage.split("/", 1)[0].strip()
    units = {"B": 1, "kB": 1000, "MB": 1000**2, "GB": 1000**3,
             "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3, "TiB": 1024**4}
    for position, character in enumerate(value):
        if character.isalpha():
            return round(float(value[:position]) * units[value[position:]])
    raise ValueError(f"missing unit in Docker memory usage: {usage}")


def sample_resources(containers, finished):
    samples = {role: [] for role in containers}
    roles = {container: role for role, container in containers.items()}
    command = ["docker", "stats", "--no-stream", "--no-trunc", "--format", "{{json .}}", *roles]
    errors = 0
    first_error = None
    while not finished.is_set():
        try:
            output = subprocess.check_output(command, text=True, timeout=5)
            batch = {}
            for line in output.splitlines():
                stats = json.loads(line)
                batch[roles[stats["ID"]]] = (
                    float(stats["CPUPerc"].removesuffix("%")), memory_bytes(stats["MemUsage"]),
                )
            if batch.keys() != samples.keys():
                raise ValueError("Docker statistics are missing a benchmark container")
        except (OSError, subprocess.SubprocessError, ValueError, KeyError) as error:
            errors += 1
            first_error = first_error or str(error)
        else:
            if not finished.is_set():
                for role, sample in batch.items():
                    samples[role].append(sample)
        finished.wait(1)

    summary = {}
    for role, values in samples.items():
        cpu, memory = zip(*values) if values else ((), ())
        summary[role] = {
            "samples": len(values),
            "cpu_mean_percent": round(sum(cpu) / len(cpu), 2) if cpu else None,
            "cpu_peak_percent": max(cpu, default=None),
            "memory_peak_bytes": max(memory, default=None),
        }
    return {"sample_errors": errors, "first_sample_error": first_error, "containers": summary}


def measure(factory, args, containers):
    deadline = time.monotonic() + 20
    while True:
        try:
            with closing(factory()) as connection:
                request(connection, "GET", READY, 200)
            break
        except (OSError, HTTPException) as error:
            if time.monotonic() >= deadline:
                raise RuntimeError(f"benchmark endpoint did not become ready: {error}") from error
            time.sleep(0.5)
    def traffic():
        return generate(factory, TRAFFIC, args.seconds, args.rate, args.workers, measure_latency=True)

    if not args.sample_resources:
        return traffic()
    finished = Event()
    with ThreadPoolExecutor(max_workers=1) as executor:
        profile = executor.submit(sample_resources, containers, finished)
        try:
            result = traffic()
        finally:
            finished.set()
        result["resources"] = profile.result()
    return result


def retained_accesses(compose, env):
    proxy = subprocess.check_output([*compose, "ps", "-q", "proxy"], env=env, text=True).strip()
    for _ in range(20):
        tail = subprocess.check_output(["docker", "logs", "--tail", "20", proxy], stderr=subprocess.STDOUT)
        if f'"path":"{FINISHED}"'.encode() in tail:
            break
        time.sleep(0.25)
    else:
        raise RuntimeError("benchmark end marker did not appear in the access logs")

    with subprocess.Popen(["docker", "logs", proxy], stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as logs:
        count = 0
        for line in logs.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("logger", "").startswith("http.log.access.") and event.get("path") in MEASURED_PATHS:
                count += 1
        if logs.wait():
            raise RuntimeError("could not read proxy access logs")
    return count


def compare(root, scratch, args):
    origin_override = scratch / "origin.json"
    origin_override.write_text(json.dumps({
        "services": {"origin": {"ports": ["127.0.0.1::8000"], "networks": ["backend", "measurement"]}},
        "networks": {"measurement": {}},
    }), encoding="utf-8")
    config = scratch / "baseline.caddy"
    config.write_text(BASELINE, encoding="utf-8")
    baseline_override = scratch / "baseline.json"
    baseline_override.write_text(json.dumps({
        "services": {"proxy": {"volumes": [f"{config}:/etc/caddy/Caddyfile:ro"]}},
    }), encoding="utf-8")
    compose = ["docker", "compose", "-f", str(root / "compose.yaml"),
               "-f", str(origin_override), "-p", f"lureproxy-benchmark-{uuid4().hex[:12]}"]
    baseline = [*compose, "-f", str(baseline_override)]
    env = dict(os.environ, LUREPROXY_PORT=str(args.port),
               LUREPROXY_DECOY_ROUTES=str(root / "proxy/decoy-routes.caddy"))
    context = ssl._create_unverified_context()  # The isolated project uses a test CA.

    def proxy_connection():
        return HTTPSConnection("localhost", args.port, context=context, timeout=4)

    def containers(*services):
        if not args.sample_resources:
            return {}
        return {
            service: subprocess.check_output([*compose, "ps", "-q", service], env=env, text=True).strip()
            for service in services
        }

    try:
        subprocess.run([*baseline, "up", "-d"], env=env, check=True)
        address = subprocess.check_output([*compose, "port", "origin", "8000"], env=env, text=True).strip()
        origin_port = int(address.rsplit(":", 1)[1])
        origin = measure(lambda: HTTPConnection("127.0.0.1", origin_port, timeout=4), args,
                         containers("origin"))
        plain = measure(proxy_connection, args, containers("origin", "proxy"))
        subprocess.run([*compose, "up", "-d", "--force-recreate", "--no-deps", "proxy"], env=env, check=True)
        full = measure(proxy_connection, args, containers("origin", "proxy"))
        with closing(proxy_connection()) as connection:
            request(connection, "GET", FINISHED, 200)
        logs = retained_accesses(compose, env)
        full["retained_access_events"] = logs
        full["requests_minus_retained_access_events"] = full["requests"] - logs
        return {"origin_http": origin, "caddy_https_baseline": plain, "lureproxy_https": full}
    finally:
        subprocess.run([*compose, "down", "-v", "--remove-orphans"], env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=10, help="duration per configuration")
    parser.add_argument("--rate", type=int, default=200)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--port", type=int, default=18446)
    parser.add_argument("--sample-resources", action="store_true", help="sample CPU and memory using Docker stats")
    args = parser.parse_args()
    if min(args.seconds, args.rate, args.workers) < 1 or not 1 <= args.port <= 65535:
        parser.error("duration, rate and workers must be positive, and the port must be valid")

    root = Path(__file__).resolve().parent.parent
    with TemporaryDirectory(prefix="lureproxy-performance-") as temporary:
        results = compare(root, Path(temporary), args)
    print(json.dumps({
        "platform": platform.platform(),
        "logical_cpus": os.cpu_count(),
        "compose": subprocess.check_output(["docker", "compose", "version", "--short"], text=True).strip(),
        "seconds_per_configuration": args.seconds,
        "target_requests_per_second": args.rate,
        "workers": args.workers,
        "results": results,
    }, indent=2))
    if any(result["errors"] or not result["requests"] for result in results.values()) or (
        args.sample_resources and any(
            not container["samples"] for result in results.values()
            for container in result["resources"]["containers"].values()
        )
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
