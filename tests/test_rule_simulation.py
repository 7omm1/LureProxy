import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]


class RuleSimulationTest(unittest.TestCase):
    def test_counts_overlaps_exclusions_and_prior_successes_for_one_site(self):
        records = [
            ("local", "/review", "192.0.2.1", 200),
            ("local", "/review", "192.0.2.1", 403),
            ("local", "/review", "192.0.2.2", 200),
            ("local", "/review", "2001:db8::1", 302),
            ("local", "/elsewhere", "192.0.2.1", 200),
            ("other", "/review", "192.0.2.1", 200),
        ]
        rule = {
            "id": "first", "path": "/review", "ip": "192.0.2.1",
            "except_ips": [], "expires_at": int(time.time()) + 3600,
        }
        proposal = {
            "base_version": 0, "author": "integration-test", "reason": "synthetic accesses",
            "rules": [
                rule,
                {**rule, "id": "overlap"},
                {**rule, "id": "excluded", "except_ips": ["192.0.2.0/24"]},
                {**rule, "id": "ipv6", "ip": "2001:0db8:0:0:0:0:0:1"},
            ],
        }
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "events # test.sqlite"
            for site in ("local", "other"):
                lines = []
                for label, route, address, status in records:
                    if label == site:
                        event = json.dumps({
                            "logger": "http.log.access.proxy", "path": route,
                            "client_ip": address, "status": status, "method": "GET",
                        })
                        lines.append(f"2026-12-13T12:00:00Z {event}\n")
                subprocess.run([
                    sys.executable, str(ROOT / "events/import_logs.py"),
                    "--database", str(path), "--site", site,
                ], input="".join(lines), text=True, capture_output=True, check=True)

            command = [
                sys.executable, str(ROOT / "proxy/simulate.py"),
                "--database", str(path), "--site", "local",
            ]
            original = path.read_bytes()
            result = subprocess.run(command, input=json.dumps(proposal), text=True,
                                    capture_output=True, check=True)
            self.assertEqual(json.loads(result.stdout), {
                "site": "local",
                "totals": {"events": 5, "matched": 3, "previously_successful": 2},
                "rules": {
                    "first": {"matched": 2, "previously_successful": 1},
                    "overlap": {"matched": 2, "previously_successful": 1},
                    "excluded": {"matched": 0, "previously_successful": 0},
                    "ipv6": {"matched": 1, "previously_successful": 1},
                },
            })
            self.assertEqual(path.read_bytes(), original)
            rule["expires_at"] = 1
            invalid = subprocess.run(command, input=json.dumps(proposal), text=True,
                                     capture_output=True, check=False)
            self.assertEqual(invalid.returncode, 1)
            self.assertIn("expires_at must be a future Unix timestamp", invalid.stderr)
