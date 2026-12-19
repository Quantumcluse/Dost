"""Dost's mood of the day: one number from -1 to 1 that drifts back to 0, nudged by what
happens. Jokes and greetings cheer him up, getting things right makes him proud, not
understanding you brings him down a little, and late at night he gets sleepy.

The mood only changes how often his idle moments come and which ones, and which way of
saying something is picked. It never changes an answer, and it is never unpleasant: the
lowest mood is "quiet", not grumpy.
"""

from __future__ import annotations

import math
import time
from datetime import datetime
from typing import Callable

MOODS = ("cheerful", "proud", "sleepy", "calm", "quiet")

# how much each kind of moment moves the mood
LAUGH = {"joke_answer": 0.25, "pet": 0.2}
WARM = {"greeting": 0.15, "welcome_back": 0.15, "happy_birthday": 0.3, "music_play": 0.08}
MISSED = {"low_confidence": -0.08, "nothing_heard": -0.05, "math_error": -0.08,
          "weather_unavailable": -0.05, "joke_none": -0.03}
RIGHT = 0.04            # any other answer
GAME = 0.1              # playing a game with you
# what doesn't count: things he does by himself, and answers that only show his state
NOT_A_MOMENT = {"rest_awake", "rest_saathi", "light_asleep", "light_awake", "listening",
                "thinking", "manual", "default", "music_playing", "focus_doze", "joke",
                "move_nudge", "water_nudge", "sleep_nudge"}

CHEERFUL_AT = 0.35
QUIET_AT = -0.35
STREAK_GAP_S = 15 * 60  # right answers further apart than this aren't a streak


class Mood:
    def __init__(self, cfg: dict | None = None, clock: Callable[[], float] = time.time,
                 hour: Callable[[], int] = lambda: datetime.now().hour):
        cfg = cfg or {}
        self.half_life_s = float(cfg.get("half_life_min", 30)) * 60
        self.sleepy_from = int(cfg.get("sleepy_from", 23))
        self.sleepy_to = int(cfg.get("sleepy_to", 6))
        self.proud_after = int(cfg.get("proud_after", 5))
        self.clock, self.hour = clock, hour
        self._level, self._at = 0.0, clock()
        self.streak = 0
        self._right_at = -1e9

    @property
    def level(self) -> float:
        """-1 (quiet) to 1 (cheerful), drifting back to 0."""
        now = self.clock()
        if self.half_life_s > 0:
            self._level *= math.pow(0.5, max(0.0, now - self._at) / self.half_life_s)
        self._at = now
        return self._level

    def _nudge(self, by: float):
        self._level = max(-1.0, min(1.0, self.level + by))

    def feel(self, rule: str, face: str = "") -> None:
        """Something happened (a decision's rule and face)."""
        if rule in NOT_A_MOMENT:
            return
        now = self.clock()
        if rule in MISSED or face == "confused":
            self._nudge(MISSED.get(rule, -0.05))
            self.streak = 0
            return
        if rule in LAUGH:
            self._nudge(LAUGH[rule])
            return
        if rule in WARM:
            self._nudge(WARM[rule])
            return
        if rule.startswith("game_"):
            self._nudge(GAME)
            return                      # a game move isn't an answer
        self._nudge(RIGHT)
        self.streak = self.streak + 1 if now - self._right_at < STREAK_GAP_S else 1
        self._right_at = now

    def _night(self) -> bool:
        h, a, b = self.hour(), self.sleepy_from, self.sleepy_to
        return (a <= h or h < b) if a > b else (a <= h < b)

    @property
    def name(self) -> str:
        if self._night():
            return "sleepy"
        if self.streak >= self.proud_after and self.clock() - self._right_at < STREAK_GAP_S:
            return "proud"
        level = self.level
        if level >= CHEERFUL_AT:
            return "cheerful"
        if level <= QUIET_AT:
            return "quiet"
        return "calm"
