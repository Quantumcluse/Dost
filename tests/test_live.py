"""The running program as a whole, against the fake Dost: both bodies in step, replugging,
old firmware, live events over a real HTTP connection, and who may talk to the API."""

import json
import socket
import threading
import time

import pytest
import requests
import uvicorn
from fastapi.testclient import TestClient

from api import schemas
from api.server import create_app
from app import link as linkmod
from app import simulator, stt, weather
from app.core import Core, load_config
from app.voice import silent_voice


def wait_for(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture(scope="module")
def mp():
    with pytest.MonkeyPatch.context() as m:
        m.setattr(stt, "load", lambda *a: None)
        m.setattr(stt, "is_loaded", lambda: True)
        m.setattr(stt, "transcribe", lambda audio: "what is 12 times 7")
        m.setattr(weather, "saved_path", weather.saved_path)
        yield m


def make(tmp_path, **changes):
    cfg = load_config()
    cfg["idle"].update(moments=False, answer_s=1, after_speech_s=0.3, light_change_s=0.5)
    cfg["link"]["ack_timeout_s"] = 1
    for k, v in changes.items():
        section, name = k.split("__")
        cfg[section][name] = v
    return Core(cfg, sim=True, db_path=tmp_path / "dost.db", voice=silent_voice(cfg["speak"]))


@pytest.fixture
def core(mp, tmp_path):
    c = make(tmp_path)
    c.start()
    assert wait_for(lambda: c.link.last_reading and c._dark_seen is False)
    yield c
    c.stop()


@pytest.fixture
def api(core):
    return TestClient(create_app(core), base_url="http://127.0.0.1:8000")


def in_step(core):
    return (core.sim.face, core.sim.led) == (core.last_decision.face, core.last_decision.led)


# ----- one character, two bodies -----

def test_desk_and_screen_agree_through_everything(core, api):
    for do in (lambda: core.handle_text("be angry"), lambda: core.react("smug", "hm", seconds=5),
               core.pet, core.sleep, core.wake, lambda: core.handle_text("tell me a joke"),
               lambda: core.handle_text("why?"), core.clear):
        do()
        assert wait_for(lambda: in_step(core), 2)
        assert api.get("/state").json()["face"] == core.sim.face


def test_replug_shows_the_right_face_again(core):
    core.react("smug", "still me", seconds=60)
    assert wait_for(lambda: core.sim.face == "smug")
    core.sim.unplug()
    assert wait_for(lambda: not core.link.connected)
    assert core.state()["sensors"]["light"]["status"] == "disconnected"
    core.sim.face, core.sim.text = "neutral", ""        # it lost its memory
    t = time.monotonic()
    core.sim.replug()
    assert wait_for(lambda: core.sim.face == "smug" and core.sim.text == "still me")
    assert time.monotonic() - t < 3


def test_restart_of_the_board_alone_is_noticed(core):
    core.react("love", seconds=60)
    assert wait_for(lambda: core.sim.face == "love")
    core.sim.face = "neutral"
    core.sim._emit(core.sim._boot())
    assert wait_for(lambda: core.sim.face == "love", 3)


def test_old_firmware_gets_faces_it_knows(mp, tmp_path, monkeypatch):
    real = simulator.FakeSerial
    monkeypatch.setattr(simulator, "FakeSerial", lambda: real(proto=1))
    c = make(tmp_path)
    c.start()
    try:
        assert wait_for(lambda: c.link.last_reading)
        c.react("smug", seconds=30)
        assert wait_for(lambda: c.sim.face == "happy")
        assert c.state()["face"] == "smug" and c.state()["device"]["proto"] == 1
        c.handle_text("what is 2 plus 2")
        assert c.sim.talking_until == 0
    finally:
        c.stop()


def test_mouth_on_the_desk_rests_in_the_pauses(core):
    loud = [1.0] * 4 + [0.0] * 12 + [1.0] * 4             # a word, 0.6 s of quiet, a word
    core._on_speech_start("Hi. There.", 1.0, loud, 0.05)
    try:
        assert wait_for(lambda: core.sim.talking_until > time.monotonic(), 1)
        time.sleep(0.45)
        assert core.sim.talking_until <= time.monotonic()      # quiet: the mouth rests
        assert wait_for(lambda: core.sim.talking_until > time.monotonic(), 1)   # and moves again
    finally:
        core._on_speech_end(True)


def test_mouth_on_the_desk_waits_until_the_voice_is_heard(core):
    core._on_speech_start("Hi.", 0.5, [1.0] * 10, 0.05, 0.6)   # heard in 0.6 s
    try:
        time.sleep(0.3)
        assert core.sim.talking_until <= time.monotonic()      # not yet
        assert wait_for(lambda: core.sim.talking_until > time.monotonic(), 1)
    finally:
        core._on_speech_end(True)


def test_mouth_moves_on_the_desk_while_speaking(core):
    core.handle_text("what is 12 times 7")
    assert wait_for(lambda: core.sim.talking_until > time.monotonic(), 2)
    assert core.activity == "speaking"
    core.hush()
    assert wait_for(lambda: core.sim.talking_until <= time.monotonic(), 1)
    assert core.activity == "idle"


def test_answer_stays_until_he_has_finished_speaking(core):
    core.handle_text("what's the room like")
    assert wait_for(lambda: core.speech)
    while core.speech:
        assert core.last_decision.rule == "room_comfy"
        time.sleep(0.05)
    assert wait_for(lambda: core.last_decision.rule == "rest_awake", 2)


def test_touch_stops_speech_and_listens(core):
    core.cfg["voice"]["listen_s"] = 1
    core.handle_text("what's the room like")
    assert wait_for(lambda: core.speech)
    t = time.monotonic()
    core.sim.touch()
    assert wait_for(lambda: core.speech is None and core.activity == "listening")
    assert time.monotonic() - t < 0.5
    assert wait_for(lambda: core.last_decision.rule == "math_ok")
    assert core.sim.face == "happy"


def test_touch_while_a_clip_is_answered_does_not_record(core, monkeypatch):
    """A second touch while the last clip is still being turned into words would record
    Dost's own answer, so it is ignored."""
    core.cfg["voice"].update(listen_s=1, until_quiet=False)
    monkeypatch.setattr(linkmod, "MIN_TOUCH_GAP_S", 0)   # the real recording outlasts the gap
    working = threading.Event()

    def slow(audio):
        working.set()
        time.sleep(0.6)
        return "what is 12 times 7"

    monkeypatch.setattr(stt, "transcribe", slow)
    listens = []
    real_listen = core.listen
    monkeypatch.setattr(core, "listen", lambda sec=3, **kw: listens.append(sec) or real_listen(sec, **kw))
    core.sim.touch()
    assert working.wait(5)
    core.sim.touch()                                   # while the clip is being worked out
    assert wait_for(lambda: core.last_decision.rule == "math_ok")
    assert len(listens) == 1
    assert wait_for(lambda: core._hearing == 0)
    core.sim.touch()                                   # answered: the pad listens again
    assert wait_for(lambda: len(listens) == 2)


def _clips(monkeypatch):
    """Replaces Whisper with a stand-in that keeps the length of every clip, in ms."""
    lengths = []

    def keep(audio):
        lengths.append(len(audio) * 1000 // (16000 * 2))
        return "what is 12 times 7"

    monkeypatch.setattr(stt, "transcribe", keep)
    return lengths


def test_touch_records_until_you_stop_talking(core, monkeypatch):
    """Firmware with protocol 4 stops recording once you have been quiet for quiet_ms."""
    core.cfg["voice"].update(until_quiet=True, listen_max_s=8, quiet_ms=300, wait_ms=4000)
    core.sim.speech_ms = 1200                          # you talk for 1.2 s
    lengths = _clips(monkeypatch)
    t = time.monotonic()
    core.sim.touch()
    assert wait_for(lambda: lengths, 5)
    assert lengths == [1500]                           # 1.2 s talking and 0.3 s quiet
    assert time.monotonic() - t < 3                    # not the 8 s it may take at most
    assert wait_for(lambda: core.last_decision.rule == "math_ok")


def test_long_sentence_is_not_cut_at_3_seconds(core, monkeypatch):
    core.cfg["voice"].update(until_quiet=True, listen_max_s=8, quiet_ms=300, wait_ms=4000)
    core.sim.speech_ms = 4000
    lengths = _clips(monkeypatch)
    core.sim.touch()
    assert wait_for(lambda: lengths, 8)
    assert lengths == [4300]


def test_older_firmware_records_listen_s(core, monkeypatch):
    core.cfg["voice"].update(until_quiet=True, listen_s=1)
    monkeypatch.setattr(core.link, "proto", 3)
    sent = []
    real_send = core.link.send
    monkeypatch.setattr(core.link, "send", lambda cmd: sent.append(cmd) or real_send(cmd))
    lengths = _clips(monkeypatch)
    core.sim.touch()
    assert wait_for(lambda: lengths, 5)
    assert lengths == [1000]
    assert [c for c in sent if c.get("cmd") == "listen"] == [{"cmd": "listen", "sec": 1}]


def test_until_quiet_can_be_switched_off(core, monkeypatch):
    core.cfg["voice"].update(until_quiet=False, listen_s=1)
    core.sim.speech_ms = 3000
    lengths = _clips(monkeypatch)
    core.sim.touch()
    assert wait_for(lambda: lengths, 5)
    assert lengths == [1000]


def test_recording_that_never_arrives(core, monkeypatch):
    monkeypatch.setattr("app.core.AUDIO_LATE_S", 0)
    monkeypatch.setattr(core.sim, "_listen", lambda msg: None)
    core.listen(1)
    assert core.activity == "listening"
    assert wait_for(lambda: core.activity == "idle", 3)
    assert "microphone" in core.problems


def test_music_returns_after_an_answer_and_follows_the_track(core):
    core.music_playing, core.music_track = True, "One"
    assert wait_for(lambda: core.sim.face == "music")
    core.handle_text("be sad")
    assert core.sim.face == "sad"
    assert wait_for(lambda: core.sim.face == "music", 5)
    core.music_track = "Two"
    assert wait_for(lambda: core.state()["text"] == "Two", 1)       # was stuck on the first song
    assert core.sim.text == ""                                      # no room for it on the OLED
    core.music_playing = False
    assert wait_for(lambda: core.sim.face == "neutral", 1)


def test_a_slow_spotify_does_not_block_other_commands(core, monkeypatch):
    go = threading.Event()
    monkeypatch.setattr(core.spotify, "handle", lambda a: go.wait(5) and {
        "ok": True, "action": "resume", "track": None, "artist": None, "code": None, "message": None})
    t = threading.Thread(target=core.music, args=("play",))
    t.start()
    assert wait_for(lambda: core.sim.face == "thinking", 2)
    start = time.monotonic()
    assert core.handle_text("what is 2 plus 2")["text"] == "2 + 2 = 4"
    assert time.monotonic() - start < 1
    go.set()
    t.join(3)
    core.music_playing = False


def test_broken_dht_is_never_shown_as_zero(core, api):
    core.sim.dht_works = False
    assert wait_for(lambda: core.link.sensors()["temp"]["status"] == "invalid", 3)
    core.link._sensors["temp"]["good_at"] = core.link._sensors["hum"]["good_at"] = None
    n = len(core.db.recent_readings(500))
    assert wait_for(lambda: len(core.db.recent_readings(500)) > n, 3)
    row = core.db.recent_readings(1)[0]
    assert (row["temp"], row["hum"]) == (None, None) and row["light"] > 0
    s = api.get("/state").json()["sensors"]
    assert s["temp"] == {"value": None, "status": "invalid", "age_s": None}
    assert s["light"]["status"] == "valid"
    assert wait_for(lambda: core.handle_text("how's the room")["rule"] == "room_no_temp", 3)


def test_light_between_the_thresholds_changes_nothing(core):
    core.sim.set_room(light=550)
    time.sleep(1.5)
    assert core._dark is False
    core.sim.set_room(light=200)
    assert wait_for(lambda: core.asleep, 4)
    core.sim.set_room(light=550)
    time.sleep(1.5)
    assert core.asleep


def test_woken_by_hand_in_the_dark(core):
    core.cfg["idle"]["sleep_after_s"] = 1
    core.cfg["idle"]["awake_text_s"] = 0.5
    core.sim.set_room(light=100)
    assert wait_for(lambda: core.asleep, 4)
    core.wake()
    assert not core.asleep and core.last_decision.text == "I AM AWAKE!"
    assert wait_for(lambda: core.asleep, 4)         # nobody did anything: back to bed


def test_timer_runs_out_and_survives_a_restart(mp, core, tmp_path):
    r = core.handle_text("set a timer for 2 seconds")
    assert r["command"] == "timer" and core.timer.total_s == 2
    assert core.db.load_timer()["total_s"] == 2
    assert wait_for(lambda: core.last_decision.rule == "timer_done", 5)
    assert wait_for(lambda: core.sim.buzz == "alert", 1)
    assert core.timer is None and core.db.load_timer() is None
    core.handle_text("start a focus session")
    (tmp_path / "again").mkdir()
    again = make(tmp_path)                  # same database
    assert again.timer.kind == "focus" and again.timer.left() > 1490
    again.hub.close()
    again.db.close()
    again.sim.shutdown()


# ----- a burst of old messages after opening the port (seen on the real board) -----

def test_burst_is_ignored():
    sim = simulator.FakeSerial(reading_every_s=60)
    sim._out.clear()
    old = b'{"t":"s","temp":0,"hum":0,"light":860,"ok":true}\n{"t":"touch"}\n'
    sim.send_raw(old * 6000)
    readings, touches = [], []
    lk = linkmod.DostLink(opener=sim.opener, on_reading=readings.append,
                          on_touch=lambda: touches.append(1))
    lk.start()
    try:
        time.sleep(0.8)
        assert not readings and not touches             # not settled yet
        sim.send_raw(b'ets Jun  8 2016 rst:0x1 \xff\x00{"t":"boot","fw":"3.0.0","proto":2}\n')
        assert wait_for(lambda: lk.firmware == "3.0.0" and lk.proto == 2, 2)
        sim.send_raw(old * 3000)                        # and even after that
        time.sleep(0.5)
        assert len(readings) <= 12 and len(touches) <= 1
    finally:
        lk.stop()
        sim.shutdown()


def test_long_titles_fit_the_firmware_line():
    msg = {"id": 1, "face": "joke", "text": "بارش " * 60, "buzz": "none", "led": [1, 2, 3]}
    line = linkmod.encode(msg)
    assert len(line) <= 384 and json.loads(line)["text"].endswith("...")
    assert json.loads(linkmod.encode({"text": "Café"}))["text"] == "Café"
    assert b"\\u" not in linkmod.encode({"text": "Café"})


# ----- who may talk to the API -----

@pytest.mark.parametrize("headers, allowed", [
    ({}, True),                                                         # a program, no browser
    ({"Origin": "http://127.0.0.1:8000"}, True),
    ({"Origin": "http://localhost:8000"}, True),
    ({"Origin": "https://evil.example"}, False),
    ({"Origin": "http://127.0.0.1:9999"}, False),
    ({"Origin": "null"}, False),
    ({"Sec-Fetch-Site": "cross-site"}, False),
    ({"Host": "evil.example:8000"}, False),                             # DNS rebinding
])
def test_only_dosts_own_page(core, api, headers, allowed):
    assert (api.post("/device/clear", headers=headers).status_code == 200) is allowed
    if not allowed and "Host" not in headers:
        assert api.post("/listen", headers=headers).status_code == 403
        assert api.get("/events", headers=headers).status_code == 403
    assert core.activity != "listening"


def test_api_shapes(core, api):
    core.handle_text("what is 2 plus 2", source="dashboard")
    schemas.State.model_validate(core.state())
    assert api.get("/interactions?search=plus").json()[0]["source"] == "dashboard"
    assert api.get("/interactions?search=%25").json() == []
    a = api.get("/analytics?days=1").json()
    assert a["commands"] == 1 and a["commands_by_type"] == [{"name": "math", "count": 1}]
    r = api.get("/readings?hours=1&points=60").json()
    assert len(r["light"]) == 60 and r["light"][0] is None and r["light"][-1] is not None
    day = api.get("/journal?days=3").json()
    assert len(day) == 1 and "one time" in day[0]["lines"][0]
    csv = api.get("/export/interactions.csv").content.decode("utf-8-sig").splitlines()
    assert csv[0].startswith("id,ts,source") and len(csv) >= 2
    assert api.get("/export/timers.csv").status_code == 422
    assert api.post("/device/react", json={"face": "dancing"}).status_code == 422
    assert api.post("/device/react", json={"face": "smug", "led": [1, 2, 999]}).status_code == 422
    assert api.patch("/settings", json={"speak.volume": 5}).status_code == 422
    assert api.patch("/settings", json={"speak.volume": 0.5}).json()["values"]["speak.volume"] == 0.5
    assert api.post("/timer", json={"minutes": 5, "kind": "focus"}).json()["text"] == "Focus 5 min"
    assert api.delete("/timer").status_code == 200 and core.timer is None


# ----- live events over a real connection -----

@pytest.fixture
def server(core):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    core.cfg["api"]["port"] = port
    srv = uvicorn.Server(uvicorn.Config(create_app(core), port=port, log_level="warning",
                                        timeout_graceful_shutdown=2))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    assert wait_for(lambda: srv.started)
    yield f"http://127.0.0.1:{port}", srv, t
    srv.should_exit = True
    core.hub.close()
    t.join(5)


def read_events(url, out, stop):
    with requests.get(url + "/events", stream=True, timeout=10) as r:
        event = None
        for line in r.iter_lines(decode_unicode=True):
            if stop.is_set():
                return
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                out.append((event, json.loads(line[6:]), time.monotonic()))


def test_events_arrive_at_once_and_end_with_the_program(core, server):
    url, srv, thread = server
    got, stop = [], threading.Event()
    reader = threading.Thread(target=read_events, args=(url, got, stop), daemon=True)
    reader.start()
    assert wait_for(lambda: got and got[0][0] == "state")       # the whole state comes first
    schemas.State.model_validate(got[0][1])
    t = time.monotonic()
    core.react("smug", seconds=5)
    assert wait_for(lambda: any(e == "state" and d["face"] == "smug" for e, d, _ in got), 2)
    assert next(at for e, d, at in got if e == "state" and d["face"] == "smug") - t < 0.15
    core.handle_text("what is 12 times 7")
    assert wait_for(lambda: {"speech", "interaction", "sensors"} <= {e for e, *_ in got}, 3)
    for e, d, _ in got:
        if e == "state":
            schemas.State.model_validate(d)
        elif e == "speech" and d:
            schemas.SpeechEvent.model_validate(d)
        elif e == "sensors":
            schemas.Sensors.model_validate(d)
        elif e == "interaction":
            schemas.Interaction.model_validate(d)
    assert core.hub.count() == 1
    t = time.monotonic()
    core.hub.close()
    srv.should_exit = True
    thread.join(5)
    assert not thread.is_alive() and time.monotonic() - t < 4    # an open page doesn't hold it up


def test_a_page_that_stops_reading_gets_a_fresh_state(core):
    import asyncio

    async def run():
        sub = core.hub.subscribe()
        for i in range(400):
            core.hub.publish("sensors", {"n": i})
        await asyncio.sleep(0.05)
        assert sub.overflowed and sub.queue.qsize() <= 101
        core.hub.unsubscribe(sub)
    asyncio.run(run())


def test_no_countdown_while_listening_until_quiet(core):
    core.cfg["voice"].update(until_quiet=True, listen_max_s=8, quiet_ms=300, wait_ms=1000)
    core.sim.touch()
    assert wait_for(lambda: core.activity == "listening")
    assert core.state()["listen_until"] is None        # "Speak now", not "8 s left"


def test_the_mood_is_shown_and_never_changes_an_answer(core, monkeypatch):
    monkeypatch.setattr(core.mood, "hour", lambda: 14)
    assert core.state()["mood"] == "calm"
    calm = core.handle_text("what is 12 times 7")
    for _ in range(3):
        core.mood.feel("joke_answer", "laugh")
    assert core.state()["mood"] == "cheerful"
    cheerful = core.handle_text("what is 12 times 7")
    assert (calm["answer"], calm["face"], calm["rule"]) == (cheerful["answer"], cheerful["face"],
                                                            cheerful["rule"])
    core.cfg["mood"]["enabled"] = False
    assert core.state()["mood"] == "calm"
