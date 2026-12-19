"""Fake Dost (simulator).

Behaves like the real device on the USB link: sends a reading every second,
answers React and Listen commands with an ack, sends a (silent) sound clip after
Listen, and shows the offline face after 10 s of silence.

Used by ``python app/main.py --sim``. Run this file directly to build the
sample database for the dashboard:

    python app/simulator.py            # writes data/sample.db
"""

from __future__ import annotations

import json
import random
import threading
import time

FACES = {"happy", "sad", "sleepy", "confused", "hot", "neutral", "listening", "offline",
         "angry", "music", "joke", "laugh", "smug", "curious", "thinking", "love",
         "saathi", "saathi_read", "saathi_think", "saathi_write", "saathi_smug", "saathi_shock",
         "transform"}
FACES_V2 = {f for f in FACES if not f.startswith("saathi") and f != "transform"}   # before Saathi
FACES_V1 = FACES_V2 - {"smug", "curious", "thinking", "love"}      # the firmware before V3
OFFLINE_AFTER_S = 10
AUDIO_RATE = 16000


class FakeSerial:
    """A serial-like object (read, write, in_waiting, close) that acts like Dost."""

    def __init__(self, temp: float = 24.0, hum: float = 45.0, light: int = 2300,
                 reading_every_s: float = 1.0, noise: bool = True, proto: int = 4):
        self.proto = proto          # 1: the firmware before V3; 2: before Saathi; 3: before
                                    # recording until quiet
        self.speech_ms = 0          # how long the pretend person talks when Dost listens until
                                    # quiet (0: says nothing)
        self.room = {"temp": temp, "hum": hum, "light": light}
        self.reading_every_s = reading_every_s
        self.noise = noise

        # what Dost is showing (useful for checks and /state)
        self.face = "neutral"
        self.text = ""
        self.led = [0, 0, 0]
        self.servo = None   # accepted and ignored, like the real firmware
        self.buzz = None
        self.talking_until = 0.0    # the mouth moves until then
        self.dht_works = True       # False: 0 and 0, like a DHT22 without a data line

        self.plugged = True
        self._out = bytearray()
        self._in = bytearray()
        self._lock = threading.Lock()
        self._data = threading.Condition(self._lock)
        self._last_rx = time.monotonic()
        self._closed = False
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="fake-dost", daemon=True)
        self._emit(self._boot())
        self._thread.start()

    # ----- controls for tests and demos -----

    def set_room(self, temp: float | None = None, hum: float | None = None,
                 light: int | None = None):
        for k, v in (("temp", temp), ("hum", hum), ("light", light)):
            if v is not None:
                self.room[k] = v

    def touch(self):
        self._emit({"t": "touch"})

    def send_raw(self, data: bytes):
        """Puts any bytes on the line, e.g. broken messages."""
        with self._data:
            self._out.extend(data)
            self._data.notify_all()

    def unplug(self):
        self.plugged = False

    def replug(self):
        self.plugged = True
        self._closed = False
        self._last_rx = time.monotonic()
        self._emit(self._boot())

    def opener(self):
        """For DostLink(opener=...): opening fails while unplugged."""
        if not self.plugged:
            raise OSError("fake Dost unplugged")
        self._closed = False
        return self

    def shutdown(self):
        self._stop.set()

    # ----- serial-like interface -----

    @property
    def in_waiting(self) -> int:
        self._check()
        with self._lock:
            return len(self._out)

    def read(self, n: int = 1) -> bytes:
        self._check()
        with self._data:
            if not self._out:
                self._data.wait(0.1)
            data = bytes(self._out[:n])
            del self._out[:n]
        return data

    def write(self, data: bytes) -> int:
        self._check()
        self._in.extend(data)
        while b"\n" in self._in:
            i = self._in.index(b"\n")
            line = bytes(self._in[:i])
            del self._in[: i + 1]
            self._handle(line)
        return len(data)

    def close(self):
        self._closed = True

    # ----- inside -----

    def _check(self):
        if not self.plugged or self._closed:
            raise OSError("fake Dost not connected")

    def _emit(self, msg: dict, raw: bytes = b""):
        line = (json.dumps(msg, separators=(",", ":")) + "\n").encode()
        with self._data:
            self._out.extend(line + raw)
            self._data.notify_all()

    def _boot(self) -> dict:
        return {"t": "boot", "fw": "sim", "proto": self.proto} if self.proto >= 2 else {"t": "boot"}

    def _reading(self) -> dict:
        r = self.room
        jitter = (lambda s: random.uniform(-s, s)) if self.noise else (lambda s: 0.0)
        return {
            "t": "s",
            "temp": round(r["temp"] + jitter(0.2), 1) if self.dht_works else 0,
            "hum": round(r["hum"] + jitter(0.5), 1) if self.dht_works else 0,
            "light": max(0, min(4095, int(r["light"] + jitter(20)))),
            "ok": True,
        }

    def _run(self):
        next_reading = time.monotonic()
        while not self._stop.is_set():
            now = time.monotonic()
            if self.plugged and not self._closed:
                if now >= next_reading:
                    self._emit(self._reading())
                    next_reading = now + self.reading_every_s
                if now - self._last_rx >= OFFLINE_AFTER_S and self.face != "offline":
                    self.face, self.text, self.led = "offline", "", [0, 0, 20]
            self._stop.wait(0.05)

    def _handle(self, line: bytes):
        try:
            msg = json.loads(line)
        except ValueError:
            return
        if not isinstance(msg, dict):
            return
        self._last_rx = time.monotonic()
        if self.face == "offline":
            self.face, self.led = "neutral", [0, 0, 0]

        cmd = msg.get("cmd")
        if cmd == "ping":
            return
        if cmd == "listen":
            self._listen(msg)
            return
        if cmd is not None or not isinstance(msg.get("id"), int):
            self.face = "neutral"   # unknown command
            return

        face = msg.get("face")
        if face is not None:
            known = FACES if self.proto >= 3 else FACES_V2 if self.proto >= 2 else FACES_V1
            self.face = face if face in known else "neutral"
        if isinstance(msg.get("text"), str):
            self.text = msg["text"][:120]   # like the firmware: a joke can be long
        if isinstance(msg.get("led"), list) and len(msg["led"]) == 3:
            self.led = [max(0, min(255, int(v))) if isinstance(v, (int, float)) else 0
                        for v in msg["led"]]
        if "servo" in msg:
            self.servo = msg["servo"]
        if "buzz" in msg:
            self.buzz = msg["buzz"]
        if self.proto >= 2 and isinstance(msg.get("talk"), int):
            self.talking_until = time.monotonic() + msg["talk"] / 1000
        self._emit({"t": "ack", "id": msg["id"]})

    def _listen(self, msg: dict):
        sec = msg.get("sec", 3)
        sec = sec if isinstance(sec, int) else 3
        if self.proto >= 4 and isinstance(msg.get("quiet_ms"), int):
            return self._listen_until_quiet(max(1, min(8, sec)), msg)
        sec = max(1, min(5, sec))
        before = self.face
        self.face = "listening"
        if isinstance(msg.get("id"), int):
            self._emit({"t": "ack", "id": msg["id"]})

        def finish():
            n = sec * AUDIO_RATE * 2
            self._emit({"t": "audio", "rate": AUDIO_RATE, "bytes": n}, raw=bytes(n))
            self.face = before

        threading.Timer(sec, finish).start()

    def _listen_until_quiet(self, sec: int, msg: dict):
        """Like the firmware: sound in pieces, ending once the pretend person has been quiet
        for quiet_ms, after wait_ms if they say nothing, or after sec."""
        quiet_ms = max(200, msg["quiet_ms"])
        wait_ms = msg.get("wait_ms", 4000)
        wait_ms = max(1000, wait_ms if isinstance(wait_ms, int) else 4000)
        ms = self.speech_ms + quiet_ms if self.speech_ms else wait_ms
        ms = min(ms, sec * 1000)
        before = self.face
        self.face = "listening"
        if isinstance(msg.get("id"), int):
            self._emit({"t": "ack", "id": msg["id"]})

        def finish():
            n = ms * AUDIO_RATE // 1000 * 2
            pieces = bytearray()
            for i in range(0, n, 512):
                size = min(512, n - i)
                pieces += size.to_bytes(2, "little") + bytes(size)
            pieces += b"\x00\x00"
            self._emit({"t": "audio", "rate": AUDIO_RATE, "stream": True}, raw=bytes(pieces))
            self.face = before

        threading.Timer(ms / 1000, finish).start()


