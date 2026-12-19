"""Small moments that make Dost look alive when nothing is going on: a smug look, a curious
glance, a quick smile. The laptop decides when, so the desk and the screen do it together.
Blinking and breathing are not here; each body does those by itself."""

from __future__ import annotations

import random
import time
from typing import Callable

from app.fusion import Decision

# seconds between two moments
LIVELINESS = {"calm": (120, 300), "normal": (45, 120), "lively": (20, 50)}
QUIET_FIRST_S = 15          # nothing before it has been quiet this long
AFTER_PROBLEM_S = 20        # a smug look right after a failure would be rude

MOMENTS = {                 # face -> (how long, how often)
    "smug": (2.5, 5),
    "curious": (2.2, 3),
    "happy": (2.0, 2),
    "sleepy": (3.0, 0),     # only when he is sleepy (MOOD_WEIGHTS)
}

# The mood of the day (app/mood.py): how much longer or shorter the gaps between moments
# are, and how often each moment comes instead.
MOOD_GAPS = {"cheerful": 0.6, "proud": 0.8, "sleepy": 1.8, "calm": 1.0, "quiet": 1.4}
MOOD_WEIGHTS = {
    "cheerful": {"happy": 10, "smug": 2},
    "proud": {"smug": 12, "happy": 1},
    "sleepy": {"sleepy": 6, "smug": 1, "happy": 1},
    "quiet": {"smug": 1},
}

# Saathi, the study personality, is always busy with something: reading, writing, thinking,
# and now and then a look over his glasses.
SAATHI_MOMENTS = {
    "saathi_read": (7.0, 5),
    "saathi_write": (5.5, 4),
    "saathi_think": (3.5, 3),
    "saathi_smug": (2.2, 1),
}
SAATHI_QUIET_FIRST_S = 5


class IdleDirector:
    def __init__(self, liveliness: str = "normal", rng: random.Random | None = None,
                 clock: Callable[[], float] = time.monotonic):
        self.rng = rng or random.Random()
        self.clock = clock
        self.liveliness = liveliness
        self.mood = "calm"
        self._last: str | None = None
        self._problem_at = -1e9
        self._quiet_since = clock()
        self._next = self._plan()

    def _plan(self) -> float:
        low, high = LIVELINESS.get(self.liveliness, LIVELINESS["normal"])
        return self.clock() + self.rng.uniform(low, high) * MOOD_GAPS.get(self.mood, 1.0)

    def busy(self, problem: bool = False) -> None:
        """Something more important is going on."""
        self._quiet_since = self.clock()
        if problem:
            self._problem_at = self._quiet_since

    def light_changed(self) -> None:
        """Someone moved, or a lamp went on: look at it soon."""
        if self._last != "curious":
            self._next = min(self._next, self.clock() + 1)
            self._want = "curious"

    _want: str | None = None

    def next(self) -> tuple[Decision, float] | None:
        """A moment to show now, or None. Call often, only while Dost is resting."""
        now = self.clock()
        if now - self._quiet_since < QUIET_FIRST_S or now < self._next:
            return None
        weight = {m: MOMENTS[m][1] for m in MOMENTS} | MOOD_WEIGHTS.get(self.mood, {})
        choices = [m for m in MOMENTS if m != self._last and weight[m] > 0]
        if now - self._problem_at < AFTER_PROBLEM_S:
            choices = [m for m in choices if m != "smug"] or ["curious"]
        face = self._want if self._want in choices else \
            self.rng.choices(choices, [weight[m] for m in choices])[0]
        self._want, self._last = None, face
        self._next = self._plan()
        return Decision(face=face, led=[0, 0, 0], rule=f"idle_{face}",
                        reason=f"nothing is going on ({self.mood} mood)"), MOMENTS[face][0]

    def next_saathi(self, gap: tuple[float, float], led: list[int]) -> tuple[Decision, float] | None:
        """Saathi's moments: more often, and never the same twice in a row. gap: seconds
        between two of them."""
        now = self.clock()
        if now - self._quiet_since < SAATHI_QUIET_FIRST_S or now < self._next:
            return None
        choices = [m for m in SAATHI_MOMENTS if m != self._last]
        if now - self._problem_at < AFTER_PROBLEM_S:
            choices = [m for m in choices if m != "saathi_smug"]
        face = self.rng.choices(choices, [SAATHI_MOMENTS[m][1] for m in choices])[0]
        self._want, self._last = None, face
        self._next = now + self.rng.uniform(*gap)
        doing = {"saathi_read": "reading", "saathi_write": "writing", "saathi_think": "thinking",
                 "saathi_smug": "looking over his glasses"}[face]
        return Decision(face=face, led=list(led), rule=f"idle_{face}", reason=f"Saathi is {doing}"), \
            SAATHI_MOMENTS[face][0]

    def soon(self, seconds: float) -> None:
        """The next moment comes after at most this long (a new personality starts)."""
        self._next = min(self._next, self.clock() + seconds)
