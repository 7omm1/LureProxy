from contextlib import closing
import io
import json
from pathlib import Path
import sqlite3
import sys
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "events"))
from import_logs import import_snapshot


class EventRetentionTest(unittest.TestCase):
    def test_prunes_only_expired_events_for_selected_site_and_skips_replays(self):
        payload = json.dumps({
            "logger": "http.log.access.proxy",
            "client_ip": "127.0.0.1",
            "method": "GET",
            "path": "/",
            "status": 200,
        })
        expired = f"2026-12-12T11:59:59.999999999Z {payload}\n".encode()
        boundary = f"2026-12-12T12:00:00Z {payload}\n".encode()

        with closing(sqlite3.connect(":memory:")) as database:
            for site in ("local", "other"):
                import_snapshot(database, io.BytesIO(expired), site)

            with patch("import_logs.datetime", wraps=datetime) as clock:
                clock.now.return_value = datetime(2026, 12, 13, 12, tzinfo=timezone.utc)
                counts, latest = import_snapshot(
                    database, io.BytesIO(expired + boundary), "local", days=1,
                )
                self.assertEqual(counts, {
                    "imported": 1, "duplicate": 0, "ignored": 0, "invalid": 0,
                    "pruned": 1, "expired": 1,
                })
                replay, _ = import_snapshot(
                    database, io.BytesIO(expired + boundary), "local", days=1,
                )
                self.assertEqual((replay["pruned"], replay["expired"], replay["duplicate"]), (0, 1, 1))

            self.assertEqual(latest, "2026-12-12T12:00:00.000000000Z")
            self.assertEqual(database.execute(
                "SELECT site, occurred_at FROM access_events ORDER BY site"
            ).fetchall(), [
                ("local", latest),
                ("other", "2026-12-12T11:59:59.999999999Z"),
            ])
