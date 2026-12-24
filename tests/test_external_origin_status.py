from contextlib import closing, redirect_stderr
from io import StringIO
from pathlib import Path
import json
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "events"))
from collect import record_status


class ExternalOriginStatusTest(unittest.TestCase):
    def test_external_origin_states_and_inspection_failures(self):
        counts = {key: 0 for key in ("imported", "duplicate", "ignored", "invalid")}
        cases = (
            ("true\n", 1, None),
            ("false\n", 0, "origin_stopped"),
            ("unexpected\n", None, "service_state_unavailable"),
            (subprocess.CalledProcessError(1, "docker"), None, "service_state_unavailable"),
            (subprocess.TimeoutExpired("docker", 5), None, "service_state_unavailable"),
        )
        for result, expected_state, issue in cases:
            with self.subTest(result=result), closing(sqlite3.connect(":memory:")) as database:
                proxy = subprocess.CompletedProcess([], 0, stdout="proxy\n")
                origin = result if isinstance(result, Exception) else subprocess.CompletedProcess([], 0, stdout=result)
                stderr = StringIO()
                with patch("collect.subprocess.run", side_effect=[proxy, origin]) as run, redirect_stderr(stderr):
                    record_status(database, "local", ["docker", "compose"], None, counts,
                                  alert_cooldown=1, origin_container="app")
                self.assertEqual(database.execute(
                    "SELECT proxy_running, origin_running FROM collection_status"
                ).fetchone(), (1, expected_state))
                self.assertEqual(run.call_args_list[1].args[0][-2:], ["--", "app"])
                alerts = [json.loads(line) for line in stderr.getvalue().splitlines() if line.startswith("{")]
                self.assertEqual(alerts[0]["issues"] if alerts else None, [issue] if issue else None)


if __name__ == "__main__":
    unittest.main()
