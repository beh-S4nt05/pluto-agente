"""Retention preserves current observations and exposes missing history."""
import tempfile
import unittest
from uuid import uuid4

from pluto.activity_events import ActivityEvent, ActivityJournal, JournalFull, ReplayGap


def event(activity, sequence, state="running"):
    return ActivityEvent(uuid4().hex, activity, "daemon", sequence, 1000, state)


class CompactionTests(unittest.TestCase):
    def test_reopen_checkpoint_and_replay_gap(self):
        with tempfile.TemporaryDirectory() as tmp:
            j = ActivityJournal(tmp, capacity=3)
            activity = uuid4().hex
            first, latest = event(activity, 1), event(activity, 3, "completed")
            c1 = j.append(first)
            c2 = j.append(latest)
            late = event(activity, 2)
            c3 = j.append(late)
            with self.assertRaises(JournalFull):
                j.append(event(uuid4().hex, 1))
            self.assertEqual(j.compact(c3), 2)
            j = ActivityJournal(tmp, capacity=3)
            self.assertEqual(j.append(latest), c2)
            for cursor in (0, c1, c2):
                with self.assertRaises(ReplayGap):
                    j.replay(after=cursor)
            for retired in (first, late, event(activity, 2)):
                with self.assertRaises(ReplayGap):
                    j.append(retired)
            checkpoint = j.checkpoint(now_ms=1200)
            self.assertEqual(checkpoint["cursor"], c3)
            self.assertEqual(checkpoint["activities"][0]["state"], "completed")
            self.assertEqual(j.replay(after=c3), [])
            c4 = j.append(event(uuid4().hex, 1))
            self.assertGreater(c4, c3)
            self.assertEqual(j.replay(after=c3)[0]["cursor"], c4)

    def test_bounded_compaction_preserves_all_latest_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            j = ActivityJournal(tmp)
            a, b = uuid4().hex, uuid4().hex
            c1 = j.append(event(a, 1))
            c2 = j.append(event(b, 1))
            c3 = j.append(event(a, 2))
            self.assertEqual(j.compact(0), 0)
            self.assertEqual(j.compact(c1), 1)
            self.assertEqual(j.compact(c3), 0)
            self.assertEqual({r["cursor"] for r in j.snapshot()}, {c2, c3})
            self.assertEqual(len(j.replay(after=c1)), 2)
            for bad in (-1, True, c3 + 1):
                with self.assertRaises(ValueError):
                    j.compact(bad)
