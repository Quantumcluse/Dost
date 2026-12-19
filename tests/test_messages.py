"""Broken and invalid messages, reading checks, and the link running against the
fake Dost (acks, sound clips, unplug and replug)."""

import json
import threading
import time

import pytest

from app.link import DostLink, clean_reading, encode, parse_line
from app.simulator import FakeSerial

LAST = {"temp": 24.0, "hum": 40.0, "light": 2000}


# ---------------------------------------------------------------------------
# parse_line
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw, t", [
    (b'{"t":"s","temp":24.6,"hum":41.2,"light":2310,"ok":true}', "s"),
    (b'{"t":"touch"}', "touch"),
    (b'{"t":"audio","rate":16000,"bytes":96000}', "audio"),
    (b'{"t":"ack","id":42}', "ack"),
    (b'{"t":"boot"}', "boot"),
    (b'{"t":"boot"}\r', "boot"),
    ('  {"t":"boot"}  ', "boot"),
])
def test_parse_valid(raw, t):
    assert parse_line(raw)["t"] == t


@pytest.mark.parametrize("raw", [
    b"",
    b"   ",
    b"ets Jun  8 2016 00:22:57 rst:0x1 (POWERON_RESET)",  # ESP32 boot noise
    b'{"t":"s","temp":24.6',                              # cut short
    b'{"t":"s",,}',
    b"[1, 2, 3]",
    b'{"temp":24.6}',                                     # no "t"
    b'{"t":5}',                                           # "t" not text
    b"\xff\xfe\x00garbage",                               # not UTF-8
    b"null",
    b'"just a string"',
])
def test_parse_broken_returns_none(raw):
    assert parse_line(raw) is None


# ---------------------------------------------------------------------------
# clean_reading
# ---------------------------------------------------------------------------

def test_good_reading_kept():
    r = clean_reading({"t": "s", "temp": 24.6, "hum": 41.2, "light": 2310, "ok": True}, LAST)
    assert r == {"temp": 24.6, "hum": 41.2, "light": 2310, "ok": True}


@pytest.mark.parametrize("temp", [-10.1, 60.1, 85.0, -40.0])
def test_temp_out_of_range_keeps_last_good(temp):
    r = clean_reading({"temp": temp, "hum": 41.0, "light": 100, "ok": True}, LAST)
    assert r["temp"] == LAST["temp"] and r["hum"] == 41.0 and r["ok"] is False


@pytest.mark.parametrize("hum", [-0.1, 100.1, 250])
def test_hum_out_of_range_keeps_last_good(hum):
    r = clean_reading({"temp": 20.0, "hum": hum, "light": 100, "ok": True}, LAST)
    assert r["hum"] == LAST["hum"] and r["temp"] == 20.0 and r["ok"] is False


def test_edges_are_allowed():
    r = clean_reading({"temp": -10, "hum": 100, "light": 0, "ok": True}, LAST)
    assert (r["temp"], r["hum"], r["light"], r["ok"]) == (-10, 100, 0, True)


@pytest.mark.parametrize("msg", [
    {"t": "s", "temp": None, "hum": None, "light": 2310, "ok": False},  # DHT22 failed
    {"t": "s", "light": 2310},                                          # fields missing
    {"t": "s", "temp": "hot", "hum": "wet", "light": 2310},             # wrong types
    {"t": "s", "temp": True, "hum": False, "light": 2310},              # bools are not numbers
    {"t": "s", "temp": float("nan"), "hum": float("nan"), "light": 2310},
])
def test_bad_values_keep_last_good(msg):
    r = clean_reading(msg, LAST)
    assert (r["temp"], r["hum"], r["light"], r["ok"]) == (24.0, 40.0, 2310, False)


def test_no_last_good_gives_none():
    r = clean_reading({"t": "s", "temp": 99, "hum": 41, "light": 5}, None)
    assert r["temp"] is None and r["hum"] == 41


