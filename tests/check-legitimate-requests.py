"""Check the versioned legitimate traffic corpus from inside the test proxy."""

import json
from pathlib import Path
import subprocess
import sys


def main():
    corpus = json.loads(Path(__file__).with_name("legitimate-requests.json").read_text(encoding="utf-8"))
    control = {"method": "GET", "path": "/reload-check", "status": 403}
    for case in [control, *corpus, control]:
        command = [
            *sys.argv[1:], "exec", "-T", "proxy", "curl",
            "--disable", "--silent", "--show-error", "--insecure", "--noproxy", "*",
            "--ipv4", "--max-time", "5", "--write-out", "\n%{http_code}",
            "--request", case["method"], f"https://localhost{case['path']}",
        ]
        if "body" in case:
            command.extend(["--header", "Content-Type: application/json", "--data-binary", json.dumps(case["body"])])
        response = subprocess.check_output(command, text=True, timeout=10)
        body, _, code = response.rpartition("\n")
        expected = case["status"]
        if code != str(expected) or case.get("body_contains", "") not in body:
            sys.exit(f"{case['method']} {case['path']}: expected HTTP {expected} and matching content, got HTTP {code}")
    print(f"Legitimate traffic: {len(corpus)} requests passed with the rule active.")


if __name__ == "__main__":
    main()
