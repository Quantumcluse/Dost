"""Saathi mode in the running program, against the fake Dost and a fake Saathi website:
transforming both ways, what each personality will and won't do, pages, and the API."""

import datetime as dt
import random
import time

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from app import idle, saathi, stt, weather
from app.main import Core, load_config
from app.voice import silent_voice

URL = "http://127.0.0.1:8000"


def wait_for(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def summary(n_deadlines=8):
    now = dt.datetime.now()
    due = [{"course": f"Course {chr(65 + i)} Systems", "title": "x", "kind": "quiz",
            "dueAt": int((now + dt.timedelta(days=i + 1)).timestamp() * 1000), "overdue": False,
            "state": "pending"} for i in range(n_deadlines)]
    return {"account": {"email": "student@students.au.edu.pk", "name": "A Student"},
            "now": int(now.timestamp() * 1000), "deadlines": due,
            "attendance": [{"code": "DB", "title": "Database Systems", "percent": 70, "attended": 14,
                            "held": 20, "status": "short", "canMiss": 0, "mustAttend": 4,
                            "advice": "Attend the next 4 classes in a row to get back to 75%."}],
            "grades": {"cgpa": 3.2, "lastSgpa": 3.4, "lastChange": 0.1, "current": []},
            "study": {"blocks": [], "priorities": []}, "updated": {}}


class FakeSaathi:
    def __init__(self):
        self.calls = 0
        self.data = summary()
        self.error: saathi.SaathiError | None = None
        self.last_error = None

    def fetch(self, force=False):
        self.calls += 1
        if self.error:
            raise self.error
        return self.data

    def settings(self):
        return {"url": saathi.DEFAULT_URL, "email": "student@students.au.edu.pk", "token_set": True,
                "configured": True, "account": None, "error": None}


@pytest.fixture(scope="module")
def core(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(stt, "load", lambda *a: None)
        mp.setattr(stt, "is_loaded", lambda: True)
        mp.setattr(weather, "get_weather", lambda: {"temp": 8.0, "code": 0, "desc": "Clear",
                                                    "cached": False, "age_min": 0.0})
        mp.setattr(weather, "saved_path", weather.saved_path)
        cfg = load_config()
        voice = silent_voice(cfg["speak"])
        voice.player = lambda *a: True
        cfg["idle"].update(moments=False, after_speech_s=0, answer_s=1)
        cfg["saathi"].update(transform_s=0.3, page_s=0.4, moment_min_s=600, moment_max_s=601)
        c = Core(cfg, sim=True, db_path=tmp_path_factory.mktemp("db") / "dost.db", voice=voice)
        c.saathi = FakeSaathi()
        c.start()
        assert wait_for(lambda: c.link.last_reading and c.link.proto >= 3)
        yield c
        c.stop()


@pytest.fixture
def dost(core):
    """Starts as Dost, with a working Saathi website."""
    if core.mode != "dost":
        core.transform("dost")
    core.saathi.error, core.saathi.data = None, summary()
    with core._lock:
        core._after_transform = None
        core._pages = []
    yield core


def say(core, text):
    return core.handle_text(text)


def test_study_mode_on_transforms_with_an_animation(dost):
    r = say(dost, "study mode on")
    assert r["face"] == "transform" and r["rule"] == "transform_saathi" and dost.mode == "saathi"
    assert dost.sim.face == "transform" and dost.sim.buzz == "alert"
    # then Saathi says hello with his glasses on, and rests studying
    assert wait_for(lambda: dost.state()["rule"] == "saathi_online")
    assert dost.state()["face"] == "saathi_smug" and dost.state()["mode"] == "saathi"
    assert wait_for(lambda: dost.state()["face"] == "saathi" and dost.sim.face == "saathi", 4)


def test_already_saathi(dost):
    say(dost, "transform to saathi")
    assert say(dost, "saathi mode")["rule"] == "saathi_already"


def test_deadlines_with_sarcasm_and_pages(dost):
    say(dost, "study mode on")
    r = say(dost, "what are my deadlines")
    assert r["command"] == "deadlines" and r["rule"] == "saathi_deadlines_many"
    assert r["face"] == "saathi" and "8 deadlines" in r["say"]          # told calmly
    assert r["text"].startswith("1/8 ") and dost.sim.text == r["text"]
    # the pages turn by themselves...
    assert wait_for(lambda: dost.sim.text.startswith("2/8 "), 2)
    # ...and with "next" and "back"
    page = say(dost, "next")
    assert page["command"] == "page" and page["text"].startswith("3/8 ")
    assert say(dost, "back")["text"].startswith("2/8 ")


def test_attendance_danger_zone(dost):
    say(dost, "study mode on")
    r = say(dost, "am I in the danger zone")
    assert r["rule"] == "saathi_attendance_short" and "Danger zone" in r["say"]


def test_saathi_wont_do_dost_things(dost):
    say(dost, "study mode on")
    for text, thing in [("tell me a joke", "joke"), ("what's the weather", "weather"),
                        ("play blinding lights", "music"), ("be happy", "faces")]:
        r = say(dost, text)
        assert r["rule"] == "dost_only" and r["face"] == "saathi_smug", text
        assert thing in r["say"].lower(), (text, r["say"])
    assert dost.music_playing is False


def test_saathi_still_greets_counts_and_tells_the_time(dost):
    say(dost, "study mode on")
    assert say(dost, "hello")["rule"] == "saathi_greeting"
    r = say(dost, "what is 12 times 7")
    assert r["rule"] == "math_ok" and r["face"] == "saathi" and r["text"] == "12 x 7 = 84"
    t = say(dost, "what time is it")
    assert t["rule"] == "time" and t["text"].endswith(("AM", "PM"))


def test_dost_doesnt_know_saathi_things(dost):
    before = dost.saathi.calls
    for text in ["what are my deadlines", "what's my gpa", "how is my attendance", "what should I study"]:
        r = say(dost, text)
        assert r["rule"] == "saathi_only" and r["face"] == "confused", text
        assert "study mode on" in r["say"].lower()
    assert dost.saathi.calls == before          # Dost never asks the website
    assert say(dost, "what time is it")["rule"] == "time"


def test_back_to_dost(dost):
    say(dost, "study mode on")
    r = say(dost, "transform to dost")
    assert r["rule"] == "transform_dost" and dost.mode == "dost"
    assert wait_for(lambda: dost.state()["rule"] == "dost_online")
    assert say(dost, "tell me a joke")["rule"] == "joke"


def test_saathi_not_set_up_or_offline(dost):
    say(dost, "study mode on")
    dost.saathi.error = saathi.SaathiError("not_setup", "Saathi isn't set up.")
    r = say(dost, "any deadlines?")
    assert r["rule"] == "saathi_not_setup" and r["text"] == "Set up Saathi first"
    dost.saathi.error = saathi.SaathiError("network", "I can't reach Saathi.")
    assert say(dost, "what's my gpa")["rule"] == "saathi_network"
    assert any(p["code"] == "saathi" for p in dost.state()["problems"])
    dost.saathi.error = None
    say(dost, "what's my gpa")
    assert not any(p["code"] == "saathi" for p in dost.state()["problems"])


def test_older_firmware_gets_the_nearest_face(dost):
    say(dost, "study mode on")
    with dost._lock:
        dost.link.proto = 2
        dost._show(force=True)
    try:
        assert wait_for(lambda: dost.sim.face in ("thinking", "neutral", "smug"))
    finally:
        with dost._lock:
            dost.link.proto = 3


def test_api_settings_and_mode(dost, tmp_path):
    core = dost
    real = saathi.Saathi(tmp_path / "saathi.json")
    fake, core.saathi = core.saathi, real
    try:
        api = TestClient(create_app(core), base_url=URL)
        assert api.get("/saathi").json()["configured"] is False
        bad = api.put("/saathi", json={"email": "nope"})
        assert bad.status_code == 422 and "email" in bad.json()["detail"]
        ok = api.put("/saathi", json={"email": "student@students.au.edu.pk", "token": "abcdefgh12345678"})
        assert ok.json()["configured"] is True and "abcdefgh" not in ok.text
        assert api.delete("/saathi/token").json()["token_set"] is False
        assert api.post("/saathi/check").status_code == 400
        r = api.post("/mode", json={"mode": "saathi"}).json()
        assert r["rule"] == "transform_saathi" and core.mode == "saathi"
        assert api.post("/mode", json={"mode": "dost"}).json()["rule"] == "transform_dost"
        assert api.post("/mode", json={"mode": "nerd"}).status_code == 422
    finally:
        core.saathi = fake


def test_saathi_moments_change_and_never_repeat():
    t = [0.0]
    d = idle.IdleDirector(rng=random.Random(1), clock=lambda: t[0])
    seen = []
    for _ in range(40):
        t[0] += 30
        got = d.next_saathi((8, 20), [0, 70, 90])
        if got:
            seen.append(got[0].face)
    assert set(seen) == set(idle.SAATHI_MOMENTS)
    assert all(a != b for a, b in zip(seen, seen[1:]))
