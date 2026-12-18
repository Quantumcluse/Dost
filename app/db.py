"""SQLite database: sensor readings and interactions (plan section 9.3).

WAL mode is on so the dashboard can read while the app writes.
"""

from __future__ import annotations

import datetime as dt
import re
import sqlite3
import threading
import time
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

CREATE TABLE IF NOT EXISTS timers (
    id      INTEGER PRIMARY KEY CHECK (id = 1),   -- one at a time
    kind    TEXT NOT NULL,
    total_s INTEGER NOT NULL,
    ends_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS facts (           -- what you told Dost about you (app/memory.py)
    key     TEXT PRIMARY KEY,
    value   TEXT NOT NULL,
    ts      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dates (           -- days you count down to
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    label   TEXT NOT NULL,
    day     TEXT NOT NULL,                   -- YYYY-MM-DD
    yearly  INTEGER NOT NULL DEFAULT 0,
    ts      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS focus_sessions (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    started   TEXT NOT NULL,
    ended     TEXT NOT NULL,
    planned_s INTEGER NOT NULL,
    focused_s INTEGER NOT NULL,
    finished  INTEGER NOT NULL               -- 1: ran to the end, 0: stopped early
);

CREATE INDEX IF NOT EXISTS idx_readings_ts ON sensor_readings(ts);
CREATE INDEX IF NOT EXISTS idx_focus_started ON focus_sessions(started);
CREATE INDEX IF NOT EXISTS idx_interactions_ts ON interactions(ts);
"""

INTERACTION_FIELDS = ("source", "heard", "command", "confidence", "answer",
                      "rule", "face", "response_ms", "error")


COMMIT_EVERY_S = 5      # readings are saved in groups, not one disk write a second
VALID = "NOT (temp = 0 AND hum = 0)"     # old rows from a broken DHT22


def now_iso() -> str:
    return dt.datetime.now().isoformat(timespec="milliseconds")


class Database:
    def __init__(self, path: str | Path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self._committed = time.monotonic()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def close(self):
        with self._lock:
            self._conn.commit()
            self._conn.close()

    # ----- writes -----

    def insert_reading(self, temp, hum, light, ts: str | None = None) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO sensor_readings (ts, temp, hum, light) VALUES (?, ?, ?, ?)",
                (ts or now_iso(), temp, hum, light),
            )
            if time.monotonic() - self._committed >= COMMIT_EVERY_S:
                self._commit()

    def _commit(self):
        self._conn.commit()
        self._committed = time.monotonic()

    def save_timer(self, timer: dict | None) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM timers")
            if timer:
                self._conn.execute("INSERT INTO timers (id, kind, total_s, ends_at) VALUES (1, ?, ?, ?)",
                                   (timer["kind"], timer["total_s"], timer["ends_at"]))
            self._commit()

    def load_timer(self) -> dict | None:
        rows = self._rows("SELECT kind, total_s, ends_at FROM timers")
        return rows[0] if rows else None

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
            self._commit()
            return cur.lastrowid

    # ----- what you told Dost -----

    def facts(self) -> list[dict]:
        return self._rows("SELECT key, value, ts FROM facts ORDER BY ts")

    def set_fact(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute("INSERT INTO facts (key, value, ts) VALUES (?, ?, ?) ON CONFLICT(key) "
                               "DO UPDATE SET value = excluded.value, ts = excluded.ts", (key, value, now_iso()))
            self._commit()

    def delete_fact(self, key: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM facts WHERE key = ?", (key,))
            self._commit()

    def dates(self) -> list[dict]:
        return self._rows("SELECT id, label, day, yearly FROM dates ORDER BY day")

    def add_date(self, label: str, day: str, yearly: bool) -> int:
        with self._lock:
            cur = self._conn.execute("INSERT INTO dates (label, day, yearly, ts) VALUES (?, ?, ?, ?)",
                                     (label, day, int(yearly), now_iso()))
            self._commit()
            return cur.lastrowid

    def delete_date(self, date_id: int) -> bool:
        with self._lock:
            n = self._conn.execute("DELETE FROM dates WHERE id = ?", (date_id,)).rowcount
            self._commit()
            return n > 0

    def forget_everything(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM facts")
            self._conn.execute("DELETE FROM dates")
            self._commit()

    # ----- focus -----

    def add_focus(self, started: float, ended: float, planned_s: int, focused_s: int, finished: bool) -> None:
        iso = lambda t: dt.datetime.fromtimestamp(t).isoformat(timespec="seconds")  # noqa: E731
        with self._lock:
            self._conn.execute("INSERT INTO focus_sessions (started, ended, planned_s, focused_s, finished) "
                               "VALUES (?, ?, ?, ?, ?)", (iso(started), iso(ended), planned_s, focused_s, int(finished)))
            self._commit()

    def focus_days(self, days: int = 7, today: dt.date | None = None) -> list[dict]:
        """Seconds of focus on each of the last days, oldest first."""
        today = today or dt.date.today()
        first = today - dt.timedelta(days=days - 1)
        rows = {r["day"]: r for r in self._rows(
            "SELECT substr(started, 1, 10) AS day, SUM(focused_s) AS s, COUNT(*) AS n, SUM(finished) AS done "
            "FROM focus_sessions WHERE started >= ? GROUP BY 1", (first.isoformat(),))}
        out = []
        for i in range(days):
            d = (first + dt.timedelta(days=i)).isoformat()
            r = rows.get(d)
            out.append({"day": d, "seconds": int(r["s"]) if r else 0, "sessions": r["n"] if r else 0,
                        "finished": int(r["done"] or 0) if r else 0})
        return out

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

    def _rows(self, sql: str, args=()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, args).fetchall()]

    def history(self, limit: int = 50, before: int | None = None, commands_only: bool = True,
                search: str | None = None) -> list[dict]:
        """Newest first. before: an id, for the next page."""
        where, args = ["1=1"], []
        if commands_only:
            where.append("source != 'idle'")
        if before:
            where.append("id < ?")
            args.append(before)
        if search:
            where.append("(heard LIKE ? ESCAPE '!' OR answer LIKE ? ESCAPE '!')")
            like = "%" + re.sub(r"([!%_])", r"!\1", search) + "%"
            args += [like, like]
        return self._rows(f"SELECT * FROM interactions WHERE {' AND '.join(where)} "
                          "ORDER BY id DESC LIMIT ?", (*args, limit))

    def readings(self, hours: float, points: int = 240, now: dt.datetime | None = None) -> dict:
        """Averages over equal steps, oldest first. A step without a valid value is None,
        so a chart shows a gap there and not a line through nothing."""
        now = now or dt.datetime.now()
        start = now - dt.timedelta(hours=hours)
        step = max(1.0, hours * 3600 / points)
        rows = self._rows(
            f"""SELECT CAST((julianday(ts) - julianday(?)) * 86400 / ? AS INTEGER) AS slot,
                       AVG(CASE WHEN {VALID} THEN temp END) AS temp,
                       AVG(CASE WHEN {VALID} THEN hum END) AS hum,
                       AVG(light) AS light
                FROM sensor_readings WHERE ts >= ? GROUP BY slot ORDER BY slot""",
            (start.isoformat(), step, start.isoformat(timespec="milliseconds")))
        by_slot = {r["slot"]: r for r in rows}
        n = int(hours * 3600 / step)
        out: dict = {"start": start.timestamp(), "step_s": step, "temp": [], "hum": [], "light": []}
        for i in range(n):
            r = by_slot.get(i)
            for k in ("temp", "hum", "light"):
                v = r[k] if r else None
                out[k].append(None if v is None else round(v, 1))
        return out

    def analytics(self, days: int) -> dict:
        """What was asked, how fast the answers were, and when."""
        since = (dt.datetime.now() - dt.timedelta(days=days)).isoformat()
        where = "WHERE source != 'idle' AND ts >= ?"
        total = self._rows(f"""SELECT COUNT(*) AS commands,
                                      SUM(source IN ('dost_mic', 'laptop_mic')) AS spoken,
                                      SUM(rule = 'low_confidence') AS not_understood,
                                      SUM(error IS NOT NULL) AS errors
                               FROM interactions {where}""", (since,))[0]

        def ms(sources: str) -> dict:
            v = sorted(r["response_ms"] for r in self._rows(
                f"SELECT response_ms FROM interactions {where} AND response_ms IS NOT NULL "
                f"AND command != 'music' AND source {sources} ('dost_mic', 'laptop_mic')", (since,)))
            return {"count": len(v), "median": v[len(v) // 2] if v else None,
                    "slowest": v[-1] if v else None}

        def counts(column: str) -> list[dict]:
            return self._rows(f"SELECT {column} AS name, COUNT(*) AS count FROM interactions {where} "
                              f"AND {column} IS NOT NULL GROUP BY 1 ORDER BY 2 DESC, 1", (since,))
        return {
            "days": days,
            **{k: v or 0 for k, v in total.items()},
            "typed_ms": ms("NOT IN"), "voice_ms": ms("IN"),
            "commands_by_type": counts("command"), "faces": counts("face"),
            "by_hour": counts("CAST(strftime('%H', ts) AS INTEGER)"),
            "by_day": self._rows(f"SELECT substr(ts, 1, 10) AS name, COUNT(*) AS count "
                                 f"FROM interactions {where} GROUP BY 1 ORDER BY 1", (since,)),
        }

    def day(self, day: dt.date) -> tuple[list[dict], list[float]]:
        """(that day's interactions, oldest first; its light averages by hour)"""
        span = (day.isoformat(), (day + dt.timedelta(days=1)).isoformat())
        rows = self._rows("SELECT * FROM interactions WHERE ts >= ? AND ts < ? ORDER BY id", span)
        light = self._rows("SELECT AVG(light) AS v FROM sensor_readings WHERE ts >= ? AND ts < ? "
                           "AND light IS NOT NULL GROUP BY substr(ts, 1, 13)", span)
        return rows, [r["v"] for r in light]

    def export(self, table: str):
        """Rows of a whole table, header first."""
        if table not in ("interactions", "sensor_readings"):
            raise ValueError(table)
        last = 0
        yield [c["name"] for c in self._rows(f"PRAGMA table_info({table})")]
        while rows := self._rows(f"SELECT * FROM {table} WHERE id > ? ORDER BY id LIMIT 5000", (last,)):
            yield from (list(r.values()) for r in rows)
            last = rows[-1]["id"]
