"""Settings you can change while Dost runs.

config.yaml holds the defaults and every other number. What you change in the interface is
kept apart in data/settings.json and laid over it, so the defaults are never lost. Only the
settings listed here can be changed, and only within their limits."""

from __future__ import annotations

import json
import logging
from pathlib import Path

log = logging.getLogger("dost.settings")


def _number(low, high, whole=False):
    def check(v):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v <= high:
            raise ValueError(f"must be a number from {low} to {high}")
        return int(v) if whole else float(v)
    return check


def _one_of(*options):
    def check(v):
        if v not in options:
            raise ValueError(f"must be one of: {', '.join(map(str, options))}")
        return v
    return check


def _switch(v):
    if not isinstance(v, bool):
        raise ValueError("must be on or off")
    return v


def _text(most, empty=True):
    def check(v):
        if v is None and empty:
            return None
        if not isinstance(v, str) or len(v) > most or (not v.strip() and not empty):
            raise ValueError(f"must be text of at most {most} characters")
        return v.strip() or None
    return check


ALLOWED = {
    "speak.enabled": _switch,
    "speak.engine": _one_of("auto", "kitten", "windows"),
    "speak.volume": _number(0, 1),
    "speak.pitch": _number(1.0, 1.4),
    "speak.robot": _number(0, 0.5),
    "speak.speed": _number(0.7, 1.4),
    "speak.chirps": _switch,
    "speak.mouth_delay_ms": _number(0, 600),
    "speak.output": _text(200),
    "voice.mic": _one_of("dost", "laptop"),
    "voice.listen_s": _number(1, 5, whole=True),
    "voice.input": _text(200),
    "room.dark_light": _number(0, 4095, whole=True),
    "room.bright_light": _number(0, 4095, whole=True),
    "room.hot_c": _number(15, 45),
    "room.humid_pct": _number(30, 100),
    "idle.rest_face": _one_of("neutral", "happy"),
    "idle.moments": _switch,
    "idle.liveliness": _one_of("calm", "normal", "lively"),
    "presence.welcome": _switch,
    "presence.away_min": _number(5, 240, whole=True),
    "presence.quiet_from": _number(0, 23, whole=True),
    "presence.quiet_to": _number(0, 23, whole=True),
    "weather.place": _text(60, empty=False),
    "weather.latitude": _number(-90, 90),
    "weather.longitude": _number(-180, 180),
    "spotify.open_player": _switch,
    "dance.to_the_beat": _switch,
    "wellbeing.nudges": _switch,
    "wellbeing.sit_min": _number(30, 240, whole=True),
    "wellbeing.late_night": _switch,
}


class Settings:
    """Changes cfg in place, so everything that holds cfg sees the new value."""

    def __init__(self, cfg: dict, path: str | Path):
        self.cfg = cfg
        self.path = Path(path)
        self.defaults = {k: self._get(k) for k in ALLOWED}
        self.changed: dict = {}
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            saved = {}
        except (OSError, ValueError) as e:
            log.warning("settings file not readable, using the defaults: %s", e)
            saved = {}
        for k, v in (saved.items() if isinstance(saved, dict) else ()):
            try:
                self.changed[k] = ALLOWED[k](v)
                self._set(k, self.changed[k])
            except (KeyError, ValueError) as e:
                log.warning("saved setting %s ignored: %s", k, e)

    def _get(self, key: str):
        section, name = key.split(".")
        return self.cfg[section][name]

    def _set(self, key: str, value):
        section, name = key.split(".")
        self.cfg[section][name] = value

    def all(self) -> dict:
        return {k: self._get(k) for k in ALLOWED}

    def update(self, changes: dict) -> dict:
        """All or nothing. Raises ValueError with a sentence for the user. None as a value
        for a setting that can't be empty means: back to the default."""
        good = {}
        for k, v in changes.items():
            if k not in ALLOWED:
                raise ValueError(f"{k} can't be changed here")
            if v is None:
                v = self.defaults[k]
            try:
                good[k] = ALLOWED[k](v)
            except ValueError as e:
                raise ValueError(f"{k} {e}") from None
        new = {**self.all(), **good}
        if new["room.bright_light"] < new["room.dark_light"]:
            raise ValueError("the wake-up light must not be below the sleep light")
        for k, v in good.items():
            self._set(k, v)
            if v == self.defaults[k]:
                self.changed.pop(k, None)
            else:
                self.changed[k] = v
        self._save()
        return good

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.changed, indent=1), encoding="utf-8")
        tmp.replace(self.path)
