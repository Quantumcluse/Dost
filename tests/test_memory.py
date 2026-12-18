"""What Dost remembers about you: the sentences, the dates, and the program using them."""

import datetime as dt

import pytest

from app import memory
from app.companion import Layer
from app.db import Database
from tests.test_live import core, make, mp, wait_for  # noqa: F401 - fixtures

TODAY = dt.date(2026, 12, 18)       # a Friday


@pytest.mark.parametrize("text, kind, key, value", [
    ("My name is hadi.", "remember", "name", "Hadi"),
    ("call me Hadi", "remember", "name", "Hadi"),
    ("my favourite song is Blinding Lights", "remember", "favourite:song", "Blinding Lights"),
    ("My favorite color is blue", "remember", "favourite:colour", "blue"),
    ("my dog's name is bruno", "remember", "pet:dog", "Bruno"),
    ("I love biryani", "remember", "like", "biryani"),
    ("i live in islamabad", "remember", "city", "Islamabad"),
    ("what is my name", "recall", "name", ""),
    ("what's my favourite colour?", "recall", "favourite:colour", ""),
    ("when is my birthday", "recall", "birthday", ""),
    ("what do you know about me", "about_me", "", ""),
    ("forget my favourite colour", "forget", "favourite:colour", ""),
    ("forget everything about me", "forget_all", "", ""),
    ("forget my exam", "forget", "event:exam", ""),
])
def test_what_is_told_and_asked(text, kind, key, value):
    said = memory.parse(text, TODAY)
    assert (said.kind, said.key, said.value) == (kind, key, value)


@pytest.mark.parametrize("text", [
    "I love you", "I like this song", "my room is hot", "what is 12 times 7", "set a timer for 10 minutes",
    "play my favourite song", "tell me a joke", "i am tired", "how is the weather", "forget it",
])
def test_other_sentences_are_not_about_you(text):
    assert memory.parse(text, TODAY) is None


@pytest.mark.parametrize("text, label, day", [
    ("my maths exam is on 25 December", "maths exam", dt.date(2026, 12, 25)),
    ("count down to my trip to Lahore on 3 January", "trip to Lahore", dt.date(2027, 1, 3)),
    ("my interview is next friday", "interview", dt.date(2026, 12, 25)),
    ("my exam is in two weeks", "exam", dt.date(2027, 1, 1)),
    ("the match is tomorrow", "match", dt.date(2026, 12, 19)),
])
def test_dates_to_count_down_to(text, label, day):
    said = memory.parse(text, TODAY)
    assert (said.kind, said.value, said.day) == ("event", label, day)


@pytest.mark.parametrize("words, day, year_said", [
    ("12th March", dt.date(2027, 3, 12), False),
    ("March 12", dt.date(2027, 3, 12), False),
    ("25/12", dt.date(2026, 12, 25), False),
    ("5/11/2001", dt.date(2001, 11, 5), True),
    ("2027-01-05", dt.date(2027, 1, 5), True),
    ("today", TODAY, False),
    ("in a month", dt.date(2027, 1, 18), False),
    ("29 February", dt.date(2028, 2, 29), False),
])
def test_dates(words, day, year_said):
    assert memory.parse_date(words, TODAY) == (day, year_said)


def test_impossible_dates_are_not_dates():
    assert memory.parse_date("31 February 2027", TODAY) is None
    assert memory.parse_date("someday", TODAY) is None


def test_what_comes_up_soon(tmp_path):
    m = memory.Memory(Database(tmp_path / "d.db"))
    m.add_event("exam", dt.date(2027, 2, 1))              # 45 days: not yet shown
    assert m.soon(TODAY) is None
    m.remember("birthday", "12-21")                         # 3 days
    assert m.soon(TODAY)["kind"] == "birthday" and m.soon(TODAY)["days"] == 3
    m.add_event("trip", dt.date(2026, 12, 20))
    assert m.soon(TODAY)["label"] == "trip"
    m.add_event("trip", dt.date(2026, 12, 30))              # the same name replaces it
    assert [d["label"] for d in m.upcoming(TODAY)] == ["Your birthday", "trip", "exam"]
    assert m.forget("event:trip") and m.find_event("trip") is None


def test_likes_and_forgetting(tmp_path):
    m = memory.Memory(Database(tmp_path / "d.db"))
    for thing in ("biryani", "cricket", "Biryani"):
        m.remember("like", thing)
    assert m.likes == ["cricket", "Biryani"]
    m.forget_like("cricket")
    m.remember("name", "Hadi")
    assert "Your name is Hadi." in m.summary() and "You like Biryani." in m.summary()
    m.forget_all()
    assert m.everything(TODAY) == {"facts": [], "likes": [], "dates": []}


def test_dost_remembers_and_uses_it(core):  # noqa: F811
    r = core.handle_text("my name is hadi")
    assert r["say"] == "Nice to meet you, Hadi. I'll remember that."
    assert core.handle_text("hello")["text"] == "Hi Hadi!"
    assert "Hadi" in core.handle_text("hi there")["say"]

    core.handle_text("my favourite song is Blinding Lights")
    assert core.handle_text("what's my favourite song")["say"] == "Your favourite song is Blinding Lights."
    played = []
    core.spotify.handle = lambda action: played.append(action) or {"ok": False, "code": "not_found",
                                                                       "message": "x", "action": "play", "track": None}
    core.handle_text("play my favourite song")
    assert played == ["play:Blinding Lights"]

    r = core.handle_text("my exam is in 3 days")
    assert r["rule"] == "countdown_set" and r["text"] == "Exam in 3 days"
    assert core.state()["soon"]["label"] == "exam"
    assert "in 3 days" in core.handle_text("how many days until my exam")["say"]
    assert core.handle_text("forget my exam")["say"] == "Okay, I've forgotten your exam."
    assert core.state()["soon"] is None
    assert core.handle_text("when is my birthday")["rule"] == "recall_unknown"


def test_favourite_song_not_known_yet(core):  # noqa: F811
    r = core.handle_text("play my favourite song")
    assert r["face"] == "confused" and "favourite song" in r["say"]


def test_the_day_itself_is_wished_once(core, monkeypatch):  # noqa: F811
    today = dt.date.today()
    core.memory.remember("birthday", f"{today.month:02d}-{today.day:02d}")
    monkeypatch.setattr(core.presence, "idle", lambda: 5.0)
    core.cfg["presence"].update(quiet_from=0, quiet_to=0)       # never quiet
    core._days_checked = 0
    core._check_days()
    assert core.last_decision.rule == "happy_birthday"
    core.companion.release(*list(Layer)[1:])
    core._days_checked = 0
    core._check_days()
    assert core.last_decision.rule != "happy_birthday"


def test_rain_starting_is_said_once(core, monkeypatch):  # noqa: F811
    from app import weather
    looks = iter([{"temp": 20.0, "code": 3, "desc": "Overcast", "time": "t", "cached": False, "age_min": 0},
                  {"temp": 16.0, "code": 63, "desc": "Rain", "time": "t", "cached": False, "age_min": 0},
                  {"temp": 15.0, "code": 65, "desc": "Heavy rain", "time": "t", "cached": False, "age_min": 0}])
    monkeypatch.setattr(weather, "get_weather", lambda: next(looks))
    rules = []
    for _ in range(3):
        core._outside_at = -1e9
        core._watch_weather()
        rules.append(core.last_decision.rule)
    assert core.state()["outside"]["code"] == 65
    assert rules.count("rain_started") >= 1 and rules[0] != "rain_started"
    said = [r for r in core.db.recent_interactions(10) if r["rule"] == "rain_started"]
    assert len(said) == 1
