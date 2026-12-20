"""The focus companion: sessions are kept, the totals are said and shown, and he dozes once."""

import datetime as dt
import time

from app import timers
from app.core import Layer, focus_words
from tests.test_live import core, mp  # noqa: F401 - the fixtures


def _started_ago(core, total_s, ago_s):  # noqa: F811
    """A focus session of total_s that started ago_s seconds ago."""
    with core._lock:
        core.timer = timers.Timer("focus", total_s, time.time() - ago_s + total_s)
        core._dozed = False


def test_a_stopped_session_is_kept_with_the_time_focused(core):  # noqa: F811
    _started_ago(core, 25 * 60, 10 * 60)
    core.handle_text("stop the timer")
    f = core.focus()
    assert abs(f["today_s"] - 600) <= 2 and f["days"][-1]["sessions"] == 1 and f["days"][-1]["finished"] == 0
    assert len(f["days"]) == 7 and f["week_s"] == f["today_s"]


def test_a_very_short_one_is_not_kept_and_a_timer_never(core):  # noqa: F811
    _started_ago(core, 25 * 60, 20)
    core.set_timer(0)
    core.handle_text("set a timer for 5 minutes")
    core.set_timer(0)
    assert core.focus()["today_s"] == 0


def test_a_finished_session_says_the_totals(core, monkeypatch):  # noqa: F811
    said = []
    own = core._own_words
    monkeypatch.setattr(core, "_own_words", lambda d, *a, **k: (said.append(d), own(d, *a, **k)))
    # At noon both sessions fall on today; just after midnight the earlier one would be yesterday's.
    noon = dt.datetime.combine(dt.date.today(), dt.time(12)).timestamp()
    monkeypatch.setattr(time, "time", lambda: noon)
    core.db.add_focus(time.time() - 7200, time.time() - 5400, 1800, 1800, True)   # earlier today
    _started_ago(core, 1500, 1500)                                                # just finished
    core._check_timer()
    assert [d.rule for d in said] == ["focus_done"]
    assert "{" not in said[0].say
    assert "55 minutes of focus today" in said[0].reason
    day = core.focus()["days"][-1]
    assert day["sessions"] == 2 and day["finished"] == 2


def test_he_dozes_once_in_a_long_session(core):  # noqa: F811
    _started_ago(core, 50 * 60, 20 * 60)          # 40 %: not yet
    core._check_doze()
    assert not core._dozed
    _started_ago(core, 50 * 60, 31 * 60)          # 62 %
    core._check_doze()
    assert core._dozed and core.companion.current().layer == Layer.IDLE
    assert core.companion.current().look.face == "sleepy"
    assert core.companion.current().look.text.startswith("Focus ")
    core.companion.release(Layer.IDLE)
    core._check_doze()
    assert core.companion.current().layer != Layer.IDLE          # only once


def test_no_doze_in_a_short_session(core):  # noqa: F811
    _started_ago(core, 25 * 60, 20 * 60)
    core._check_doze()
    assert not core._dozed


def test_focus_words():
    assert focus_words(0) == "no time"
    assert focus_words(1) == "a minute"
    assert focus_words(55) == "55 minutes"
    assert focus_words(60) == "an hour"
    assert focus_words(125) == "2 hours and 5 minutes"


def test_the_route(core):  # noqa: F811
    from fastapi.testclient import TestClient

    from api.server import create_app
    core.db.add_focus(time.time() - 3000, time.time() - 1500, 1500, 1500, True)
    r = TestClient(create_app(core), base_url="http://127.0.0.1:8000").get("/focus")
    assert r.status_code == 200
    body = r.json()
    assert body["today_s"] == 1500 and body["week_s"] == 1500 and len(body["days"]) == 7
    assert set(body["days"][-1]) == {"day", "seconds", "sessions", "finished"}
