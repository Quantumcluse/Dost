"""Dost's voice: the character, the cache, the order of engines, stopping. No sound is made."""

import threading
import time

import numpy as np
import pytest

from app import voice
from app.core import load_config
from app.voice import RATE, STYLES, Voice, character, chirp, loudness, trim


def tone(hz=200, sec=1.0, rate=24000):
    return (0.5 * np.sin(2 * np.pi * hz * np.arange(int(sec * rate)) / rate)).astype(np.float32)


def main_hz(x):
    return np.argmax(np.abs(np.fft.rfft(x))) * RATE / len(x)


class Engine:
    quick = True

    def __init__(self, name="a", broken=False):
        self.name = self.label = self.key = name
        self.broken, self.calls = broken, []

    def synth(self, text, speed):
        self.calls.append((text, speed))
        if self.broken:
            raise RuntimeError("no model")
        return tone(200, 1 / speed), 24000


@pytest.fixture
def cfg():
    return load_config()["speak"]


def make(cfg, tmp_path, *engines, player=None):
    return Voice(cfg, tmp_path, tmp_path / "cache", engines=list(engines),
                 player=player or (lambda *a: a[4](0.0) or True))


def wait_for(cond, timeout=3):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_character_is_higher_and_shorter():
    x = character(tone(200, 1.2), 24000, 1.2, 0, 55)
    assert main_hz(x) == pytest.approx(240, abs=2) and len(x) / RATE == pytest.approx(1, abs=0.01)


def test_pitch_does_not_change_the_pace(cfg, tmp_path):
    cfg["chirps"] = False
    lengths = []
    for pitch in (1.0, 1.4):
        cfg["pitch"] = pitch
        lengths.append(len(make(cfg, tmp_path, Engine()).render("hello", "answer")))
    assert lengths[0] == pytest.approx(lengths[1], rel=0.03)


def test_robot_layer_changes_it_but_not_too_much():
    plain, robot = (character(tone(), 24000, 1.2, r, 55) for r in (0, 0.22))
    diff = np.abs(plain - robot).mean() / np.abs(plain).mean()
    assert 0.05 < diff < 0.8 and np.abs(robot).max() <= 0.951


@pytest.mark.parametrize("name", ["hello", "down", "ding", "note", "giggle"])
def test_chirps_are_short_and_quiet(name):
    x = chirp(name)
    assert 0.1 < len(x) / RATE < 0.5 and np.abs(x).max() < 0.5


def test_every_style_is_used_somewhere_and_works(cfg, tmp_path):
    from app.core import STYLES as used
    assert set(used.values()) <= set(STYLES)
    v = make(cfg, tmp_path, Engine())
    assert all(len(v.render("hi", s)) for s in STYLES)


