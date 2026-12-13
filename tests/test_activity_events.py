"""Real local SQLite regression tests; no user data or external services."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from uuid import uuid4

from pluto.activity_events import ActivityEvent, ActivityJournal, JournalFull


def event(sequence=1, state="running", activity_id=None, observed_ms=1000):
    return ActivityEvent(uuid4().hex, activity_id or uuid4().hex, "daemon",
                         sequence, observed_ms, state)


class ActivityJournalTests(unittest.TestCase):
    def test_validation(self):
        original = event()
        for fields in ({"event_id": "bad"}, {"activity_id": None},
                       {"source": "external"}, {"state": "invented"},
                       {"sequence": True}, {"observed_ms": -1}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                replace(original, **fields)

    def test_persistence_replay_dedup_and_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = ActivityJournal(tmp)
            first = event()
            cursor = journal.append(first)
            self.assertEqual(journal.append(first), cursor)
            with self.assertRaises(ValueError):
                journal.append(replace(first, state="failed"))
            with self.assertRaises(ValueError):
                journal.append(replace(first, event_id=uuid4().hex))
            second = event(2, "completed", first.activity_id, 2000)
            next_cursor = journal.append(second)
            self.assertGreater(next_cursor, cursor)
            reopened = ActivityJournal(tmp)
            self.assertEqual(reopened.replay(after=cursor)[0]["state"], "completed")
            self.assertEqual(len(reopened.replay(limit=1)), 1)
            self.assertEqual(reopened.replay(after=next_cursor), [])
            self.assertIn("received_ms", reopened.replay()[0])

    def test_projection_out_of_order_and_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = ActivityJournal(tmp)
            latest = event(2, "waiting", observed_ms=2000)
            journal.append(latest)
            journal.append(event(1, "running", latest.activity_id))
            self.assertEqual(journal.snapshot(now_ms=2100)[0]["state"], "waiting")
            self.assertFalse(journal.snapshot(now_ms=2100)[0]["stale"])
            self.assertTrue(journal.snapshot(now_ms=10000)[0]["stale"])
            self.assertTrue(journal.snapshot(now_ms=1500)[0]["stale"])
            self.assertEqual(journal.snapshot()[0]["sequence"], 2)

    def test_concurrent_retry_and_capacity(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = ActivityJournal(tmp, capacity=1)
            first = event()
            with ThreadPoolExecutor(max_workers=4) as pool:
                cursors = list(pool.map(journal.append, [first] * 8))
            self.assertEqual(len(set(cursors)), 1)
            with self.assertRaises(JournalFull):
                journal.append(event())
            self.assertEqual(len(journal.replay()), 1)

    def test_bad_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                ActivityJournal(tmp, capacity=0)
            journal = ActivityJournal(tmp)
            with self.assertRaises(TypeError):
                journal.append({})
            for args in ({"after": -1}, {"limit": 0}):
                with self.assertRaises(ValueError):
                    journal.replay(**args)
            for args in ({"now_ms": 0}, {"stale_after_ms": 0}):
                with self.assertRaises(ValueError):
                    journal.snapshot(**args)
