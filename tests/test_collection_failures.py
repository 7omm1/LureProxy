from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "events"))
from collect import collect


class CollectionFailuresTest(unittest.TestCase):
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
                    with self.subTest(mode=mode), patch("collect.LOGS_TIMEOUT", 0.2), patch("collect.MAX_SNAPSHOT_BYTES", 1024):
                        with self.assertRaisesRegex(RuntimeError, "status 1|timed out|exceeded"):
                            collect(database, "local", [sys.executable, str(script), mode])
                        self.assertIsNone(database.execute(
                            "SELECT 1 FROM sqlite_schema WHERE name = 'access_events'"
                        ).fetchone())
                        self.assertEqual(database.execute(
                            "SELECT COUNT(*) FROM collection_checkpoints"
                        ).fetchone()[0], 0)
                counts = collect(database, "local", [sys.executable, str(script), "ok"])
                self.assertEqual(counts["imported"], 1)
                self.assertEqual(database.execute(
                    "SELECT COUNT(*) FROM collection_checkpoints"
                ).fetchone()[0], 1)
