from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


BACKUP = Path(__file__).resolve().parents[1] / "events/backup.py"


class EventBackupTest(unittest.TestCase):
    def test_backup_restores_committed_wal_data_and_preserves_existing_files(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            source, saved, restored = (root / name for name in ("live.sqlite", "saved.sqlite", "restored.sqlite"))
            with closing(sqlite3.connect(source)) as live:
                live.executescript("""
                    PRAGMA journal_mode=WAL;
                    PRAGMA wal_autocheckpoint=0;
                    CREATE TABLE access_events (event_key TEXT PRIMARY KEY);
                    CREATE TABLE collection_checkpoints (site TEXT, latest TEXT);
                    CREATE TABLE collection_status (site TEXT, collection_ok INTEGER);
                    INSERT INTO access_events VALUES ('committed-event');
                    INSERT INTO collection_checkpoints VALUES ('local', '2026-12-13T00:00:00Z');
                    INSERT INTO collection_status VALUES ('local', 1);
                """)
                live.execute("INSERT INTO access_events VALUES ('pending-event')")
                self.assertGreater((root / "live.sqlite-wal").stat().st_size, 0)
                self.copy_database(source, saved, check=True)
                live.commit()

            self.copy_database(saved, restored, check=True)
            self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
            self.assertFalse((root / "saved.sqlite-wal").exists())
            with closing(sqlite3.connect(restored)) as db:
                self.assertEqual(db.execute("SELECT * FROM access_events").fetchall(), [("committed-event",)])
                self.assertEqual(db.execute("SELECT * FROM collection_checkpoints").fetchall(),
                                 [("local", "2026-12-13T00:00:00Z")])
                self.assertEqual(db.execute("SELECT * FROM collection_status").fetchall(), [("local", 1)])

            original_bytes = saved.read_bytes()
            conflict = self.copy_database(source, saved)
            self.assertNotEqual(conflict.returncode, 0)
            self.assertIn("destination already exists", conflict.stderr)
            self.assertEqual(saved.read_bytes(), original_bytes)

    def test_invalid_source_leaves_no_destination_or_temporary_file(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            source = root / "unrelated.sqlite"
            with closing(sqlite3.connect(source)) as db:
                db.execute("CREATE TABLE unrelated (id INTEGER)")
            missing = root / "missing.sqlite"
            self.assertNotEqual(self.copy_database(source, missing).returncode, 0)
            self.assertNotEqual(self.copy_database(missing, root / "backup.sqlite").returncode, 0)
            self.assertEqual(list(root.iterdir()), [source])

    @staticmethod
    def copy_database(source, destination, check=False):
        return subprocess.run([sys.executable, str(BACKUP), str(source), str(destination)],
                              text=True, capture_output=True, check=check)
