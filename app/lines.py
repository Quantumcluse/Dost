"""Picks one of several ways to say the same thing (app/lines.yaml)."""

from __future__ import annotations

import random
from pathlib import Path

import yaml

LINES_FILE = Path(__file__).resolve().parent / "lines.yaml"


class Lines:
    def __init__(self, path: str | Path = LINES_FILE, rng: random.Random | None = None):
        with open(path, encoding="utf-8") as f:
            self.lines: dict[str, list[str]] = yaml.safe_load(f) or {}
        self.rng = rng or random.Random()
        self._last: dict[str, str] = {}

    def pick(self, rule: str, default: str = "", **parts) -> str:
        """Another line than last time. Lines with {parts} are only used when given them."""
        options = [o for o in self.lines.get(rule) or [] if ("{" in o) == bool(parts)]
        fresh = [o for o in options if o != self._last.get(rule)] or options
        if not fresh:
            return default
        line = self._last[rule] = self.rng.choice(fresh)
        return line.format(**parts) if parts else line

    def fixed(self) -> list[tuple[str, str]]:
        """(rule, line) for every line without {parts}, to prepare the voice in advance."""
        return [(rule, o) for rule, options in self.lines.items() for o in options if "{" not in o]
