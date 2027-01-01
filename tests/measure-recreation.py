"""Measure fresh HTTPS connections during a disposable pilot replacement or reload."""

from contextlib import closing
import http.client
import json
import os
import re
import ssl
import subprocess
import sys
import time


project = os.environ.get("COMPOSE_PROJECT_NAME", "")
if not re.fullmatch(r"lureproxy-private-[0-9]+-[0-9]+", project):
    sys.exit("Run via LUREPROXY_TEST_RECREATE=1 bash tests/private-origin.sh")
port = int(sys.argv[1])
target = sys.argv[3] if len(sys.argv) == 4 else None
context = ssl.create_default_context(cafile=sys.argv[2])


def connect(timeout):
    return http.client.HTTPSConnection("localhost", port, context=context, timeout=timeout)


def probe():
    with closing(connect(0.5)) as client:
        client.request("GET", "/")
        response = client.getresponse()
        valid = response.status == 200 and response.read() == b"LureProxy example origin\n"
        return valid, response.getheader("X-Pilot-Trial")


with closing(connect(10)) as stream:
    stream.request("GET", "/stream")
    response = stream.getresponse()
    if response.status != 200 or response.read(1024) != b"x" * 1024:
        sys.exit("Expected the start of the test stream")
    valid, initial = probe()
    if not valid or (target and initial == target):
        sys.exit("Baseline HTTPS request failed")
    start = last_success = time.monotonic()
    failures = 0
    longest_gap = 0.0
    command = ["docker", "compose", "-p", project, "-f", "compose.private-origin.yaml",
               "up", "-d", "--force-recreate", "--wait", "proxy"]
    if target:
        command = ["docker", "compose", "-p", project, "-f", "compose.private-origin.yaml",
                   "kill", "-s", "SIGUSR1", "proxy"]
    confirmed = None
    successes = 0
    with subprocess.Popen(command) as process:
        try:
            while time.monotonic() - start < 45:
                finished = process.poll() is not None
                try:
                    ok, marker = probe()
                except ssl.SSLCertVerificationError:
                    raise
                except (OSError, http.client.HTTPException):
                    ok = False
                if ok:
                    now = time.monotonic()
                    longest_gap = max(longest_gap, now - last_success)
                    last_success = now
                    successes += 1
                    if finished and marker == target:
                        if confirmed is None:
                            confirmed = now
                        if now - start >= 5:
                            break
                else:
                    failures += 1
                if finished and process.returncode:
                    sys.exit("Compose recreation failed")
                time.sleep(0.05)
            else:
                sys.exit("Expected configuration was not confirmed within 45 seconds")
        finally:
            if process.poll() is None:
                process.kill()
        if process.returncode:
            sys.exit("Compose recreation failed")
    try:
        complete = response.read() == b"x" * (65536 - 1024) + b"done"
    except (OSError, http.client.HTTPException):
        complete = False
    print(json.dumps({"operation": "reload" if target else "recreate", "successful_probes": successes,
                      "stream_complete": complete, "failed_probes": failures,
                      "max_success_gap_ms": round(longest_gap * 1000, 1),
                      "confirmed_after_ms": round((confirmed - start) * 1000, 1)}))
    if not complete:
        sys.exit("In-flight response was interrupted")
