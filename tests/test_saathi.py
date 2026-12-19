"""Saathi: the words that switch personality, the connection to the site (with a fake one), and
what Saathi says for each topic."""

import datetime as dt
import json

import pytest
import requests

from app import saathi as s

NOW = dt.datetime(2026, 12, 19, 12, 0)


def ms(t: dt.datetime) -> int:
    return int(t.timestamp() * 1000)


def later(**kw) -> int:
    return ms(NOW + dt.timedelta(**kw))


# ----- words -----

@pytest.mark.parametrize("text, to", [
    ("transform to saathi", "saathi"), ("Transform into Sathi!", "saathi"), ("study mode on", "saathi"),
    ("study mode", "saathi"), ("saathi mode", "saathi"), ("switch to saathi please", "saathi"),
    ("become saathi", "saathi"), ("nerd mode", "saathi"),
    ("transform to dost", "dost"), ("study mode off", "dost"), ("back to dost", "dost"),
    ("exit study mode", "dost"), ("switch to Dost", "dost"), ("dost mode", "dost"),
    ("what's the weather", None), ("start a focus session", None), ("hi dost", None),
])
def test_transform_words(text, to):
    assert s.transform_to(text) == to


@pytest.mark.parametrize("text, t", [
    ("what are my deadlines", "deadlines"), ("anything due this week?", "deadlines"),
    ("do I have any assignments", "deadlines"), ("any quizzes coming up", "deadlines"),
    ("what's my attendance", "attendance"), ("am I in the danger zone", "attendance"),
    ("how many classes can I miss", "attendance"),
    ("what is my gpa", "grades"), ("tell me my CGPA", "grades"), ("how am I doing", "grades"),
    ("what should I study", "study"), ("what's my study plan", "study"), ("show my timetable", "study"),
    ("tell me a joke", None), ("play some music", None), ("hello", None),
])
def test_topic_words(text, t):
    assert s.topic(text) == t


def test_page_words():
    assert s.page_word("next") == 1 and s.page_word("More.") == 1 and s.page_word("next page") == 1
    assert s.page_word("previous") == -1 and s.page_word("go back") == -1
    assert s.page_word("next song") == 0 and s.page_word("play next") == 0


# ----- the site, faked -----

class FakeResponse:
    def __init__(self, status: int, body):
        self.status_code, self._body = status, body

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class FakeSession:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def get(self, url, params=None, timeout=None, headers=None):
        self.calls.append({"url": url, "params": params, "headers": headers})
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a


SUMMARY = {"account": {"email": "student@students.au.edu.pk", "name": "A Student"}, "now": ms(NOW),
           "deadlines": [], "attendance": [], "grades": {}, "study": {}, "updated": {}}


def make(tmp_path, *answers, clock=None):
    t = [0.0]
    sa = s.Saathi(tmp_path / "saathi.json", session=FakeSession(*answers), clock=clock or (lambda: t[0]))
    return sa, t


def test_not_set_up(tmp_path):
    sa, _ = make(tmp_path)
    assert not sa.configured
    with pytest.raises(s.SaathiError) as e:
        sa.fetch()
    assert e.value.code == "not_setup"


def test_settings_are_saved_and_the_token_is_never_shown(tmp_path):
    sa, _ = make(tmp_path)
    out = sa.configure(email=" Student@Students.AU.edu.pk ", token="abcdefgh12345678")
    assert out == {"url": s.DEFAULT_URL, "email": "student@students.au.edu.pk", "token_set": True,
                   "configured": True, "account": None, "error": None}
    assert "abcdefgh12345678" not in json.dumps(out)
    again = s.Saathi(tmp_path / "saathi.json")
    assert again.configured and again.email == "student@students.au.edu.pk"
    assert again.forget()["token_set"] is False


@pytest.mark.parametrize("kw, why", [
    ({"email": "not an email"}, "email"), ({"token": "short"}, "sync token"),
    ({"token": "has a space in it"}, "sync token"), ({"url": "http://example.com"}, "https"),
])
def test_bad_settings(tmp_path, kw, why):
    sa, _ = make(tmp_path)
    with pytest.raises(ValueError, match=why):
        sa.configure(**kw)


