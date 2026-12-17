"""Timers and focus sessions: "set a timer for ten minutes", "start a focus session",
"how long is left", "cancel the timer". One runs at a time; a new one replaces it. It is
saved in the database, so closing and reopening Dost does not lose it."""

from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass

from app.math_solver import words_to_digits

FOCUS_MIN = 25
MAX_S = 12 * 3600
_UNIT = {"s": 1, "m": 60, "h": 3600}
_TIME = re.compile(r"(\d+(?:\s*\.\s*\d+)?)\s*-?\s*(hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b")
_TOPIC = re.compile(r"\b(timers?|countdown|focus|pomodoro|study session)\b")
_CANCEL = re.compile(r"\b(cancel|stop|end|clear|delete|forget|turn off)\b")
_ASK = re.compile(r"\b(how (?:long|much)|time left|remaining|left on|when (?:is|does|will))\b")


@dataclass
class Timer:
    kind: str            # "timer" or "focus"
    total_s: int
    ends_at: float       # time.time(), so it survives a restart

    def left(self, now: float | None = None) -> int:
        return max(0, round(self.ends_at - (time.time() if now is None else now)))

    def as_dict(self) -> dict:
        return asdict(self)


def parse(text: str) -> tuple[str, int, str] | None:
    """Words -> (action, seconds, kind), or None if it isn't about a timer.
    Actions: "set", "cancel", "ask", and "how_long" when no time was given."""
    t = words_to_digits(re.sub(r"\b(?:an?|one) hour and a half\b", "90 minutes", (text or "").lower()))
    t = re.sub(r"\bhalf an hour\b", "30 minutes", t)
    t = re.sub(r"\b(\d+) and a half (minutes?|hours?)\b", r"\1.5 \2", t)
    t = re.sub(r"\ban? (minute|hour)\b", r"1 \1", t)
    if not _TOPIC.search(t):
        # "wake me in 10 minutes" / "tell me in 5 minutes" also work
        if not (re.search(r"\b(?:wake|tell|remind|nudge|ping) me in\b", t) and _TIME.search(t)):
            return None
    kind = "focus" if re.search(r"\b(focus|pomodoro|study)\b", t) else "timer"
    if _ASK.search(t):
        return "ask", 0, kind
    if _CANCEL.search(t):
        return "cancel", 0, kind
    total = sum(float(n.replace(" ", "")) * _UNIT[u[0]] for n, u in _TIME.findall(t))
    if not total:
        return ("set", FOCUS_MIN * 60, kind) if kind == "focus" else ("how_long", 0, kind)
    return "set", int(min(MAX_S, max(1, round(total)))), kind


def spoken(seconds: int) -> str:
    """90 -> "1 minute and 30 seconds"; long times are rounded to the minute."""
    h, rest = divmod(int(seconds), 3600)
    m, s = divmod(rest, 60)
    if h or m >= 5:
        s = 0
    parts = [f"{n} {name}{'' if n == 1 else 's'}"
             for n, name in ((h, "hour"), (m, "minute"), (s, "second")) if n]
    return " and ".join(parts) or "a moment"


def short(seconds: int) -> str:
    """For the screen: minutes while there are minutes, then seconds."""
    if seconds >= 3600:
        return f"{seconds // 3600}h {seconds % 3600 // 60:02d}m"
    return f"{-(-seconds // 60)} min" if seconds > 60 else f"{seconds} s"
