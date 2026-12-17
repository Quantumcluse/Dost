"""Notices when you come back to the laptop after a long break.

Only one number is used: how long ago any key or mouse was last touched, which Windows
tells every program. What was typed is never seen."""

from __future__ import annotations

import sys
from typing import Callable


def seconds_since_input() -> float | None:
    if sys.platform != "win32":
        return None
    import ctypes

    class LastInput(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    info = LastInput(cbSize=ctypes.sizeof(LastInput))
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return None
    return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000


class Presence:
    def __init__(self, away_min: float, idle: Callable[[], float | None] = seconds_since_input):
        self.away_min = away_min
        self.idle = idle
        self._longest = 0.0

    def came_back(self) -> float | None:
        """Minutes away, once, at the first key or mouse movement after a long break."""
        s = self.idle()
        if s is None:
            return None
        if s < self._longest and self._longest >= self.away_min * 60:
            away, self._longest = self._longest / 60, s
            return away
        self._longest = s
        return None


def in_quiet_hours(hour: int, start: int, end: int) -> bool:
    """22 to 7 goes over midnight; equal hours mean never."""
    if start == end:
        return False
    return start <= hour < end if start < end else hour >= start or hour < end
