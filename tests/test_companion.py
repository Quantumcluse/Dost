"""Who decides what Dost shows: claims, layers and time. Plus idle moments, timers,
presence and settings. No threads and no waiting: the clock is moved by hand."""

import itertools
import json
import random

import pytest

from app import timers
from app.companion import Companion, Layer
from app.fusion import Decision
from app.idle import IdleDirector
from app.lines import Lines
from app.presence import Presence, in_quiet_hours
from app.settings import ALLOWED, Settings
from app.core import load_config


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


def look(face):
    return Decision(face=face, rule=face)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def dost(clock):
    return Companion(look("neutral"), clock)


def face(c):
    return c.current().look.face


# ----- claims -----

@pytest.mark.parametrize("low, high", list(itertools.combinations(Layer, 2)))
def test_the_higher_layer_always_wins(dost, low, high):
    for order in ((low, high), (high, low)):
        for layer in order:
            dost.claim(layer, look(layer.name))
        assert face(dost) == high.name
        dost.release(high)
        assert dost.current().layer == low
        dost.release(*Layer)


def test_what_was_below_comes_back(dost, clock):
    dost.claim(Layer.MUSIC, look("music"))
    dost.claim(Layer.ANSWER, look("happy"), 5)
    clock.now += 4.9
    assert dost.tick() == [] and face(dost) == "happy"
    clock.now += 0.2
    assert [c.layer for c in dost.tick()] == [Layer.ANSWER]
    assert face(dost) == "music"


def test_rest_can_not_be_released(dost):
    dost.release(*Layer)
    assert face(dost) == "neutral"


def test_keep_only_makes_longer(dost, clock):
    dost.claim(Layer.ANSWER, look("happy"), 5)
    dost.keep(Layer.ANSWER, 2)
    clock.now += 4
    assert not dost.tick()
    dost.keep(Layer.ANSWER, 2)          # still speaking
    clock.now += 1.5
    assert not dost.tick()
    clock.now += 0.6
    assert dost.tick()
    dost.keep(Layer.ANSWER, 2)          # nothing there: no error
    dost.claim(Layer.SLEEP, look("sleepy"))
    dost.keep(Layer.SLEEP, 2)           # has no end, and doesn't get one
    clock.now += 100
    assert not dost.tick()


def test_any_order_of_claims_shows_the_highest(dost, clock):
    rng, alive = random.Random(4), {Layer.REST: None}
    for _ in range(3000):
        layer = rng.choice(list(Layer)[1:])
        if rng.random() < 0.6:
            sec = rng.choice([None, 1, 5])
            dost.claim(layer, look(layer.name), sec)
            alive[layer] = sec and clock.now + sec
        else:
            dost.release(layer)
            alive.pop(layer, None)
        clock.now += rng.random()
        dost.tick()
        alive = {k: v for k, v in alive.items() if v is None or v > clock.now}
        assert dost.current().layer == max(alive)


# ----- idle moments -----

def moments(director, clock, seconds, step=0.5):
    out = []
    for _ in range(int(seconds / step)):
        clock.now += step
        m = director.next()
        if m:
            out.append((clock.now, m[0].face, m[1]))
    return out


def test_idle_moments_are_rare_short_and_varied(clock):
    got = moments(IdleDirector("normal", random.Random(1), clock), clock, 3 * 3600)
    gaps = [b[0] - a[0] for a, b in zip(got, got[1:])]
    assert all(45 <= g <= 121 for g in gaps)
    assert all(a[1] != b[1] for a, b in zip(got, got[1:]))
    assert {"smug", "curious"} <= {m[1] for m in got}
    assert all(2 <= m[2] <= 3 for m in got)


def test_no_idle_moment_while_busy(clock):
    d = IdleDirector("lively", random.Random(1), clock)
    for _ in range(600):
        clock.now += 1
        d.busy()
        assert d.next() is None
    assert all(t > clock.now - 600 for t, *_ in moments(d, clock, 60))


def test_not_smug_right_after_a_mistake(clock):
    for seed in range(30):
        d = IdleDirector("lively", random.Random(seed), clock)
        clock.now += 100
        d.busy(problem=True)
        clock.now += 16
        m = d.next()
        assert m and m[0].face != "smug"


def test_looks_up_when_the_light_changes(clock):
    d = IdleDirector("calm", random.Random(1), clock)
    clock.now += 20
    d.light_changed()
    clock.now += 2
    assert d.next()[0].face == "curious"


# ----- timers -----

