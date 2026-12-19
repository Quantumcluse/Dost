"""Every API endpoint against the fake Dost. Speech-to-text, weather and speaking are
replaced, so no microphone, internet, speakers or USB port is used."""

import time
import wave
from io import BytesIO

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from app import stt, weather
from app.main import Core, load_config
from app.voice import silent_voice

URL = "http://127.0.0.1:8000"       # the only address the API answers to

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
        mp.setattr(weather, "get_weather", lambda: dict(WEATHER))
        mp.setattr(weather, "saved_path", weather.saved_path)   # put back afterwards
        cfg = load_config()
        voice = silent_voice(cfg["speak"])
        voice.player = lambda *a: True      # says everything in no time
        cfg["idle"].update(moments=False, after_speech_s=0)
        c = Core(cfg, sim=True, db_path=tmp_path_factory.mktemp("db") / "dost.db", voice=voice)
        c.start()
        assert wait_for(lambda: c.link.last_reading)
        yield c
        c.stop()


@pytest.fixture
def api(core, monkeypatch):
    monkeypatch.setattr(stt, "transcribe", lambda audio: "what is 12 times 7")
    return TestClient(create_app(core), base_url=URL)


@pytest.fixture
def unplugged(core):
    core.sim.unplug()
    assert wait_for(lambda: not core.link.connected)
    yield
    core.sim.replug()
    assert wait_for(lambda: core.link.connected)


def test_only_the_planned_endpoints(api):
    assert set(api.get("/openapi.json").json()["paths"]) == {
        "/health", "/infer/text", "/infer/audio", "/decision", "/history", "/state", "/listen",
        "/spotify/status", "/spotify/settings", "/spotify/disconnect", "/spotify/play",
        # V3
        "/events", "/interactions", "/readings", "/analytics", "/journal", "/export/{table}.csv",
        "/device/react", "/device/{action}", "/timer", "/settings", "/voice", "/voice/say",
        "/voice/stop", "/weather", "/spotify/search", "/logs",
        # what you told Dost
        "/focus", "/game", "/memory", "/memory/dates", "/memory/dates/{date_id}", "/memory/facts/{key}",
        # Saathi, the study personality
        "/mode", "/saathi", "/saathi/check", "/saathi/token"}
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
    assert (d["heard"], d["text"], d["rule"]) == ("", "Didn't hear anything", "nothing_heard")
    assert d["say"]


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
    def record(sec, device=None):
        time.sleep(0.3)
        return bytes(32000)
    monkeypatch.setattr(stt, "record_laptop_mic", record)
    last = core.db.recent_interactions(1)[0]["id"]
    assert api.post("/listen", json={"mic": "laptop"}).status_code == 200
    assert api.post("/listen", json={"mic": "laptop"}).status_code == 409
    assert wait_for(lambda: core.db.recent_interactions(1)[0]["id"] > last)
    assert core.db.recent_interactions(1)[0]["source"] == "laptop_mic"


def test_listen_laptop_mic_missing(api, core, monkeypatch):
    def record(sec, device=None):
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


# ---------------------------------------------------------------------------
# Jokes: question full screen, then "what?" -> laughing face with the answer
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("reply", ["what?", "why", "I don't know", "no idea", "I give up"])
def test_joke_then_reveal(api, core, reply):
    d = api.post("/infer/text", json={"text": "tell me a joke"}).json()
    assert (d["command"], d["face"]) == ("joke", "joke")
    joke = next(j for j in core.jokes.jokes if j["q"] == d["text"])
    assert core.sim.face == "joke" and core.sim.text == joke["q"]
    d = api.post("/infer/text", json={"text": reply}).json()
    assert (d["command"], d["face"], d["text"]) == ("joke", "laugh", joke["a"])
    assert core.sim.face == "laugh" and core.sim.text == joke["a"]
    assert api.get("/state").json()["joke_waiting"] is False


def test_joke_other_command_moves_on(api, core):
    api.post("/infer/text", json={"text": "tell me a joke"})
    d = api.post("/infer/text", json={"text": "what is 2 plus 2"}).json()
    assert (d["command"], d["text"]) == ("math", "2 + 2 = 4")
    d = api.post("/infer/text", json={"text": "what?"}).json()
    assert d["face"] != "laugh"


def test_joke_answer_waits_only_so_long(api, core, monkeypatch):
    api.post("/infer/text", json={"text": "tell me a joke"})
    core.pending_joke_at -= core.cfg["jokes"]["answer_within_s"] + 1
    d = api.post("/infer/text", json={"text": "why?"}).json()
    assert d["face"] != "laugh"


