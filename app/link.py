"""USB link to Dost.

Reads Dost's messages on one thread and sends commands on another. Finds Dost
automatically, reconnects by itself, and skips bad readings.

The link talks to any "serial-like" object with ``read(n)``, ``write(b)``,
``in_waiting`` and ``close()``. A real ``serial.Serial`` is used normally and
``simulator.FakeSerial`` with ``--sim``.
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
from typing import Callable

log = logging.getLogger("dost.link")

# USB-to-serial chips used on ESP32 boards (vendor IDs)
ESP32_USB_VIDS = {
    0x10C4,  # Silicon Labs CP210x
    0x1A86,  # WCH CH340 / CH9102
    0x0403,  # FTDI
    0x303A,  # Espressif native USB
}

DEFAULT_LIMITS = {"temp_min": -10, "temp_max": 60, "hum_min": 0, "hum_max": 100}

MAX_LINE = 383          # longest line the firmware accepts (MSG_MAX_LEN - 1)
HOLD_S = 10.0           # a failed value is covered by the last good one this long
SETTLE_S = 1.5          # after opening the port: wait for "boot" this long
MIN_READING_GAP_S = 0.05    # Dost sends one a second; faster ones are repeats
MIN_TOUCH_GAP_S = 2.5       # Dost itself waits 3 s between touches
MAX_AUDIO_BYTES = 16000 * 2 * 10    # no recording is longer than 10 s
STREAM_PIECE_TIMEOUT_S = 2.0        # a recording in pieces: each piece arrives within this
SENSOR_KEYS = ("temp", "hum", "light")


# ---------------------------------------------------------------------------
# Pure helpers (tested in tests/test_messages.py)
# ---------------------------------------------------------------------------

def parse_line(raw: bytes | str) -> dict | None:
    """One line from Dost -> message dict, or None if it is not a valid message."""
    if isinstance(raw, bytes):
        # the ESP32's own start-up text can end up on the same line as "boot"
        i = raw.find(b'{"t":"boot"')
        if i > 0:
            raw = raw[i:]
        try:
            raw = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None
    raw = raw.strip()
    if not raw.startswith("{"):
        return None
    try:
        msg = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(msg, dict) or not isinstance(msg.get("t"), str):
        return None
    return msg


def _number(v) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if v != v:  # NaN
        return None
    return float(v)


def clean_reading(msg: dict, last_good: dict | None, limits: dict | None = None) -> dict:
    """Checks a reading. Values out of range or missing are replaced by the last
    good value. Returns {"temp", "hum", "light", "ok"}; "ok" is False if any field
    had to be replaced."""
    limits = {**DEFAULT_LIMITS, **(limits or {})}
    last_good = last_good or {}
    ok = bool(msg.get("ok", True))

    temp, hum = _number(msg.get("temp")), _number(msg.get("hum"))
    if hum == 0:
        # air is never at 0 %: a DHT22 without a working data line reads 0 and 0
        temp = hum = None
    if temp is None or not (limits["temp_min"] <= temp <= limits["temp_max"]):
        temp, ok = last_good.get("temp"), False

    if hum is None or not (limits["hum_min"] <= hum <= limits["hum_max"]):
        hum, ok = last_good.get("hum"), False

    light = _number(msg.get("light"))
    if light is None:
        light, ok = last_good.get("light"), False
    else:
        light = int(light)

    return {"temp": temp, "hum": hum, "light": light, "ok": ok}


def encode(cmd: dict) -> bytes:
    """Command dict -> one JSON line. A text too long for the firmware's line buffer is
    shortened: a line that doesn't fit would be dropped whole, without an ack."""
    def line(c):
        return json.dumps(c, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    out = line(cmd)
    if len(out) > MAX_LINE and isinstance(cmd.get("text"), str):
        text = cmd["text"]
        while text and len(out) > MAX_LINE:
            text = text[:-max(1, (len(out) - MAX_LINE) // 4)]
            out = line({**cmd, "text": text.rstrip() + "..."})
    return out + b"\n"


def find_port() -> str | None:
    """Finds Dost's COM port by the USB chip, so the port number doesn't matter."""
    from serial.tools import list_ports

    for p in list_ports.comports():
        if p.vid in ESP32_USB_VIDS:
            return p.device
    return None


# ---------------------------------------------------------------------------
# The link
# ---------------------------------------------------------------------------

class DostLink:
    """Callbacks (all called on the reader thread):
    on_reading(reading_dict), on_touch(), on_audio(pcm_bytes, rate), on_boot(),
    on_link(connected)."""

    def __init__(
        self,
        port: str | None = None,
        baud: int = 921600,
        opener: Callable[[], object] | None = None,
        limits: dict | None = None,
        reconnect_s: float = 1.0,
        ping_s: float = 2.0,
        on_reading: Callable[[dict], None] | None = None,
        on_touch: Callable[[], None] | None = None,
        on_audio: Callable[[bytes, int], None] | None = None,
        on_boot: Callable[[], None] | None = None,
        on_link: Callable[[bool], None] | None = None,
    ):
        self.port = port
        self.baud = baud
        self._opener = opener or self._open_serial
        self.limits = limits
        self.reconnect_s = reconnect_s
        self.ping_s = ping_s
        self.on_reading = on_reading
        self.on_touch = on_touch
        self.on_audio = on_audio
        self.on_boot = on_boot
        self.on_link = on_link

        self._ser = None
        self._ser_lock = threading.Lock()
        self._buf = bytearray()
        self._out: queue.Queue[dict] = queue.Queue()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

        self._next_id = 1
        self._id_lock = threading.Lock()
        self._acks: dict[int, float] = {}
        self._ack_cond = threading.Condition()

        self.connected = False
        self.last_reading: dict | None = None
        self.last_sent: dict | None = None
        self.port_name: str | None = None
        self.proto = 1                      # what the firmware understands (2: V3 faces)
        self.firmware: str | None = None
        self.last_ack_ms: float | None = None
        self.last_message_at: float | None = None
        self._sensors = {k: {"value": None, "ok": False, "good_at": None} for k in SENSOR_KEYS}
        self._sent_at: dict[int, float] = {}
        self._opened_at = 0.0
        self._settled = False               # the first second can hold repeated lines
        self._reading_at = 0.0
        self._touch_at = -1e9

    # ----- opening -----

    def _open_serial(self):
        import serial

        port = self.port or find_port()
        if port is None:
            raise OSError("Dost not found on any COM port")
        self.port_name = port
        return serial.Serial(port, self.baud, timeout=0.1, write_timeout=1)

    def _connect(self) -> bool:
        try:
            ser = self._opener()
        except Exception as e:  # noqa: BLE001 - any failure means "not yet"
            log.debug("connect failed: %s", e)
            return False
        with self._ser_lock:
            self._ser = ser
            self._buf.clear()
            self._opened_at = time.monotonic()
            self._settled = False
            self.proto, self.firmware = 1, None     # until the board says otherwise
            self.connected = True
        log.info("connected to Dost")
        self._tell_link(True)
        return True

    def _tell_link(self, connected: bool):
        if self.on_link:
            try:
                self.on_link(connected)
            except Exception:  # noqa: BLE001
                log.exception("link callback failed")

    def _drop(self, why: str):
        with self._ser_lock:
            if self._ser is not None:
                try:
                    self._ser.close()
                except Exception:  # noqa: BLE001
                    pass
            self._ser = None
            was = self.connected
            self.connected = False
        if was:
            log.warning("lost Dost: %s", why)
            self._tell_link(False)

    # ----- public -----

    def start(self):
        self._stop.clear()
        for target, name in ((self._reader, "dost-reader"), (self._writer, "dost-writer")):
            t = threading.Thread(target=target, name=name, daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self):
        self._stop.set()
        for t in self._threads:
            t.join(timeout=2)
        self._threads.clear()
        self._drop("stopped")

    def send(self, cmd: dict) -> int | None:
        """Queues a command. Adds an "id" to React and Listen commands that have none.
        Returns the id (None for ping)."""
        cmd = dict(cmd)
        if cmd.get("cmd") != "ping" and "id" not in cmd:
            with self._id_lock:
                cmd["id"] = self._next_id
                self._next_id += 1
        self._out.put(cmd)
        return cmd.get("id")

    def wait_ack(self, cmd_id: int, timeout: float) -> float | None:
        """Waits for Dost's ack of cmd_id. Returns the time.monotonic() it arrived, or None."""
        end = time.monotonic() + timeout
        with self._ack_cond:
            while cmd_id not in self._acks:
                left = end - time.monotonic()
                if left <= 0:
                    return None
                self._ack_cond.wait(left)
            return self._acks.pop(cmd_id)

    def sensors(self) -> dict:
        """Every value with an honest status: valid, invalid (the sensor failed), missing
        (nothing received yet), stale (readings stopped) or disconnected."""
        now = time.monotonic()
        out = {}
        for k, s in self._sensors.items():
            age = None if s["good_at"] is None else round(now - s["good_at"], 1)
            if not self.connected:
                status = "disconnected"
            elif self.last_message_at is None or not self._reading_at:
                status = "missing"
            elif now - self._reading_at > HOLD_S:
                status = "stale"
            else:
                status = "valid" if s["ok"] else "invalid"
            out[k] = {"value": s["value"] if status in ("valid", "stale", "disconnected") else None,
                      "status": status, "age_s": age}
        return out

    # ----- threads -----

    def _reader(self):
        while not self._stop.is_set():
            if not self.connected:
                if not self._connect():
                    self._stop.wait(self.reconnect_s)
                    continue
            try:
                line = self._read_line()
            except Exception as e:  # noqa: BLE001 - cable pulled, port gone, ...
                self._drop(str(e))
                continue
            if line is None:
                continue
            try:
                self._handle(line)
            except (OSError, IOError) as e:  # port failed mid-clip
                self._drop(str(e))
            except Exception:  # noqa: BLE001 - a callback failed; keep the link up
                log.exception("error handling %r", line[:80])

    def _writer(self):
        last_ping = 0.0
        while not self._stop.is_set():
            try:
                cmd = self._out.get(timeout=0.1)
            except queue.Empty:
                cmd = None
            now = time.monotonic()
            if cmd is None and now - last_ping >= self.ping_s:
                cmd = {"cmd": "ping"}
            if cmd is None:
                continue
            if cmd.get("cmd") == "ping":
                last_ping = now
            if not self.connected:
                continue  # dropped: Dost shows its own offline face
            try:
                with self._ser_lock:
                    ser = self._ser
                if ser is not None:
                    ser.write(encode(cmd))
                    if cmd.get("id") is not None:
                        if len(self._sent_at) > 200:    # acks that never came
                            self._sent_at.clear()
                            self._acks.clear()
                        self._sent_at[cmd["id"]] = time.monotonic()
                    if "cmd" not in cmd:
                        self.last_sent = cmd
            except Exception as e:  # noqa: BLE001
                self._drop(str(e))

    # ----- reading -----

    def _fill(self):
        ser = self._ser
        if ser is None:
            raise OSError("port closed")
        n = max(1, ser.in_waiting or 0)
        data = ser.read(n)
        if data:
            self._buf.extend(data)

    def _read_line(self) -> bytes | None:
        while b"\n" not in self._buf:
            before = len(self._buf)
            self._fill()
            if len(self._buf) == before:
                return None  # timeout, nothing new
            if len(self._buf) > 65536 and b"\n" not in self._buf:  # junk without newlines
                self._buf.clear()
        i = self._buf.index(b"\n")
        line = bytes(self._buf[:i])
        del self._buf[: i + 1]
        return line

    def _read_exact(self, n: int, timeout: float) -> bytes | None:
        end = time.monotonic() + timeout
        while len(self._buf) < n:
            if time.monotonic() > end:
                return None
            self._fill()
        data = bytes(self._buf[:n])
        del self._buf[:n]
        return data

    def _read_stream(self) -> bytes | None:
        """A recording sent in pieces (protocol 4): a 2-byte length (little-endian) and that
        many bytes, until a length of 0. None if it stops arriving or is impossibly long."""
        pcm = bytearray()
        while True:
            head = self._read_exact(2, timeout=STREAM_PIECE_TIMEOUT_S)
            if head is None:
                return None
            n = head[0] | head[1] << 8
            if n == 0:
                return bytes(pcm)
            if n % 2 or len(pcm) + n > MAX_AUDIO_BYTES:
                return None
            piece = self._read_exact(n, timeout=STREAM_PIECE_TIMEOUT_S)
            if piece is None:
                return None
            pcm += piece

    def _handle(self, line: bytes):
        msg = parse_line(line)
        if msg is None:
            return  # boot noise or a broken line
        t = msg["t"]
        now = time.monotonic()
        self.last_message_at = now

        if not self._settled:
            # Windows sometimes hands over one old message thousands of times right after
            # the port opens. Nothing counts until Dost says it started, or a moment passes.
            if t == "boot" or now - self._opened_at >= SETTLE_S:
                self._settled = True
            elif t != "ack":
                return

        if t == "s":
            if now - self._reading_at < MIN_READING_GAP_S:
                return
            self._reading_at = now
            if isinstance(msg.get("proto"), int):
                self.proto = msg["proto"]
            fresh = clean_reading(msg, None, self.limits)
            held = {}
            for k in SENSOR_KEYS:
                s = self._sensors[k]
                s["ok"] = fresh[k] is not None
                if s["ok"]:
                    s["value"], s["good_at"] = fresh[k], now
                elif s["good_at"] is not None and now - s["good_at"] < HOLD_S:
                    held[k] = s["value"]
            reading = clean_reading(msg, held, self.limits)
            self.last_reading = reading
            if self.on_reading:
                self.on_reading(reading)

        elif t == "ack":
            cmd_id = msg.get("id")
            if isinstance(cmd_id, int):
                sent = self._sent_at.pop(cmd_id, None)
                if sent is not None:
                    self.last_ack_ms = round((now - sent) * 1000, 1)
                with self._ack_cond:
                    self._acks[cmd_id] = now
                    self._ack_cond.notify_all()

        elif t == "touch":
            if now - self._touch_at < MIN_TOUCH_GAP_S:
                return
            self._touch_at = now
            if self.on_touch:
                self.on_touch()

        elif t == "audio" and msg.get("stream") is True:
            rate = msg.get("rate", 16000)
            pcm = self._read_stream()
            if pcm is None:
                log.warning("sound clip cut short")
                return
            if self.on_audio:
                self.on_audio(pcm, int(rate))

        elif t == "audio":
            n, rate = msg.get("bytes"), msg.get("rate", 16000)
            if not isinstance(n, int) or n <= 0 or n > MAX_AUDIO_BYTES:
                return
            # ~1 s to send 3 s of sound at 921600 baud; allow plenty more
            pcm = self._read_exact(n, timeout=n / 16000 + 5)
            if pcm is None:
                log.warning("sound clip cut short")
                return
            if self.on_audio:
                self.on_audio(pcm, int(rate))

        elif t == "boot":
            self.firmware = msg.get("fw") if isinstance(msg.get("fw"), str) else None
            self.proto = msg["proto"] if isinstance(msg.get("proto"), int) else 1
            if self.on_boot:
                self.on_boot()
