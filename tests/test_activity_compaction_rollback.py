"""Compaction must roll back history and retirement markers together."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from uuid import uuid4

from pluto.activity_events import ActivityEvent, ActivityJournal, ReplayGap


class CompactionRollbackTests(unittest.TestCase):
    def test_failed_delete_rolls_back_retirement_and_floor(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = ActivityJournal(tmp)
            activity = uuid4().hex
            first = ActivityEvent(uuid4().hex, activity, "daemon", 2, 1000, "running")
            latest = ActivityEvent(uuid4().hex, activity, "daemon", 3, 2000, "completed")
            journal.append(first)
            high = journal.append(latest)
            with closing(sqlite3.connect(journal.path)) as db, db:
                db.execute("""CREATE TRIGGER reject_delete BEFORE DELETE ON events
                    BEGIN SELECT RAISE(ABORT, 'synthetic rollback'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                journal.compact(high)
            self.assertEqual(len(journal.replay()), 2)
            late = ActivityEvent(uuid4().hex, activity, "daemon", 1, 900, "queued")
            cursor = journal.append(late)
            with closing(sqlite3.connect(journal.path)) as db, db:
                db.execute("DROP TRIGGER reject_delete")
            self.assertEqual(journal.compact(cursor), 2)
            with self.assertRaises(ReplayGap):
                journal.replay(after=0)
            self.assertEqual(journal.checkpoint()["activities"][0]["state"], "completed")
            self.assertEqual(journal.replay(after=cursor), [])
