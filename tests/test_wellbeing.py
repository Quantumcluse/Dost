"""Stretch, water and bedtime nudges (app/wellbeing.py)."""

import datetime as dt
import time

from app.wellbeing import Wellbeing, spoken_minutes
from tests.test_live import core, mp  # noqa: F401 - the fixtures

CFG = {"nudges": True, "sit_min": 90, "break_min": 5, "late_night": True, "night_from": 1, "night_to": 5}
NOON = dt.datetime(2026, 12, 18, 12, 0)


def run(w, minutes, idle=lambda m: 5, clock=NOON, cfg=CFG, focusing=False, dark=False, start=0):
    """Steps every 10 s for this many minutes; the nudges that came, with the minute."""
    out = []
    for s in range(start * 60, (start + minutes) * 60, 10):
        n = w.step(idle(s / 60), float(s), clock, cfg, dark, focusing)
        if n:
            out.append((round(s / 60), n.kind, n.minutes))
    return out


def test_a_nudge_after_long_sitting_and_they_take_turns():
    assert run(Wellbeing(), 200) == [(90, "move", 90), (180, "water", 90)]


def test_a_break_starts_the_count_again():
    away = lambda m: 600 if 60 <= m < 70 else 5     # ten minutes away at the hour
    assert run(Wellbeing(), 170, idle=away) == [(160, "move", 90)]    # 90 minutes from coming back


def test_short_pauses_are_not_a_break():
    pause = lambda m: 180 if int(m) % 20 == 19 else 5   # three minutes without input now and then
    assert [k for _, k, _ in run(Wellbeing(), 100, idle=pause)] == ["move"]


def test_nothing_during_focus_and_nothing_when_off():
    assert run(Wellbeing(), 120, focusing=True) == []
    assert run(Wellbeing(), 120, cfg={**CFG, "nudges": False}) == []


def test_no_presence_no_nudges():
    assert run(Wellbeing(), 120, idle=lambda m: None) == []


def test_bedtime_once_a_night_with_the_light_on():
    night = dt.datetime(2026, 12, 18, 2, 10)
    w = Wellbeing()
    assert run(w, 30, clock=night) == [(0, "sleep", 0)]
    assert run(w, 30, clock=night, start=30) == []
    assert run(Wellbeing(), 30, clock=night, dark=True) == []          # in the dark he lets you be
    assert run(Wellbeing(), 30, clock=night, cfg={**CFG, "late_night": False}) == []
    assert run(Wellbeing(), 30, clock=dt.datetime(2026, 12, 18, 23, 30)) == []


def test_spoken_minutes():
    assert spoken_minutes(45) == "45 minutes"
    assert spoken_minutes(60) == "an hour"
    assert spoken_minutes(90) == "an hour and a half"
    assert spoken_minutes(120) == "2 hours"
    assert spoken_minutes(135) == "2 hours and 15 minutes"


def test_the_program_says_it_with_the_time(core, monkeypatch):  # noqa: F811
    said = []
    own = core._own_words
    monkeypatch.setattr(core, "_own_words", lambda d, *a, **k: (said.append(d), own(d, *a, **k)))
    monkeypatch.setitem(core.cfg["wellbeing"], "late_night", False)  # whatever the hour the test runs at
    monkeypatch.setattr(core.presence, "idle", lambda: 4.0)
    core.wellbeing.sitting_since = time.monotonic() - 95 * 60   # sitting for 95 minutes already
    core._check_wellbeing()                                      # (or his own loop, first)
    assert [d.rule for d in said] == ["move_nudge"]
    d = said[0]
    assert d.text == "Stretch time!"
    assert d.say[0].isupper() and ("hour" in d.say or "minutes" in d.say) and "{" not in d.say, d.say