# ---------------------------------------------------------------------------
# Sample database for the dashboard
# ---------------------------------------------------------------------------

SAMPLE_COMMANDS = [
    # (room, sentence)
    ({}, "hi dost"),
    ({}, "what is 12 times 7"),
    ({}, "how's the room"),
    ({}, "be happy"),
    ({}, "what's twenty plus five"),
    ({}, "five divided by zero"),
    ({}, "play music"),
    ({"light": 300}, "be happy"),
    ({"light": 300}, "hello there"),
    ({"temp": 30.5}, "be sad"),
    ({"temp": 30.5}, "how hot is it in here"),
    ({"hum": 78}, "room status please"),
    ({}, "what's the weather"),
    ({}, "what is 100 minus 58"),
    ({}, "make a sad face"),
    ({}, "good morning"),
]


def make_sample_db(path) -> None:
    """Fills `path` with 30 minutes of readings and a set of commands run through
    the real pipeline (intent, math, decision rules) against the fake Dost."""
    import datetime as dt
    import math
    from pathlib import Path

    from app import db as dbmod
    from app.main import Core, load_config

    path = Path(path)
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(path) + suffix)
        if p.exists():
            p.unlink()

    store = dbmod.Database(path)
    start = dt.datetime.now() - dt.timedelta(minutes=30)
    for s in range(30 * 60):
        ts = start + dt.timedelta(seconds=s)
        k = s / 1800
        temp = 24 + 6 * math.sin(math.pi * k) + random.uniform(-0.2, 0.2)   # warms to ~30 °C
        hum = 45 + 25 * k + random.uniform(-0.5, 0.5)                        # gets humid
        light = 2300 if s < 1200 else 400                                     # dark at the end
        store.insert_reading(round(temp, 1), round(hum, 1), light + random.randint(-20, 20),
                             ts=ts.isoformat(timespec="milliseconds"))
    store.close()

    cfg = load_config()
    core = Core(cfg, sim=True, db_path=path)
    core.start()
    try:
        time.sleep(1.5)  # first readings
        for room, sentence in SAMPLE_COMMANDS:
            core.sim.set_room(temp=24.0, hum=45.0, light=2300)
            core.sim.set_room(**room)
            time.sleep(1.2)
            result = core.handle_text(sentence, source="typed")
            print(f"{sentence!r:32} -> {result['command']:12} {result['face']:9} {result['rule']}")
    finally:
        core.stop()
    print(f"wrote {path}")


if __name__ == "__main__":
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root))
    make_sample_db(root / "data" / "sample.db")
