"""Versioned, metadata-only local activity journal (PL-03/04, shadow mode)."""
from __future__ import annotations

import re
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

_ID = re.compile(r"[a-f0-9]{32}")
SOURCES = frozenset({"daemon", "scheduler", "orchestrator", "process", "supervisor"})
STATES = frozenset({"queued", "running", "waiting", "verifying", "completed", "failed", "cancelled", "unknown"})
MAX_INT = 2**63 - 1


@dataclass(frozen=True)
class ActivityEvent:
    event_id: str
    activity_id: str
    source: str
    sequence: int
    observed_ms: int
    state: str

    def __post_init__(self):
        for value in (self.event_id, self.activity_id):
            if not isinstance(value, str) or not _ID.fullmatch(value):
                raise ValueError("IDs must be opaque lowercase hex")
        if (type(self.source) is not str or self.source not in SOURCES
                or type(self.state) is not str or self.state not in STATES):
            raise ValueError("unsupported source or state")
        for value in (self.sequence, self.observed_ms):
            if type(value) is not int or not 1 <= value <= MAX_INT:
                raise ValueError("sequence and observed_ms must be positive int64")

    def values(self):
        return (self.event_id, self.activity_id, self.source,
                self.sequence, self.observed_ms, self.state)


class JournalFull(RuntimeError):
    """Capacity reached; do not silently discard observations."""


class ReplayGap(RuntimeError):
    """The requested cursor predates compacted history."""


class ActivityJournal:
    def __init__(self, data_dir, capacity=10000):
        if type(capacity) is not int or not 1 <= capacity <= 1000000:
            raise ValueError("invalid journal capacity")
        self.path = Path(data_dir) / "activity-events-v1.sqlite3"
        self.capacity = capacity
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS events (
                cursor INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL UNIQUE,
                activity_id TEXT NOT NULL,
                source TEXT NOT NULL,
                sequence INTEGER NOT NULL,
                observed_ms INTEGER NOT NULL,
                state TEXT NOT NULL,
                received_ms INTEGER NOT NULL,
                UNIQUE(source, activity_id, sequence)
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS compaction (
                id INTEGER PRIMARY KEY CHECK(id=1), floor INTEGER NOT NULL
            )""")
            db.execute("INSERT OR IGNORE INTO compaction VALUES (1, 0)")
            db.execute("""CREATE TABLE IF NOT EXISTS retired_sequences (
                source TEXT NOT NULL, activity_id TEXT NOT NULL,
                sequence INTEGER NOT NULL, PRIMARY KEY(source, activity_id)
            )""")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=2)
        db.row_factory = sqlite3.Row
        return db

    def append(self, event: ActivityEvent) -> int:
        """Return the durable cursor; exact retry is idempotent."""
        if not isinstance(event, ActivityEvent):
            raise TypeError("expected ActivityEvent")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT * FROM events WHERE event_id=?",
                               (event.event_id,)).fetchone()
            if prior is not None:
                if tuple(prior[k] for k in ("event_id", "activity_id", "source", "sequence",
                                             "observed_ms", "state")) != event.values():
                    raise ValueError("event_id collision")
                return prior["cursor"]
            retired = db.execute("SELECT sequence FROM retired_sequences WHERE source=? AND activity_id=?",
                                 (event.source, event.activity_id)).fetchone()
            if retired is not None and event.sequence <= retired["sequence"]:
                raise ReplayGap("event sequence was retired")
            if db.execute("SELECT 1 FROM events WHERE source=? AND activity_id=? AND sequence=?",
                          (event.source, event.activity_id, event.sequence)).fetchone():
                raise ValueError("sequence collision")
            if db.execute("SELECT COUNT(*) FROM events").fetchone()[0] >= self.capacity:
                raise JournalFull("activity journal capacity reached")
            row = db.execute("""INSERT INTO events
                (event_id, activity_id, source, sequence, observed_ms, state, received_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                             (*event.values(), time.time_ns() // 1_000_000))
            return row.lastrowid

    def replay(self, after=0, limit=100):
        if type(after) is not int or not 0 <= after <= MAX_INT:
            raise ValueError("invalid cursor")
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("invalid limit")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN")
            floor = db.execute("SELECT floor FROM compaction WHERE id=1").fetchone()[0]
            if after < floor:
                raise ReplayGap("cursor predates retained history; request checkpoint")
            high = db.execute("SELECT COALESCE(MAX(cursor), 0) FROM events").fetchone()[0]
            if after > max(high, floor):
                raise ValueError("cursor exceeds journal")
            rows = db.execute("SELECT * FROM events WHERE cursor>? ORDER BY cursor LIMIT ?",
                              (after, limit))
            return [dict(row) for row in rows]

    def snapshot(self, now_ms=None, stale_after_ms=5000):
        """Highest source sequence wins; stale is not a terminal state."""
        return self.checkpoint(now_ms, stale_after_ms)["activities"]

    def checkpoint(self, now_ms=None, stale_after_ms=5000):
        """Read projection and replay cursor from one consistent transaction."""
        if now_ms is None:
            now_ms = time.time_ns() // 1_000_000
        if type(now_ms) is not int or not 1 <= now_ms <= MAX_INT:
            raise ValueError("invalid current time")
        if type(stale_after_ms) is not int or stale_after_ms <= 0:
            raise ValueError("invalid staleness threshold")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN")
            cursor = db.execute("SELECT COALESCE(MAX(cursor), 0) FROM events").fetchone()[0]
            floor = db.execute("SELECT floor FROM compaction WHERE id=1").fetchone()[0]
            rows = db.execute("""SELECT e.* FROM events e
                JOIN (SELECT source, activity_id, MAX(sequence) AS seq FROM events
                      GROUP BY source, activity_id) latest
                ON e.source=latest.source AND e.activity_id=latest.activity_id
                   AND e.sequence=latest.seq ORDER BY e.source, e.activity_id""")
            return {"cursor": max(cursor, floor), "activities": [
                dict(row, stale=(row["observed_ms"] > now_ms or
                                 now_ms - row["observed_ms"] > stale_after_ms))
                for row in rows]}

    def compact(self, through_cursor):
        """Explicitly compact acknowledged history, retaining each latest state."""
        if type(through_cursor) is not int or not 0 <= through_cursor <= MAX_INT:
            raise ValueError("invalid compaction cursor")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            high = db.execute("SELECT COALESCE(MAX(cursor), 0) FROM events").fetchone()[0]
            floor = db.execute("SELECT floor FROM compaction WHERE id=1").fetchone()[0]
            if through_cursor > max(high, floor):
                raise ValueError("cursor exceeds journal")
            db.execute("""CREATE TEMP TABLE removed AS SELECT e.* FROM events e
                WHERE e.cursor <= ? AND EXISTS (SELECT 1 FROM events newer
                WHERE newer.source=e.source AND newer.activity_id=e.activity_id
                  AND newer.sequence>e.sequence)""", (through_cursor,))
            count, last = db.execute("SELECT COUNT(*), MAX(cursor) FROM removed").fetchone()
            if not count:
                return 0
            db.execute("""INSERT INTO retired_sequences(source, activity_id, sequence)
                SELECT source, activity_id, MAX(sequence) FROM removed GROUP BY source, activity_id
                ON CONFLICT(source, activity_id) DO UPDATE SET sequence=MAX(sequence, excluded.sequence)""")
            db.execute("DELETE FROM events WHERE cursor IN (SELECT cursor FROM removed)")
            db.execute("UPDATE compaction SET floor=MAX(floor, ?) WHERE id=1", (last,))
            return count
