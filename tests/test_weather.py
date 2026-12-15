"""Weather lookup: the saved answer, its age, and no internet. Never uses the network."""

import datetime as dt
import json

import pytest
import requests

from app import fusion, weather


class Reply:
    def __init__(self, body, error=None):
        self.body, self.error = body, error

    def raise_for_status(self):
        if self.error:
            raise self.error

    def json(self):
        return self.body


GOOD = {"current": {"temperature_2m": 18.4, "weather_code": 61}}


@pytest.fixture
def saved(tmp_path, monkeypatch):
    path = tmp_path / "data" / "weather.json"
    monkeypatch.setattr(weather, "saved_path", path)
    return path


def online(monkeypatch, reply, calls=None):
    def get(url, **kw):
        if calls is not None:
            calls.append((url, kw))
        return reply
    monkeypatch.setattr(requests, "get", get)


def offline(monkeypatch, error=None):
    def get(url, **kw):
        raise error or requests.ConnectionError("no internet")
    monkeypatch.setattr(requests, "get", get)


def save(path, minutes_ago, **changes):
    time = dt.datetime.now() - dt.timedelta(minutes=minutes_ago)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"temp": 12.0, "code": 0, "desc": "Clear",
                                "time": time.isoformat(timespec="seconds"), **changes}))


def test_fresh_answer(saved, monkeypatch):
    online(monkeypatch, Reply(GOOD))
    w = weather.get_weather()
    assert set(w) == {"temp", "code", "desc", "time", "cached", "age_min"}
    assert (w["temp"], w["code"], w["desc"]) == (18.4, 61, "Light rain")
    assert w["cached"] is False and w["age_min"] == 0


def test_asks_for_islamabad_with_3_s_timeout(saved, monkeypatch):
    calls = []
    online(monkeypatch, Reply(GOOD), calls)
    weather.get_weather()
    (url, kw), = calls
    assert "open-meteo.com" in url
    assert (kw["params"]["latitude"], kw["params"]["longitude"]) == (33.68, 73.05)
    assert kw["timeout"] == 3


def test_fresh_answer_is_saved_and_used_offline(saved, monkeypatch):
    online(monkeypatch, Reply(GOOD))
    fresh = weather.get_weather()
    offline(monkeypatch)
    w = weather.get_weather()
    assert w["cached"] is True
    assert (w["temp"], w["code"], w["desc"], w["time"]) == (
        fresh["temp"], fresh["code"], fresh["desc"], fresh["time"])


@pytest.mark.parametrize("error", [
    requests.ConnectionError("no internet"), requests.Timeout("too slow")])
def test_offline_gives_saved_answer_with_age(saved, monkeypatch, error):
    save(saved, 90)
    offline(monkeypatch, error)
    w = weather.get_weather()
    assert w["cached"] is True and w["temp"] == 12.0
    assert w["age_min"] == pytest.approx(90, abs=0.2)


@pytest.mark.parametrize("reply", [
    Reply({}, requests.HTTPError("502")), Reply({"error": True}), Reply({"current": {}})])
def test_bad_reply_gives_saved_answer_and_keeps_it(saved, monkeypatch, reply):
    save(saved, 5)
    before = saved.read_text()
    online(monkeypatch, reply)
    assert weather.get_weather()["cached"] is True
    assert saved.read_text() == before


def test_offline_without_saved_answer_raises(saved, monkeypatch):
    offline(monkeypatch)
    with pytest.raises(RuntimeError):
        weather.get_weather()


@pytest.mark.parametrize("text", ["", "not json", "{}", "[]"])
def test_broken_saved_file_counts_as_none(saved, monkeypatch, text):
    saved.parent.mkdir(parents=True)
    saved.write_text(text)
    offline(monkeypatch)
    with pytest.raises(RuntimeError):
        weather.get_weather()


def test_unknown_weather_code_still_has_words(saved, monkeypatch):
    online(monkeypatch, Reply({"current": {"temperature_2m": 1, "weather_code": 42}}))
    assert weather.get_weather()["desc"]


def test_dost_says_how_old_the_saved_answer_is(saved, monkeypatch, cfg):
    save(saved, 90)
    offline(monkeypatch)
    d = fusion.decide("weather", 1.0, None, None, cfg, weather=weather.get_weather())
    assert "from 90 minutes ago" in d.say
