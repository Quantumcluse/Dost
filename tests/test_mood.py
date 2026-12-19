"""The mood of the day: how it moves, what it changes (idle moments, line choice) and what it
never changes (answers)."""

import random

import pytest

from app import mood as moodmod
from app.idle import IdleDirector
from app.lines import Lines
from app.mood import Mood


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


def day(clock, hour=14, **cfg):
    return Mood(cfg, clock=clock, hour=lambda: hour)


def test_starts_calm(clock):
    assert day(clock).name == "calm"


def test_jokes_cheer_him_up(clock):
    m = day(clock)
    m.feel("joke_answer", "laugh")
    m.feel("joke_answer", "laugh")
    assert m.name == "cheerful"


def test_the_mood_drifts_back(clock):
    m = day(clock, half_life_min=30)
    m.feel("joke_answer")
    m.feel("joke_answer")
    level = m.level
    clock.now += 30 * 60
    assert m.level == pytest.approx(level / 2)
    clock.now += 2 * 3600
    assert m.name == "calm"


def test_right_answers_in_a_row_make_him_proud(clock):
    m = day(clock, proud_after=5)
    for _ in range(4):
        m.feel("math_ok", "happy")
        clock.now += 60
    assert m.name != "proud"
    m.feel("time", "happy")
    assert m.name == "proud"


def test_a_miss_ends_the_streak(clock):
    m = day(clock, proud_after=3)
    m.feel("math_ok")
    m.feel("math_ok")
    m.feel("low_confidence", "confused")
    m.feel("math_ok")
    assert m.streak == 1 and m.name != "proud"


def test_answers_far_apart_are_not_a_streak(clock):
    m = day(clock, proud_after=2)
    m.feel("math_ok")
    clock.now += moodmod.STREAK_GAP_S + 1
    m.feel("math_ok")
    assert m.name != "proud"


def test_greetings_and_laughs_are_not_answers(clock):
    m = day(clock, proud_after=2)
    m.feel("greeting")
    m.feel("joke_answer")
    m.feel("game_win")
    assert m.streak == 0


def test_misunderstandings_make_him_quiet_not_grumpy(clock):
    m = day(clock)
    for _ in range(10):
        m.feel("low_confidence", "confused")
    assert m.name == "quiet"
    assert m.level >= -1


def test_what_he_does_by_himself_does_not_count(clock):
    m = day(clock)
    for rule in moodmod.NOT_A_MOMENT:
        m.feel(rule)
    assert m.level == 0 and m.streak == 0


@pytest.mark.parametrize("hour, sleepy", [(22, False), (23, True), (2, True), (5, True), (6, False)])
def test_sleepy_late_at_night(clock, hour, sleepy):
    assert (day(clock, hour=hour).name == "sleepy") == sleepy


def test_sleepy_hours_that_dont_cross_midnight(clock):
    assert day(clock, hour=14, sleepy_from=13, sleepy_to=15).name == "sleepy"
    assert day(clock, hour=16, sleepy_from=13, sleepy_to=15).name == "calm"


# ----- idle moments -----

def moments(director, clock, seconds, step=0.5):
    out = []
    for _ in range(int(seconds / step)):
        clock.now += step
        m = director.next()
        if m:
            out.append((clock.now, m[0].face))
    return out


def run(mood, clock, hours=6):
    d = IdleDirector("normal", random.Random(3), clock)
    d.mood = mood
    d._next = d._plan()
    return moments(d, clock, hours * 3600)


def test_cheerful_has_more_moments_and_more_smiles(clock):
    calm, cheerful = run("calm", clock), run("cheerful", clock)
    assert len(cheerful) > len(calm) * 1.3
    share = lambda got, face: sum(f == face for _, f in got) / len(got)
    assert share(cheerful, "happy") > share(calm, "happy") * 1.5


def test_proud_is_mostly_smug(clock):
    calm, proud = run("calm", clock), run("proud", clock)
    share = lambda got: sum(f == "smug" for _, f in got) / len(got)
    assert share(proud) > 0.45 and share(proud) > share(calm) + 0.05   # never twice in a row


def test_sleepy_has_fewer_moments_and_yawns(clock):
    calm, sleepy = run("calm", clock), run("sleepy", clock)
    assert len(sleepy) < len(calm) * 0.75
    assert "sleepy" in {f for _, f in sleepy}
    assert "sleepy" not in {f for _, f in calm}       # only when he is sleepy


def test_mood_is_in_the_reason(clock):
    d = IdleDirector("lively", random.Random(1), clock)
    d.mood = "cheerful"
    got = None
    while not got:
        clock.now += 1
        got = d.next()
    assert "cheerful" in got[0].reason


# ----- lines -----

@pytest.fixture
def lines(tmp_path):
    f = tmp_path / "lines.yaml"
    f.write_text("greeting:\n  - Hi!\n  - Hello!\n"
                 "greeting@sleepy:\n  - Hi... sleepy.\n  - Hi {name}... sleepy.\n", encoding="utf-8")
    return Lines(f, random.Random(1))


def test_mood_lines_are_picked_mostly(lines):
    said = [lines.pick("greeting", mood="sleepy") for _ in range(300)]
    share = said.count("Hi... sleepy.") / len(said)
    assert 0.5 < share < 0.8
    assert {"Hi!", "Hello!"} & set(said)                # the others still come


def test_no_mood_lines_no_change(lines):
    said = {lines.pick("greeting", mood="cheerful") for _ in range(50)}
    assert said == {"Hi!", "Hello!"}


def test_mood_lines_with_a_name(lines):
    said = {lines.pick("greeting", mood="sleepy", name="Hadi") for _ in range(30)}
    assert said == {"Hi Hadi... sleepy."}             # no plain greeting has {name} here


def test_voice_cache_gets_mood_lines_with_their_rule(lines):
    assert ("greeting", "Hi... sleepy.") in lines.fixed()


def test_real_mood_lines_use_real_rules_and_moods():
    real = Lines()
    for key in real.lines:
        if "@" in key:
            rule, m = key.split("@")
            assert rule in real.lines, key
            assert m in moodmod.MOODS, key