def test_limits_come_from_config(cfg):
    limits = {k: cfg["link"][k] for k in ("temp_min", "temp_max", "hum_min", "hum_max")}
    assert limits == {"temp_min": -10, "temp_max": 60, "hum_min": 0, "hum_max": 100}


def test_encode_is_one_json_line():
    b = encode({"id": 42, "face": "happy", "text": "84", "servo": "nod",
                "buzz": "short", "led": [0, 200, 0]})
    assert b.endswith(b"\n") and b.count(b"\n") == 1
    assert json.loads(b) == {"id": 42, "face": "happy", "text": "84", "servo": "nod",
                             "buzz": "short", "led": [0, 200, 0]}


# ---------------------------------------------------------------------------
# The link against the fake Dost
# ---------------------------------------------------------------------------

def wait_for(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def rig():
    sim = FakeSerial(reading_every_s=0.1)
    events = {"readings": [], "touch": 0, "audio": [], "boot": 0}
    link = DostLink(
        opener=sim.opener, reconnect_s=0.1, ping_s=0.5,
        on_reading=events["readings"].append,
        on_touch=lambda: events.__setitem__("touch", events["touch"] + 1),
        on_audio=lambda pcm, rate: events["audio"].append((pcm, rate)),
        on_boot=lambda: events.__setitem__("boot", events["boot"] + 1),
    )
    link.start()
    assert wait_for(lambda: link.connected)
    yield sim, link, events
    link.stop()
    sim.shutdown()


def test_readings_arrive(rig):
    sim, link, ev = rig
    assert wait_for(lambda: len(ev["readings"]) >= 3)
    assert ev["boot"] == 1
    assert link.last_reading["ok"] is True


def test_react_gets_ack(rig):
    sim, link, ev = rig
    cmd_id = link.send({"face": "happy", "text": "84", "servo": "nod",
                        "buzz": "short", "led": [0, 200, 0]})
    assert link.wait_ack(cmd_id, 2) is not None
    assert (sim.face, sim.text, sim.led) == ("happy", "84", [0, 200, 0])


def test_ids_count_up(rig):
    _, link, _ = rig
    a = link.send({"face": "happy"})
    b = link.send({"face": "sad"})
    assert b == a + 1


def test_unknown_face_shows_neutral(rig):
    sim, link, _ = rig
    cmd_id = link.send({"face": "dancing"})
    assert link.wait_ack(cmd_id, 2) is not None
    assert sim.face == "neutral"


def test_unknown_cmd_shows_neutral(rig):
    sim, link, _ = rig
    sim.face = "happy"
    link.send({"cmd": "dance", "id": 999})
    assert wait_for(lambda: sim.face == "neutral", 2)


def test_broken_lines_do_not_break_the_link(rig):
    sim, link, ev = rig
    sim.send_raw(b"garbage line\n{\"t\":\"s\",\"temp\n\xff\xfe\n[]\n{\"t\":\"audio\",\"bytes\":-5}\n")
    sim.send_raw(b'{"t":"s","temp":99,"hum":-3,"light":10,"ok":true}\n')
    n = len(ev["readings"])
    assert wait_for(lambda: len(ev["readings"]) > n + 2)
    assert link.connected
    # the out-of-range reading was cleaned
    assert all(r["temp"] is None or -10 <= r["temp"] <= 60 for r in ev["readings"])
    cmd_id = link.send({"face": "sad"})
    assert link.wait_ack(cmd_id, 2) is not None


def test_touch_is_passed_on(rig):
    sim, _, ev = rig
    sim.touch()
    assert wait_for(lambda: ev["touch"] == 1)


def test_listen_sends_ack_then_sound_clip(rig):
    sim, link, ev = rig
    cmd_id = link.send({"cmd": "listen", "sec": 1})
    assert link.wait_ack(cmd_id, 2) is not None
    assert wait_for(lambda: ev["audio"], 4)
    pcm, rate = ev["audio"][0]
    assert rate == 16000 and len(pcm) == 16000 * 2
    # readings carry on after the clip
    n = len(ev["readings"])
    assert wait_for(lambda: len(ev["readings"]) > n)


def test_full_clip_in_one_read_is_kept(rig):
    sim, link, ev = rig
    pcm = bytes(range(256)) * 375    # 96000 bytes, a 3 s clip
    sim.send_raw(b'{"t":"audio","rate":16000,"bytes":96000}\n' + pcm)
    assert wait_for(lambda: ev["audio"], 4)
    assert ev["audio"][0] == (pcm, 16000)


def _pieces(pcm: bytes, size: int = 512) -> bytes:
    out = b"".join(len(pcm[i:i + size]).to_bytes(2, "little") + pcm[i:i + size]
                   for i in range(0, len(pcm), size))
    return out + b"\x00\x00"


def test_clip_in_pieces_is_joined(rig):
    sim, link, ev = rig
    pcm = bytes(range(256)) * 150 + b"\x01\x02"     # not a whole number of pieces
    sim.send_raw(b'{"t":"audio","rate":16000,"stream":true}\n' + _pieces(pcm))
    assert wait_for(lambda: ev["audio"], 4)
    assert ev["audio"][0] == (pcm, 16000)
    n = len(ev["readings"])                          # and the link reads lines again
    assert wait_for(lambda: len(ev["readings"]) > n)


def test_clip_in_pieces_with_an_odd_piece_is_dropped(rig):
    sim, link, ev = rig
    sim.send_raw(b'{"t":"audio","rate":16000,"stream":true}\n' + b"\x03\x00abc\x00\x00")
    time.sleep(0.5)
    assert ev["audio"] == []
    assert link.connected


def test_listen_until_quiet_sends_pieces(rig):
    sim, link, ev = rig
    sim.speech_ms = 500
    cmd_id = link.send({"cmd": "listen", "sec": 8, "quiet_ms": 300, "wait_ms": 4000})
    assert link.wait_ack(cmd_id, 2) is not None
    assert wait_for(lambda: ev["audio"], 4)
    assert len(ev["audio"][0][0]) == 800 * 32        # 0.8 s at 16000 Hz, 2 bytes a sample


def test_servo_field_is_accepted(rig):
    sim, link, _ = rig
    cmd_id = link.send({"face": "happy", "servo": 45})
    assert link.wait_ack(cmd_id, 2) is not None


def test_unplug_and_replug_reconnects_within_5s(rig):
    sim, link, ev = rig
    sim.unplug()
    assert wait_for(lambda: not link.connected, 2)
    t = time.monotonic()
    sim.replug()
    assert wait_for(lambda: link.connected, 5)
    assert time.monotonic() - t < 5
    cmd_id = link.send({"face": "happy"})
    assert link.wait_ack(cmd_id, 2) is not None


def test_callback_error_keeps_link_up():
    sim = FakeSerial(reading_every_s=0.05)
    calls = []

    def bad(reading):
        calls.append(reading)
        raise RuntimeError("database broke")

    link = DostLink(opener=sim.opener, reconnect_s=0.1, on_reading=bad)
    link.start()
    try:
        assert wait_for(lambda: len(calls) >= 3)
        assert link.connected
    finally:
        link.stop()
        sim.shutdown()


def test_never_connected_keeps_trying():
    tries = []

    def opener():
        tries.append(1)
        raise OSError("no Dost")

    link = DostLink(opener=opener, reconnect_s=0.05)
    link.start()
    try:
        assert wait_for(lambda: len(tries) >= 3)
        assert not link.connected
        assert link.wait_ack(link.send({"face": "happy"}), 0.2) is None
    finally:
        link.stop()


def test_fake_dost_goes_offline_without_messages(monkeypatch):
    import app.simulator as simmod

    monkeypatch.setattr(simmod, "OFFLINE_AFTER_S", 0.3)
    sim = FakeSerial()
    try:
        assert wait_for(lambda: sim.face == "offline", 2)
        assert sim.led == [0, 0, 20]
        sim.write(b'{"cmd":"ping"}\n')
        assert sim.face == "neutral"
    finally:
        sim.shutdown()
