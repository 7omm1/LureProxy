from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "events"))
from collect import record_alert


class CollectionAlertsTest(unittest.TestCase):
    def test_warning_cooldown_and_recovery_persist_per_site(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "events.sqlite"

            def observe(site, now, issues):
                with closing(sqlite3.connect(path)) as database, database:
                    return record_alert(database, site, now, issues, cooldown=60)

            self.assertIsNone(observe("local", 100, []))
            self.assertEqual(observe("local", 101, ["origin_stopped"]), {
                "type": "collection_alert", "site": "local", "observed_at": 101,
                "state": "warning", "issues": ["origin_stopped"],
            })
            self.assertIsNone(observe("local", 160, ["collection_failed"]))
            self.assertEqual(observe("other", 160, ["proxy_stopped"])["state"], "warning")
            self.assertEqual(observe("local", 161, ["collection_failed"])["state"], "warning")
            self.assertEqual(observe("local", 162, [])["state"], "recovered")
            self.assertIsNone(observe("local", 163, []))
            self.assertIsNone(observe("local", 164, ["origin_stopped"]))
            self.assertIsNone(observe("local", 165, []))
            self.assertEqual(observe("local", 221, ["origin_stopped"])["state"], "warning")