@pytest.mark.parametrize("text, want", [
    ("set a timer for ten minutes", ("set", 600, "timer")),
    ("timer 90 seconds", ("set", 90, "timer")),
    ("set a timer for an hour and a half", ("set", 5400, "timer")),
    ("set a timer for half an hour", ("set", 1800, "timer")),
    ("set a timer for two and a half minutes", ("set", 150, "timer")),
    ("wake me in 20 minutes", ("set", 1200, "timer")),
    ("start a focus session", ("set", 1500, "focus")),
    ("focus for 45 minutes", ("set", 2700, "focus")),
    ("how long is left on the timer", ("ask", 0, "timer")),
    ("cancel the timer", ("cancel", 0, "timer")),
    ("stop the focus session", ("cancel", 0, "focus")),
    ("set a timer", ("how_long", 0, "timer")),
    ("set a timer for 99 hours", ("set", timers.MAX_S, "timer")),
    ("set an alarm for seven", None), ("what is 12 times 7", None), ("pause the music", None),
    ("what time is it", None), ("", None),
])
def test_timer_words(text, want):
    assert timers.parse(text) == want


def test_timer_time_in_words():
    assert timers.spoken(90) == "1 minute and 30 seconds"
    assert timers.spoken(1500) == "25 minutes" and timers.spoken(3600) == "1 hour"
    assert (timers.short(1500), timers.short(59), timers.short(3900)) == ("25 min", "59 s", "1h 05m")


# ----- coming back -----

def test_notices_a_return_once():
    idle = iter([1, 600, 1799, 5, 900, 1900, 3600, 0.4, 1, 2])
    p = Presence(30, lambda: next(idle))
    assert [p.came_back() for _ in range(10)] == [None] * 7 + [60] + [None] * 2


def test_presence_without_windows():
    assert Presence(30, lambda: None).came_back() is None


@pytest.mark.parametrize("hour, quiet", [(22, False), (23, True), (3, True), (6, True), (7, False)])
def test_quiet_hours_over_midnight(hour, quiet):
    assert in_quiet_hours(hour, 23, 7) is quiet
    assert in_quiet_hours(hour, 7, 7) is False


# ----- lines -----

def test_lines_never_repeat_and_fill_in_parts():
    lines = Lines(rng=random.Random(2))
    said = [lines.pick("greeting") for _ in range(50)]
    assert all(a != b for a, b in zip(said, said[1:])) and len(set(said)) > 3
    assert "25 minutes" in lines.pick("focus_start", time="25 minutes")
    assert lines.pick("focus_start", "as is") == "as is"        # needs {time}, not given
    assert lines.pick("no such rule", "as is") == "as is"
    assert all("{" not in text for _, text in lines.fixed())


# ----- settings -----

def test_settings_are_kept_apart_and_come_back(tmp_path):
    cfg, path = load_config(), tmp_path / "settings.json"
    s = Settings(cfg, path)
    s.update({"speak.volume": 0.4, "idle.liveliness": "lively"})
    assert cfg["speak"]["volume"] == 0.4
    again = load_config()
    assert Settings(again, path).all()["speak.volume"] == 0.4 and again["idle"]["liveliness"] == "lively"
    s.update({"speak.volume": None})                # back to the default
    assert json.loads(path.read_text()) == {"idle.liveliness": "lively"}


@pytest.mark.parametrize("change", [
    {"speak.volume": 2}, {"speak.volume": True}, {"speak.volume": "loud"}, {"voice.mic": "phone"},
    {"api.port": 1}, {"db.path": "C:/x"}, {"idle.moments": 1}, {"weather.place": ""},
    {"room.dark_light": 900}, {"speak.pitch": 1.1, "speak.robot": 9},
])
def test_bad_settings_change_nothing(tmp_path, change):
    cfg = load_config()
    s = Settings(cfg, tmp_path / "settings.json")
    before = s.all()
    with pytest.raises(ValueError):
        s.update(change)
    assert s.all() == before and not (tmp_path / "settings.json").exists()


@pytest.mark.parametrize("saved", ["not json", "[]", '{"speak.volume": 7, "nope": 1}'])
def test_damaged_settings_file_means_defaults(tmp_path, saved):
    path = tmp_path / "settings.json"
    path.write_text(saved)
    s = Settings(load_config(), path)
    assert s.all() == s.defaults


def test_every_default_is_allowed():
    s = Settings(load_config(), "does/not/exist.json")
    for k, v in s.defaults.items():
        assert ALLOWED[k](v) == v