def test_urls():
    assert s.clean_url("saathi-au.vercel.app/") == "https://saathi-au.vercel.app"
    assert s.clean_url("http://localhost:3000") == "http://localhost:3000"
    assert s.clean_url("") == s.DEFAULT_URL


def test_fetch_sends_the_token_and_account_and_keeps_the_answer(tmp_path):
    sa, t = make(tmp_path, FakeResponse(200, SUMMARY), FakeResponse(200, SUMMARY))
    sa.configure(email="student@students.au.edu.pk", token="abcdefgh12345678")
    assert sa.fetch()["account"]["name"] == "A Student"
    call = sa.http.calls[0]
    assert call["url"] == f"{s.DEFAULT_URL}/api/dost"
    assert call["headers"] == {"Authorization": "Bearer abcdefgh12345678"}
    assert call["params"] == {"email": "student@students.au.edu.pk"}
    assert sa.settings()["account"] == {"email": "student@students.au.edu.pk", "name": "A Student"}
    sa.fetch()
    assert len(sa.http.calls) == 1             # used again
    t[0] += s.FRESH_S + 1
    sa.fetch()
    assert len(sa.http.calls) == 2             # asked again


@pytest.mark.parametrize("answer, code", [
    (FakeResponse(401, {"error": "Invalid sync token"}), "auth"),
    (FakeResponse(403, {"error": "different account"}), "wrong_account"),
    (FakeResponse(404, None), "server"),
    (FakeResponse(500, {"error": "boom"}), "server"),
    (FakeResponse(200, ValueError("not json")), "server"),
    (requests.ConnectionError("down"), "network"),
])
def test_fetch_problems(tmp_path, answer, code):
    sa, _ = make(tmp_path, answer)
    sa.configure(email="student@students.au.edu.pk", token="abcdefgh12345678")
    with pytest.raises(s.SaathiError) as e:
        sa.fetch()
    assert e.value.code == code
    assert sa.settings()["error"] == e.value.message


def test_offline_gives_the_last_answer(tmp_path):
    sa, t = make(tmp_path, FakeResponse(200, SUMMARY), requests.Timeout("slow"))
    sa.configure(email="student@students.au.edu.pk", token="abcdefgh12345678")
    sa.fetch()
    t[0] += s.FRESH_S + 1
    got = sa.fetch()
    assert got["stale"] is True and got["account"]["name"] == "A Student"


# ----- what Saathi says -----

def test_course_names():
    assert s.short_course("CS-301 Operating Systems (BSCS-5A)") == "CS301"
    assert s.short_course("Database Systems") == "DS"
    assert s.short_course("Parallel and Distributed Computing Lab") == "PDCL"
    assert s.said_course("F-26-BS - 7B | Pakistan Studies") == "Pakistan Studies"
    assert s.short_course("F-26-BS - 7B | Pakistan Studies") == "PS"


def test_times():
    assert s.when_short(later(hours=4), NOW) == "4pm"
    assert s.when_short(later(days=1), NOW) == "tmrw"
    assert s.when_short(later(days=3), NOW) == (NOW + dt.timedelta(days=3)).strftime("%a")
    assert s.when_short(later(hours=-1), NOW) == "late"
    assert s.when_said(later(days=1), NOW) == "due tomorrow at 12 p m"


def deadline(kind="quiz", course="Database Systems", **when):
    return {"course": course, "title": "x", "kind": kind, "dueAt": later(**when), "overdue": False,
            "state": "pending"}


def test_every_page_fits_the_screen():
    data = {**SUMMARY, "deadlines": [deadline("assignment", "Parallel and Distributed Computing Lab",
                                              days=d) for d in range(1, 13)]}
    r = s.deadlines_reply(data, NOW)
    assert len(r.pages) == 12 and r.pages[0].startswith("1/12 ")
    assert all(len(p) <= s.SCREEN for p in r.pages)


