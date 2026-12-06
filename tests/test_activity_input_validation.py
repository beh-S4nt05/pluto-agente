"""Reject malformed event data and impossible replay cursors explicitly."""
import tempfile
import unittest
from dataclasses import replace
from uuid import uuid4

from pluto.activity_events import ActivityEvent, ActivityJournal


class ActivityInputValidationTests(unittest.TestCase):
    def test_non_string_source_and_state(self):
        event = ActivityEvent(uuid4().hex, uuid4().hex, "daemon", 1, 1000, "running")
        for fields in ({"source": []}, {"state": {}}, {"source": None}, {"state": 1}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                replace(event, **fields)

    def test_future_cursor_is_not_an_empty_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = ActivityJournal(tmp)
            with self.assertRaises(ValueError):
                journal.replay(after=1)
            event = ActivityEvent(uuid4().hex, uuid4().hex, "daemon", 1, 1000, "running")
            cursor = journal.append(event)
            self.assertEqual(journal.replay(after=cursor), [])
            with self.assertRaises(ValueError):
                journal.replay(after=cursor + 1)
