import sqlite3
import unittest

from common import DatabaseCase
from quality_hub.db import connection
from quality_hub.recovery import create_snapshot, rehearse, verify_snapshot
from quality_hub.service import assign, incident


class SnapshotTests(DatabaseCase):
    def test_snapshot_preserves_data_and_never_overwrites(self):
        target = self.path.with_name("snapshot.sqlite3")
        original = incident(self.conn, 10)
        result = create_snapshot(self.path, target)
        self.assertEqual(result["incidents"], 10)
        assign(self.conn, 2, 10, 1, "quality", "Post-snapshot change")
        with connection(target) as copy:
            self.assertEqual(incident(copy, 10), original)
        previous = target.read_bytes()
        with self.assertRaises(FileExistsError):
            create_snapshot(self.path, target)
        self.assertEqual(target.read_bytes(), previous)
        self.assertEqual(verify_snapshot(target), result)

    def test_invalid_source_does_not_create_snapshot(self):
        target = self.path.with_name("snapshot.sqlite3")
        with self.assertRaises(sqlite3.Error):
            create_snapshot(self.path.with_name("absent.sqlite3"), target)
        self.assertFalse(target.exists())

    def test_invalid_schema_or_event_projection_is_detected(self):
        invalid = self.path.with_name("invalid.sqlite3")
        with sqlite3.connect(invalid) as conn:
            conn.execute("CREATE TABLE unrelated (id INTEGER)")
        target = self.path.with_name("snapshot.sqlite3")
        with self.assertRaisesRegex(ValueError, "schema"):
            create_snapshot(invalid, target)
        self.assertFalse(target.exists())
        self.conn.execute("UPDATE incidents SET version=99 WHERE id=10")
        with self.assertRaisesRegex(ValueError, "event sequence"):
            create_snapshot(self.path, target)
        self.assertFalse(target.exists())

    def test_projection_mismatch_detected(self):
        self.conn.execute("UPDATE incidents SET team='quality' WHERE id=10")
        with self.assertRaisesRegex(ValueError, "projection"):
            verify_snapshot(self.path)


class RecoveryRehearsalTests(unittest.TestCase):
    def test_rehearsal_recovers_and_continues_authorized_work(self):
        result = rehearse()
        self.assertEqual(result["restored_version"], 2)
        self.assertEqual(result["source_version_after_snapshot"], 3)
        self.assertTrue(result["post_snapshot_event_not_in_backup"])
        self.assertTrue(result["source_payload_preserved"])
        self.assertTrue(result["source_unchanged_by_recovery"])
        self.assertEqual(result["authenticated_read_http_status"], 200)
        self.assertEqual(result["authorized_update_http_status"], 303)
        self.assertEqual(result["recovered_database_after_update"]["events"],
                         result["snapshot"]["events"] + 1)
