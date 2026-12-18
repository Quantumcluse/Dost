"""What Dost is doing right now, and why.

Every part of the program that wants to change Dost makes a *claim*: a layer and a look
(a fusion.Decision). The highest layer wins. When a claim ends, whatever is below it shows
again by itself, so nobody has to remember what to go back to.

Both bodies, the OLED and the virtual Dost, draw the winner. Nothing else picks a face.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from enum import IntEnum
from typing import Callable

from app.fusion import Decision


class Layer(IntEnum):
    """Higher wins."""
    REST = 10         # always there
    IDLE = 20         # a smug look, a glance: a few seconds
    SLEEP = 30        # the room is dark
    MUSIC = 40        # a song is playing
    WAKE = 50         # "I AM AWAKE!"
    JOKE = 60         # a joke waits for "what?"
    MANUAL = 70       # chosen in Device controls
    GAME = 75         # a game on his face
    ANSWER = 80       # the reply to a command
    THINKING = 90     # working on it
    LISTENING = 100   # recording


@dataclass
class Claim:
    layer: Layer
    look: Decision
    since: float
    until: float | None = None     # None: until released


class Companion:
    """Holds the claims. No timers or threads of its own: tick() ends what is over."""

    def __init__(self, rest: Decision, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._lock = threading.RLock()
        self._claims: dict[Layer, Claim] = {Layer.REST: Claim(Layer.REST, rest, clock())}

    def claim(self, layer: Layer, look: Decision, seconds: float | None = None) -> Claim:
        """A new claim on a layer replaces the old one."""
        with self._lock:
            now = self._clock()
            c = Claim(layer, look, now, None if seconds is None else now + seconds)
            self._claims[layer] = c
            return c

    def release(self, *layers: Layer) -> None:
        with self._lock:
            for layer in layers:
                if layer != Layer.REST:
                    self._claims.pop(layer, None)

    def keep(self, layer: Layer, seconds: float) -> None:
        """Makes sure a timed claim lasts at least this much longer."""
        with self._lock:
            c = self._claims.get(layer)
            if c and c.until is not None:
                c.until = max(c.until, self._clock() + seconds)

    def tick(self) -> list[Claim]:
        """Removes the claims whose time is up and returns them."""
        with self._lock:
            now = self._clock()
            over = [c for c in self._claims.values() if c.until is not None and now >= c.until]
            for c in over:
                del self._claims[c.layer]
            return over

    def get(self, layer: Layer) -> Claim | None:
        with self._lock:
            return self._claims.get(layer)

    def current(self) -> Claim:
        with self._lock:
            return self._claims[max(self._claims)]
