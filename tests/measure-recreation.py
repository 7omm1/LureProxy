"""Measure fresh HTTPS connections during one disposable pilot replacement."""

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
context = ssl.create_default_context(cafile=sys.argv[2])


def connect(timeout):
    return http.client.HTTPSConnection("localhost", port, context=context, timeout=timeout)


def probe():
    with closing(connect(0.5)) as client:
        client.request("GET", "/")
        response = client.getresponse()
        return response.status == 200 and response.read() == b"LureProxy example origin\n"


with closing(connect(10)) as stream:
    stream.request("GET", "/stream")
    response = stream.getresponse()
    if response.status != 200 or response.read(1024) != b"x" * 1024:
        sys.exit("Expected the start of the test stream")
    if not probe():
        sys.exit("Baseline HTTPS request failed")
    start = last_success = time.monotonic()
    failures = 0
    longest_gap = 0.0
    command = ["docker", "compose", "-p", project, "-f", "compose.private-origin.yaml",
               "up", "-d", "--force-recreate", "--wait", "proxy"]
    with subprocess.Popen(command) as process:
        try:
            while time.monotonic() - start < 45:
                finished = process.poll() is not None
                try:
                    ok = probe()
                except ssl.SSLCertVerificationError:
                    raise
                except (OSError, http.client.HTTPException):
                    ok = False
                if ok:
                    now = time.monotonic()
                    longest_gap = max(longest_gap, now - last_success)
                    last_success = now
                    if finished:
                        break
                else:
                    failures += 1
                if finished and process.returncode:
                    sys.exit("Compose recreation failed")
                time.sleep(0.05)
            else:
                sys.exit("Proxy did not recover within 45 seconds")
        finally:
            if process.poll() is None:
                process.kill()
        if process.returncode:
            sys.exit("Compose recreation failed")
    try:
        complete = response.read() == b"x" * (65536 - 1024) + b"done"
    except (OSError, http.client.HTTPException):
        complete = False
    print(json.dumps({"stream_complete": complete, "failed_probes": failures,
                      "max_success_gap_ms": round(longest_gap * 1000, 1),
                      "recovered_after_ms": round((last_success - start) * 1000, 1)}))
    if not complete:
        sys.exit("In-flight response was interrupted")
