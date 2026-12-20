from contextlib import closing
from pathlib import Path
import os
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "events"))
from collect import capture_logs, collect


class CollectionFailuresTest(unittest.TestCase):
    def test_capture_accepts_exact_limit_and_rejects_one_extra_byte(self):
        for size in (65536, 65537):
            with self.subTest(size=size), TemporaryFile() as snapshot:
                command = [sys.executable, "-c", f"import sys; sys.stdout.buffer.write(b'x' * {size})"]
                if size == 65536:
                    capture_logs(command, snapshot, max_bytes=65536)
                    snapshot.seek(0)
                    self.assertEqual(snapshot.read(), b"x" * size)
                else:
                    with self.assertRaisesRegex(RuntimeError, "exceeded"):
                        capture_logs(command, snapshot, max_bytes=65536)
                    self.assertLessEqual(snapshot.tell(), 65536)

    def test_capture_times_out_when_process_closes_stdout_but_keeps_running(self):
        command = [sys.executable, "-c", "import os, time; os.close(1); time.sleep(10)"]
        with TemporaryFile() as snapshot, patch("collect.LOGS_TIMEOUT", 0.2):
            with self.assertRaisesRegex(RuntimeError, "timed out"):
                capture_logs(command, snapshot, max_bytes=1024)

    def test_configured_snapshot_limit_allows_retry(self):
        collector = Path(__file__).resolve().parents[1] / "events" / "collect.py"
        with TemporaryDirectory() as scratch:
            docker = Path(scratch) / "docker"
            docker.write_text(
                f"#!{sys.executable}\n"
                "import sys\n"
                "if 'logs' in sys.argv:\n"
                " print('2026-01-01T00:00:00Z '"
                "'{\"logger\":\"http.log.access.local\",\"client_ip\":\"127.0.0.1\",'"
                "'\"method\":\"GET\",\"path\":\"/\",\"status\":200}')\n"
                " print('x' * (1024 * 1024))\n"
                "else:\n print('proxy\\norigin')\n"
            )
            docker.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = scratch + os.pathsep + env.get("PATH", "")
            command = [sys.executable, str(collector), "--database", str(Path(scratch) / "events.sqlite"),
                       "--site", "local", "--max-snapshot-mib"]
            rejected = subprocess.run([*command, "1"], env=env, capture_output=True, text=True)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("exceeded", rejected.stderr)
            accepted = subprocess.run([*command, "2"], env=env, capture_output=True, text=True)
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            self.assertIn('"imported": 1', accepted.stdout)

    def test_failed_or_timed_out_capture_does_not_import_partial_logs(self):
        with TemporaryDirectory() as scratch:
            script = Path(scratch) / "docker.py"
            script.write_text(
                "import sys, time\n"
                "print('2026-01-01T00:00:00Z '"
                "'{\"logger\":\"http.log.access.local\",\"client_ip\":\"127.0.0.1\",'"
                "'\"method\":\"GET\",\"path\":\"/\",\"status\":200}', flush=True)\n"
                "if sys.argv[1] == 'large': print('x' * 2048, flush=True)\n"
                "if sys.argv[1] == 'hang': time.sleep(10)\n"
                "sys.exit(1 if sys.argv[1] == 'fail' else 0)\n"
            )
            with closing(sqlite3.connect(":memory:")) as database:
                for mode in ("fail", "hang", "large"):
                    with self.subTest(mode=mode), patch("collect.LOGS_TIMEOUT", 0.2):
                        with self.assertRaisesRegex(RuntimeError, "status 1|timed out|exceeded"):
                            collect(database, "local", [sys.executable, str(script), mode], max_snapshot_bytes=1024)
                        self.assertIsNone(database.execute(
                            "SELECT 1 FROM sqlite_schema WHERE name = 'access_events'"
                        ).fetchone())
                        self.assertEqual(database.execute(
                            "SELECT COUNT(*) FROM collection_checkpoints"
                        ).fetchone()[0], 0)
                counts = collect(database, "local", [sys.executable, str(script), "large"], max_snapshot_bytes=4096)
                self.assertEqual(counts["imported"], 1)
                self.assertEqual(database.execute(
                    "SELECT COUNT(*) FROM collection_checkpoints"
                ).fetchone()[0], 1)

    def test_snapshot_limit_must_be_within_supported_range(self):
        collector = Path(__file__).resolve().parents[1] / "events" / "collect.py"
        for value in ("0", "1025"):
            with self.subTest(value=value):
                result = subprocess.run(
                    [sys.executable, str(collector), "--database", ":memory:", "--site", "local",
                     "--max-snapshot-mib", value], capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 2)
                self.assertIn("--max-snapshot-mib must be between 1 and 1024", result.stderr)