def test_angry(api, core):
    d = api.post("/infer/text", json={"text": "be angry"}).json()
    assert (d["command"], d["face"]) == ("emotion", "angry")
    assert core.sim.face == "angry"


# ---------------------------------------------------------------------------
# Spotify, with Spotify itself replaced
# ---------------------------------------------------------------------------

CLIENT_ID = "0123456789abcdef0123456789abcdef"


@pytest.fixture
def fake_spotify(core, monkeypatch):
    calls = []

    def handle(action):
        calls.append(action)
        if action == "play:nothing at all":
            return {"ok": False, "action": "play", "track": None, "artist": None,
                    "code": "not_found", "message": "I couldn't find nothing at all on Spotify."}
        track = ("Believer", "Imagine Dragons") if action.startswith("play:") else (None, None)
        return {"ok": True, "action": "resume" if action == "play" else action.split(":")[0],
                "track": track[0], "artist": track[1], "code": None, "message": None}

    monkeypatch.setattr(core.spotify, "handle", handle)
    yield calls
    core.music_playing = False


def test_spotify_settings(api, core):
    core.spotify.disconnect()
    assert api.post("/spotify/settings", json={"client_id": "nope"}).status_code == 400
    d = api.post("/spotify/settings", json={"client_id": CLIENT_ID}).json()
    assert d["client_id"] == CLIENT_ID and d["connected"] is False
    assert d["redirect_uri"].endswith("/spotify/callback")
    assert api.get("/spotify/settings").json()["client_id"] == CLIENT_ID
    st = api.get("/spotify/status").json()
    assert (st["configured"], st["connected"], st["playing"]) == (True, False, False)


def test_spotify_login_redirects_to_spotify(api, core):
    core.spotify.set_client_id(CLIENT_ID)
    r = api.get("/spotify/login", follow_redirects=False)
    assert r.status_code in (302, 307)
    assert r.headers["location"].startswith("https://accounts.spotify.com/authorize?")


def test_spotify_callback_with_a_bad_link(api):
    r = api.get("/spotify/callback", params={"code": "x", "state": "old"})
    assert r.status_code == 400 and "text/html" in r.headers["content-type"]
    r = api.get("/spotify/callback", params={"error": "access_denied"})
    assert r.status_code == 400


def test_play_by_voice(api, core, fake_spotify):
    d = api.post("/infer/text", json={"text": "play believer"}).json()
    assert fake_spotify == ["play:believer"]
    assert (d["command"], d["face"]) == ("music", "music")
    assert core.music_playing and core.music_track == "Believer"
    d = api.post("/infer/text", json={"text": "pause the music"}).json()
    assert fake_spotify[-1] == "pause" and not core.music_playing


def test_song_not_found_by_voice(api, core, fake_spotify):
    d = api.post("/infer/text", json={"text": "play nothing at all"}).json()
    assert d["face"] == "confused"


def test_play_buttons(api, core, fake_spotify):
    assert api.post("/spotify/play", json={"action": "play"}).json()["face"] == "music"
    assert api.post("/spotify/play", json={"action": "next"}).status_code == 200
    assert api.post("/spotify/play", json={"action": "play", "song": "believer"}).status_code == 200
    assert fake_spotify == ["play", "next", "play:believer"]
    assert api.post("/spotify/play", json={"action": "shuffle"}).status_code == 422


# ---------------------------------------------------------------------------
# Light: dark for a few seconds -> nap; bright again -> "I AM AWAKE!"
# ---------------------------------------------------------------------------

@pytest.fixture
def quick_light(core, monkeypatch):
    monkeypatch.setitem(core.cfg["idle"], "light_change_s", 1)
    monkeypatch.setitem(core.cfg["idle"], "awake_text_s", 1.5)
    yield core.cfg["idle"]
    core.sim.set_room(light=2300)
    wait_for(lambda: core._dark is False and not core.asleep, 5)


def test_dark_then_bright(api, core, quick_light):
    assert wait_for(lambda: core._dark is False and core._dark_seen is False, 5)
    core.sim.set_room(light=300)
    t = time.monotonic()
    assert wait_for(lambda: core.sim.face == "sleepy", 6)
    assert time.monotonic() - t >= quick_light["light_change_s"]
    assert core.sim.text == "gonna take a nap..." and core.asleep
    assert api.get("/state").json()["rule"] == "light_asleep"

    core.sim.set_room(light=2300)
    t = time.monotonic()
    assert wait_for(lambda: core.sim.text == "I AM AWAKE!", 6)
    assert time.monotonic() - t >= quick_light["light_change_s"]
    assert core.sim.face == "happy" and not core.asleep
    t = time.monotonic()
    assert wait_for(lambda: core.sim.text == "", 6)
    assert time.monotonic() - t >= quick_light["awake_text_s"] - 0.3
    assert core.sim.face == "neutral"
    rules = [h["rule"] for h in api.get("/history?limit=2").json()]
    assert rules == ["light_awake", "light_asleep"]


