"""SQLite database: sensor readings and interactions (plan section 9.3).

WAL mode is on so the dashboard can read while the app writes.
"""

from __future__ import annotations

import datetime as dt
import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sensor_readings (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      TEXT NOT NULL,
    temp    REAL,
    hum     REAL,
    light   INTEGER
);

CREATE TABLE IF NOT EXISTS interactions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT NOT NULL,
    source      TEXT,
    heard       TEXT,
    command     TEXT,
    confidence  REAL,
    answer      TEXT,
    rule        TEXT,
    face        TEXT,
    response_ms REAL,
    error       TEXT
);

CREATE INDEX IF NOT EXISTS idx_readings_ts ON sensor_readings(ts);
CREATE INDEX IF NOT EXISTS idx_interactions_ts ON interactions(ts);
"""

INTERACTION_FIELDS = ("source", "heard", "command", "confidence", "answer",
                      "rule", "face", "response_ms", "error")


def now_iso() -> str:
    return dt.datetime.now().isoformat(timespec="milliseconds")


class Database:
    def __init__(self, path: str | Path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def close(self):
        with self._lock:
            self._conn.close()

    # ----- writes -----

    def insert_reading(self, temp, hum, light, ts: str | None = None) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO sensor_readings (ts, temp, hum, light) VALUES (?, ?, ?, ?)",
                (ts or now_iso(), temp, hum, light),
            )
            self._conn.commit()

    def insert_interaction(self, ts: str | None = None, **fields) -> int:
        unknown = set(fields) - set(INTERACTION_FIELDS)
        if unknown:
            raise ValueError(f"unknown interaction fields: {sorted(unknown)}")
        cols = ["ts", *INTERACTION_FIELDS]
        vals = [ts or now_iso(), *(fields.get(f) for f in INTERACTION_FIELDS)]
        with self._lock:
            cur = self._conn.execute(
                f"INSERT INTO interactions ({', '.join(cols)}) "
                f"VALUES ({', '.join('?' * len(cols))})",
                vals,
            )
            self._conn.commit()
            return cur.lastrowid

    # ----- reads -----

    def recent_interactions(self, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM interactions ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def recent_readings(self, limit: int = 60) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM sensor_readings ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]