@pytest.mark.parametrize("n, rule, face", [
    (0, "saathi_deadlines_none", "saathi_smug"),
    (1, "saathi_deadlines_few", "saathi_smug"),
    (4, "saathi_deadlines_some", "saathi_think"),
    (8, "saathi_deadlines_many", "saathi_shock"),
])
def test_the_more_deadlines_the_more_sarcasm(n, rule, face):
    r = s.deadlines_reply({**SUMMARY, "deadlines": [deadline(days=d + 1) for d in range(n)]}, NOW)
    assert (r.rule, r.face) == (rule, face)
    if n > 3:
        assert f"{n - 3} more on my screen" in r.say


def test_late_deadlines_come_first():
    r = s.deadlines_reply({**SUMMARY, "deadlines": [deadline(days=2), deadline("exam", hours=-30)]}, NOW)
    assert r.rule == "saathi_deadlines_late" and "already late" in r.say
    assert r.pages[0].endswith("late")


def course(title, pct, status, can=None, must=None, advice="advice."):
    return {"code": title[:3], "title": title, "percent": pct, "attended": None, "held": None,
            "status": status, "canMiss": can, "mustAttend": must, "advice": advice}


def test_attendance_danger_zone():
    data = {**SUMMARY, "attendance": [course("Database Systems", 70, "short", must=4,
                                             advice="Attend the next 4 classes."),
                                      course("Operating Systems", 81, "risk", can=1),
                                      course("Calculus", 95, "safe", can=6)]}
    r = s.attendance_reply(data)
    assert r.rule == "saathi_attendance_short" and r.face == "saathi_shock"
    assert "Danger zone" in r.say and "Database Systems" in r.say and "Operating Systems" in r.say
    assert r.pages == ["1/3 DS 70% +4", "2/3 OS 81% 1 left", "3/3 Calc 95% ok"]


def test_attendance_safe_and_one_course():
    data = {**SUMMARY, "attendance": [course("Database Systems", 90, "safe", can=5),
                                      course("Calculus", 95, "safe", can=6)]}
    assert s.attendance_reply(data).rule == "saathi_attendance_safe"
    one = s.attendance_reply(data, "what's my attendance in calculus")
    assert one.rule == "saathi_attendance_one" and one.say.startswith("Calculus: 95 percent")


def test_grades():
    data = {**SUMMARY, "grades": {"cgpa": 2.4, "lastSgpa": 2.6, "lastChange": 0.3,
                                  "current": [{"code": "DB", "title": "Database Systems", "percent": 55,
                                               "grade": "C"},
                                              {"code": "X", "title": "Lab", "percent": 0, "grade": None}]}}
    r = s.grades_reply(data)
    assert r.face == "saathi_shock" and "2.40" in r.say and "Database Systems is your weakest" in r.say
    assert r.pages == ["1/3 CGPA 2.40", "2/3 SGPA 2.60 (+0.30)", "3/3 Low: DS 55%"]


def test_study_plan():
    data = {**SUMMARY, "study": {
        "blocks": [{"course": "Database Systems", "start": later(days=1, hours=5), "end": later(days=1, hours=6),
                    "reason": "r"}],
        "priorities": [{"code": "DB", "title": "Database Systems", "hours": 3, "reasons": ["55% so far"],
                        "next": None},
                       {"code": "OS", "title": "Operating Systems", "hours": 2, "reasons": [], "next": None}]}}
    r = s.study_reply(data, NOW)
    assert r.rule == "saathi_study" and "Next on your timetable: Database Systems, tomorrow" in r.say
    assert r.pages[0] == "1/3 DS tmrw 5pm"


def test_nothing_synced_and_old_data():
    empty = s.reply_for("grades", SUMMARY)
    assert empty.rule == "saathi_grades_none"
    old = {**SUMMARY, "updated": {"deadlines": ms(NOW - dt.timedelta(days=5))}}
    assert "last synced this 5 days ago" in s.deadlines_reply(old, NOW).say
    assert "last thing it told me" in s.deadlines_reply({**SUMMARY, "stale": True}, NOW).say
