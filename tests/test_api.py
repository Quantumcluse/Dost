"""Every API endpoint against the fake Dost. Speech-to-text, weather and speaking are
replaced, so no microphone, internet, speakers or USB port is used."""

import time
import wave
from io import BytesIO

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from app import speak, stt, weather
from app.main import Core, load_config

WEATHER = {"temp": 8.0, "code": 0, "desc": "Clear", "time": "2026-12-15T12:00:00",
           "cached": False, "age_min": 0.0}


def wait_for(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def wav(volume=0.2) -> bytes:
    sound = volume * np.sin(2 * np.pi * 300 * np.arange(16000) / 16000)
    out = BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((sound * 32767).astype("<i2").tobytes())
    return out.getvalue()


@pytest.fixture(scope="module")
def core(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(stt, "load", lambda *a: None)
        mp.setattr(stt, "is_loaded", lambda: True)
        mp.setattr(speak, "speak", lambda text: None)
        mp.setattr(weather, "get_weather", lambda: dict(WEATHER))
        mp.setattr(weather, "saved_path", weather.saved_path)   # put back afterwards
        c = Core(load_config(), sim=True, db_path=tmp_path_factory.mktemp("db") / "dost.db")
        c.start()
        assert wait_for(lambda: c.link.last_reading)
        yield c
        c.stop()


@pytest.fixture
def api(core, monkeypatch):
    monkeypatch.setattr(stt, "transcribe", lambda audio: "what is 12 times 7")
    return TestClient(create_app(core))


@pytest.fixture
def unplugged(core):
    core.sim.unplug()
    assert wait_for(lambda: not core.link.connected)
    yield
    core.sim.replug()
    assert wait_for(lambda: core.link.connected)


def test_only_the_planned_endpoints(api):
    assert set(api.get("/openapi.json").json()["paths"]) == {
        "/health", "/infer/text", "/infer/audio", "/decision", "/history", "/state", "/listen"}
    assert api.get("/docs").status_code == 200


def test_health(api):
    d = api.get("/health").json()
    assert (d["status"], d["connected"], d["simulator"]) == ("ok", True, True)


def test_health_unplugged(api, unplugged):
    d = api.get("/health").json()
    assert (d["status"], d["connected"]) == ("degraded", False)


@pytest.mark.parametrize("text, command, face", [
    ("what is 12 times 7", "math", "happy"),
    ("five divided by zero", "math", "confused"),
    ("what's the weather", "weather", "happy"),
    ("be sad", "emotion", "sad"),
])
def test_infer_text(api, core, text, command, face):
    d = api.post("/infer/text", json={"text": text}).json()
    assert (d["heard"], d["command"], d["face"], d["error"]) == (text, command, face, None)
    assert 0 <= d["confidence"] <= 1 and d["response_ms"] >= 0
    assert core.sim.face == face        # Dost really shows it


def test_infer_text_answer(api):
    assert api.post("/infer/text", json={"text": "what is 12 times 7"}).json()["answer"] == "12 x 7 = 84"


@pytest.mark.parametrize("body", [{}, {"text": ""}, {"text": "   "}, {"text": 5}, {"text": "a" * 501}])
def test_infer_text_bad_request(api, body):
    assert api.post("/infer/text", json=body).status_code == 422


def test_infer_text_unplugged(api, unplugged):
    r = api.post("/infer/text", json={"text": "be happy"})
    assert r.status_code == 200
    assert r.json()["error"] == "Dost not connected" and r.json()["response_ms"] is None


def test_infer_audio(api):
    d = api.post("/infer/audio", files={"file": ("a.wav", wav(), "audio/wav")}).json()
    assert (d["heard"], d["command"], d["answer"]) == ("what is 12 times 7", "math", "12 x 7 = 84")


def test_infer_audio_silent(api, monkeypatch):
    monkeypatch.setattr(stt, "transcribe", lambda audio: "")
    r = api.post("/infer/audio", files={"file": ("a.wav", wav(0), "audio/wav")})
    assert r.status_code == 200
    d = r.json()
    assert (d["heard"], d["say"], d["rule"]) == ("", "I didn't hear anything", "nothing_heard")


def test_infer_audio_not_a_wav(api):
    r = api.post("/infer/audio", files={"file": ("a.wav", b"hello", "audio/wav")})
    assert r.status_code == 400
    assert api.post("/infer/audio").status_code == 422


def test_infer_audio_speech_model_broken(api, monkeypatch):
    def broken(audio):
        raise RuntimeError("no model")
    monkeypatch.setattr(stt, "transcribe", broken)
    r = api.post("/infer/audio", files={"file": ("a.wav", wav(), "audio/wav")})
    assert r.status_code == 503


def test_decision_only(api, core):
    before = core.db.recent_interactions(1)
    d = api.post("/decision", json={"command": "emotion", "answer": "happy",
                                    "reading": {"temp": 24, "hum": 40, "light": 200}}).json()
    assert (d["face"], d["rule"]) == ("sleepy", "emotion_dark")
    assert core.db.recent_interactions(1) == before     # nothing sent or logged


def test_decision_weather(api):
    body = {"command": "weather", "reading": {"temp": 24, "hum": 40, "light": 2000},
            "weather": {"temp": 10, "code": 61, "desc": "Light rain"}}
    assert api.post("/decision", json=body).json()["face"] == "sad"
    del body["weather"]                                 # looked up when not given
    assert api.post("/decision", json=body).json()["text"] == "Clear 8°C"


@pytest.mark.parametrize("body", [
    {"command": "dance", "reading": {}},
    {"command": "math"},
    {"command": "math", "reading": {}, "confidence": 2},
])
def test_decision_bad_request(api, body):
    assert api.post("/decision", json=body).status_code == 422


def test_history_newest_first(api):
    for text in ("be sad", "be happy"):
        api.post("/infer/text", json={"text": text})
    rows = api.get("/history", params={"limit": 2}).json()
    assert [r["heard"] for r in rows] == ["be happy", "be sad"]
    assert rows[0]["source"] == "api"
    assert api.get("/history", params={"limit": 0}).status_code == 422


def test_state(api):
    api.post("/infer/text", json={"text": "how's the room"})
    d = api.get("/state").json()
    assert d["connected"] is True and d["rule"] == "room_comfy"
    assert (d["face"], d["led"]) == ("happy", [0, 200, 0])
    assert {"temp", "hum", "light"} <= set(d["reading"])


def test_listen_dost_mic(api, core):
    last = core.db.recent_interactions(1)[0]["id"]
    assert api.post("/listen", json={"sec": 1}).json() == {"listening": True, "mic": "dost", "sec": 1}
    assert wait_for(lambda: core.db.recent_interactions(1)[0]["id"] > last)
    row = core.db.recent_interactions(1)[0]
    assert (row["source"], row["heard"], row["face"]) == ("dost_mic", "what is 12 times 7", "happy")


def test_touch_starts_the_same_flow(api, core, monkeypatch):
    monkeypatch.setitem(core.cfg["voice"], "listen_s", 1)
    last = core.db.recent_interactions(1)[0]["id"]
    core.sim.touch()
    assert wait_for(lambda: core.sim.face == "listening")
    assert wait_for(lambda: core.db.recent_interactions(1)[0]["id"] > last)
    assert core.db.recent_interactions(1)[0]["source"] == "dost_mic"


def test_listen_laptop_mic_one_at_a_time(api, core, monkeypatch):
    def record(sec):
        time.sleep(0.3)
        return bytes(32000)
    monkeypatch.setattr(stt, "record_laptop_mic", record)
    last = core.db.recent_interactions(1)[0]["id"]
    assert api.post("/listen", json={"mic": "laptop"}).status_code == 200
    assert api.post("/listen", json={"mic": "laptop"}).status_code == 409
    assert wait_for(lambda: core.db.recent_interactions(1)[0]["id"] > last)
    assert core.db.recent_interactions(1)[0]["source"] == "laptop_mic"


def test_listen_laptop_mic_missing(api, core, monkeypatch):
    def record(sec):
        raise OSError("no mic")
    monkeypatch.setattr(stt, "record_laptop_mic", record)
    last = core.db.recent_interactions(1)[0]["id"]
    api.post("/listen", json={"mic": "laptop"})
    assert wait_for(lambda: core.db.recent_interactions(1)[0]["id"] > last)
    row = core.db.recent_interactions(1)[0]
    assert (row["face"], row["error"]) == ("confused", "laptop mic failed")


def test_listen_bad_request_and_unplugged(api, unplugged):
    assert api.post("/listen", json={"mic": "tv"}).status_code == 422
    assert api.post("/listen", json={"sec": 9}).status_code == 422
    assert api.post("/listen").status_code == 503
