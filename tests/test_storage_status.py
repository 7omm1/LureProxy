from contextlib import closing, redirect_stderr
from io import StringIO
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "events"))
from collect import record_status, storage_free_bytes


class StorageStatusTest(unittest.TestCase):
    def test_real_filesystems_and_in_memory_database(self):
        with TemporaryDirectory() as scratch, closing(sqlite3.connect(str(Path(scratch) / "events.sqlite"))) as db:
            free = storage_free_bytes(db)
            self.assertTrue(all(value is not None and value >= 0 for value in free), free)
        with closing(sqlite3.connect(":memory:")) as db:
            self.assertIsNone(storage_free_bytes(db)[0])

    def test_warning_unknown_recovery_and_disabled_status(self):
        counts = {key: 0 for key in ("imported", "duplicate", "ignored", "invalid")}
        proxy = subprocess.CompletedProcess([], 0, stdout="proxy\norigin\n")
        with closing(sqlite3.connect(":memory:")) as db:
            def observe(free, now, enabled=True):
                output = StringIO()
                with patch("collect.subprocess.run", return_value=proxy), patch("collect.time.time", return_value=now), \
                     patch("collect.storage_free_bytes", return_value=free), redirect_stderr(output):
                    record_status(db, "local", ["docker", "compose"], 15, counts, alert_cooldown=1,
                                  min_free_mib=10 if enabled else None)
                return [json.loads(line) for line in output.getvalue().splitlines() if line.startswith("{")]

            self.assertEqual(observe((11 * 1048576, 12 * 1048576), 100), [])
            self.assertEqual(observe((9 * 1048576, None), 101)[0]["issues"],
                             ["storage_state_unavailable", "storage_low"])
            self.assertEqual(db.execute(
                "SELECT min_free_mib, database_free_bytes, temporary_free_bytes FROM collection_storage_status"
            ).fetchone(), (10, 9 * 1048576, None))
            self.assertEqual(observe((10 * 1048576, 10 * 1048576), 102)[0]["state"], "recovered")
            self.assertEqual(observe(None, 103, enabled=False), [])
            self.assertIsNone(db.execute("SELECT 1 FROM collection_storage_status").fetchone())


if __name__ == "__main__":
    unittest.main()
