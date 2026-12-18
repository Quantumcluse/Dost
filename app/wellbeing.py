"""Looking after you: after a long time at the laptop without a break, Dost suggests a stretch
or a glass of water; deep in the night, with the light on and you still at it, he suggests bed.

Whether you are at the laptop comes from how long ago any key or mouse was used (presence.py),
never from what you do. A break of a few minutes starts the count again.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

AT_LAPTOP_S = 120       # a key or the mouse within this long: you are at the laptop


@dataclass
class Nudge:
    kind: str           # "move", "water" or "sleep"
    minutes: int = 0    # how long you have been sitting


class Wellbeing:
    def __init__(self):
        self.sitting_since: float | None = None
        self.turn = 0
        self.night_done: dt.date | None = None

    def step(self, idle_s: float | None, now: float, clock: dt.datetime, cfg: dict,
             dark: bool | None, focusing: bool) -> Nudge | None:
        """Called every few seconds. A nudge, once, when one is due."""
        if idle_s is None or not cfg["nudges"]:
            return None
        if idle_s >= cfg["break_min"] * 60:
            self.sitting_since = None               # a real break
            return None
        if idle_s < AT_LAPTOP_S and self.sitting_since is None:
            self.sitting_since = now - idle_s
        if cfg["late_night"] and idle_s < AT_LAPTOP_S and dark is not True and self.night_done != clock.date() \
                and _between(clock.hour, cfg["night_from"], cfg["night_to"]) and not focusing:
            self.night_done = clock.date()
            return Nudge("sleep")
        if self.sitting_since is None or focusing or idle_s >= AT_LAPTOP_S:
            return None                             # a focus session isn't interrupted; it waits
        sat = now - self.sitting_since
        if sat >= cfg["sit_min"] * 60:
            self.sitting_since = now                # the next one after as long again
            self.turn += 1
            return Nudge("move" if self.turn % 2 else "water", round(sat / 60))
        return None


def _between(hour: int, start: int, end: int) -> bool:
    return start <= hour < end if start <= end else hour >= start or hour < end


def spoken_minutes(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    if not h:
        return f"{m} minutes"
    hours = "an hour" if h == 1 else f"{h} hours"
    return hours if m < 10 else f"{hours} and a half" if 25 <= m <= 35 and h == 1 else f"{hours} and {m} minutes"