def test_short_shadow_does_not_send_dost_to_sleep(api, core, quick_light):
    assert wait_for(lambda: core._dark is False, 5)
    core.sim.set_room(light=300)
    assert wait_for(lambda: core._dark is True, 3)
    core.sim.set_room(light=2300)
    time.sleep(quick_light["light_change_s"] + 1.5)
    assert core.sim.face != "sleepy" and not core.asleep


def test_light_does_not_wake_dost_that_is_awake(api, core, quick_light):
    api.post("/infer/text", json={"text": "be sad"})
    time.sleep(quick_light["light_change_s"] + 1.5)
    assert core.sim.face == "sad" and core.sim.text != "I AM AWAKE!"


def test_flicker_after_waking_does_not_send_dost_back_to_sleep(api, core, quick_light, monkeypatch):
    monkeypatch.setitem(core.cfg["idle"], "sleep_after_s", 0)   # the 2-minute rule, at once
    assert wait_for(lambda: core._dark is False, 5)
    core.sim.set_room(light=300)
    assert wait_for(lambda: core.sim.face == "sleepy", 6)
    core.sim.set_room(light=2300)
    assert wait_for(lambda: core.sim.text == "I AM AWAKE!", 6)
    core.sim.set_room(light=300)        # a moment of shade
    time.sleep(0.6)
    core.sim.set_room(light=2300)
    time.sleep(quick_light["light_change_s"] + 1)
    assert not core.asleep and core.sim.face in ("happy", "neutral")


def test_laugh_then_back_to_normal(api, core, monkeypatch):
    monkeypatch.setitem(core.cfg["jokes"], "laugh_s", 1)
    api.post("/infer/text", json={"text": "tell me a joke"})
    t = time.monotonic()
    d = api.post("/infer/text", json={"text": "why?"}).json()
    assert d["face"] == "laugh" and "ha ha" not in d["say"].lower()
    assert wait_for(lambda: core.sim.face == "neutral" and core.sim.text == "", 4)
    assert time.monotonic() - t >= 0.9


def test_new_command_while_laughing_is_kept(api, core, monkeypatch):
    monkeypatch.setitem(core.cfg["jokes"], "laugh_s", 1)
    api.post("/infer/text", json={"text": "tell me a joke"})
    api.post("/infer/text", json={"text": "what?"})
    api.post("/infer/text", json={"text": "be sad"})
    time.sleep(1.8)
    assert core.sim.face == "sad"


@pytest.fixture
def quick_answers(core, monkeypatch):
    monkeypatch.setitem(core.cfg["idle"], "answer_s", 1)
    monkeypatch.setitem(core.cfg["idle"], "light_change_s", 1)
    yield
    core.sim.set_room(light=2300)
    wait_for(lambda: core._dark is False, 5)


def test_answer_then_back_to_rest(api, core, quick_answers):
    assert wait_for(lambda: core._dark is False, 5)
    t = time.monotonic()
    d = api.post("/infer/text", json={"text": "what is 12 times 7"}).json()
    assert core.sim.text == d["text"]
    assert wait_for(lambda: core.sim.face == "neutral" and core.sim.text == "", 4)
    assert time.monotonic() - t >= 0.9
    assert api.get("/state").json()["rule"] == "rest_awake"
    assert core.sim.led == [0, 0, 0]


def test_answer_in_the_dark_then_back_to_a_nap(api, core, quick_answers):
    core.sim.set_room(light=300)
    assert wait_for(lambda: core.sim.face == "sleepy", 6)
    api.post("/infer/text", json={"text": "what is 2 plus 2"})
    assert core.sim.text == "2 + 2 = 4"
    assert wait_for(lambda: core.sim.text == "gonna take a nap...", 4)
    assert core.sim.face == "sleepy" and core.asleep


def test_joke_question_waits_for_the_reply(api, core, quick_answers):
    assert wait_for(lambda: core._dark is False, 5)
    api.post("/infer/text", json={"text": "tell me a joke"})
    time.sleep(1.8)
    assert core.sim.face == "joke"
    api.post("/infer/text", json={"text": "why"})
    assert core.sim.face == "laugh"