def test_mouth_follows_the_sound():
    x = np.concatenate([np.zeros(RATE // 2), tone(200, 0.5), np.zeros(RATE // 2)]).astype(np.float32)
    m = loudness(x)
    assert len(m) == 30 and max(m[:9]) == 0 and min(m[11:19]) > 0.9 and max(m[21:]) == 0
    assert loudness(np.zeros(0)) == []


def test_trim():
    x = np.concatenate([np.zeros(24000), tone(), np.zeros(24000)]).astype(np.float32)
    assert len(trim(x, 24000)) / 24000 == pytest.approx(1, abs=0.12)
    assert not trim(np.zeros(100, np.float32), 24000).any()


def test_second_time_comes_from_the_cache(cfg, tmp_path):
    e = Engine()
    a, b = make(cfg, tmp_path, e).render("hi"), make(cfg, tmp_path, e).render("hi")
    assert len(e.calls) == 1 and np.allclose(a, b, atol=1e-3)
    cfg["robot"] = 0.1                  # another sound: made again
    make(cfg, tmp_path, e).render("hi")
    assert len(e.calls) == 2


def test_damaged_cache_file_is_made_again(cfg, tmp_path):
    e = Engine()
    v = make(cfg, tmp_path, e)
    v.render("hi")
    next((tmp_path / "cache").glob("*.wav")).write_bytes(b"oops")
    assert len(v.render("hi")) and len(e.calls) == 2


def test_broken_engine_hands_over_to_the_next(cfg, tmp_path):
    bad, good = Engine("bad", broken=True), Engine("good")
    v = make(cfg, tmp_path, bad, good)
    assert len(v.render("hi")) and v.info()["engine"] == "good"
    v.render("again")
    assert len(bad.calls) == 1          # not tried every time


def test_chosen_engine_goes_first(cfg, tmp_path):
    cfg["engine"] = "b"
    assert make(cfg, tmp_path, Engine("a"), Engine("b")).info()["engine"] == "b"


def test_without_the_model_the_windows_voice_is_used(cfg, tmp_path):
    assert [e.name for e in voice._engines(cfg, tmp_path)] == ["windows"]


def test_start_and_end_are_reported(cfg, tmp_path):
    got = []
    v = make(cfg, tmp_path, Engine())
    v.on_start = lambda text, sec, loud, step, heard_in: got.append((text, round(sec), len(loud)))
    v.on_end = got.append
    v.say("hello there")
    assert wait_for(lambda: len(got) == 2)
    assert got[0][0] == "hello there" and got[0][2] > 10 and got[1] is True
    assert wait_for(lambda: not v.busy)
    v.close()


def test_stop_and_new_line_interrupt(cfg, tmp_path):
    said, ends = [], []

    def slow(x, volume, output, stop, started):
        started(0.0)
        return not stop.wait(5)

    v = make(cfg, tmp_path, Engine(), player=slow)
    v.on_start = lambda text, *a: said.append(text)
    v.on_end = ends.append
    v.say("one")
    assert wait_for(lambda: said == ["one"])
    t = time.monotonic()
    v.say("two")
    assert wait_for(lambda: said == ["one", "two"])
    v.stop()
    assert wait_for(lambda: ends == [False, False]) and time.monotonic() - t < 1
    assert not v.busy
    v.close()


def test_no_speakers_is_a_problem_not_a_crash(cfg, tmp_path):
    def broken(*a):
        raise OSError("no device")
    problems, v = [], make(cfg, tmp_path, Engine(), player=broken)
    v.on_problem = problems.append
    v.say("hi")
    assert wait_for(lambda: problems)
    v.say("hi again")
    assert wait_for(lambda: len(problems) == 2)     # still alive
    v.close()


def test_preparing_waits_for_what_is_said_now(cfg, tmp_path):
    e = Engine()
    e.quick = False
    v = make(cfg, tmp_path, e)
    v.prepare([("a", "answer"), ("b", "joke")])
    assert wait_for(lambda: len(e.calls) == 2)
    v.say("a")
    assert wait_for(lambda: not v.busy) and len(e.calls) == 2
    v.close()
    assert not any(t.name == "dost-speak" and t.is_alive() for t in threading.enumerate())


# ----- the mouth on the desk follows the voice -----

def test_talk_spans_rest_in_pauses_but_not_between_words():
    loud = [0, .5, .6, .5, 0, 0, .4, .5] + [0] * 6 + [.7, .8, .9, .6, 0]
    assert voice.talk_spans(loud) == [(0.05, 0.35), (0.7, 0.2)]


def test_talk_spans_skip_clicks_and_silence():
    assert voice.talk_spans([0, 0, 0]) == []
    assert voice.talk_spans([0, .9, 0, 0, 0, 0, 0]) == []          # one 50 ms click is not speech
    assert voice.talk_spans([]) == []


def test_start_waits_for_the_speaker(cfg, tmp_path):
    heard = []
    v = make(cfg, tmp_path, Engine(), player=lambda x, vol, out, stop, started: started(0.05) or True)
    v.cfg = {**v.cfg, "mouth_delay_ms": 200}           # a Bluetooth speaker's hidden delay
    v.on_start = lambda text, sec, loud, step, heard_in: heard.append(heard_in)
    v.say("hello there")
    assert wait_for(lambda: heard) and heard[0] == pytest.approx(0.25)
    v.close()
