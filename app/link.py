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


# ---------------------------------------------------------------------------
# Pure helpers (tested in tests/test_messages.py)
# ---------------------------------------------------------------------------

def parse_line(raw: bytes | str) -> dict | None:
    """One line from Dost -> message dict, or None if it is not a valid message."""
    if isinstance(raw, bytes):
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

    temp = _number(msg.get("temp"))
    if temp is None or not (limits["temp_min"] <= temp <= limits["temp_max"]):
        temp, ok = last_good.get("temp"), False

    hum = _number(msg.get("hum"))
    if hum is None or not (limits["hum_min"] <= hum <= limits["hum_max"]):
        hum, ok = last_good.get("hum"), False

    light = _number(msg.get("light"))
    if light is None:
        light, ok = last_good.get("light"), False
    else:
        light = int(light)

    return {"temp": temp, "hum": hum, "light": light, "ok": ok}


def encode(cmd: dict) -> bytes:
    """Command dict -> one JSON line."""
    return (json.dumps(cmd, separators=(",", ":")) + "\n").encode("utf-8")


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
    on_reading(reading_dict), on_touch(), on_audio(pcm_bytes, rate), on_boot()."""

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

    # ----- opening -----

    def _open_serial(self):
        import serial

        port = self.port or find_port()
        if port is None:
            raise OSError("Dost not found on any COM port")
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
            self.connected = True
        log.info("connected to Dost")
        return True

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

    def _handle(self, line: bytes):
        msg = parse_line(line)
        if msg is None:
            return  # boot noise or a broken line
        t = msg["t"]

        if t == "s":
            reading = clean_reading(msg, self.last_reading, self.limits)
            self.last_reading = reading
            if self.on_reading:
                self.on_reading(reading)

        elif t == "ack":
            cmd_id = msg.get("id")
            if isinstance(cmd_id, int):
                with self._ack_cond:
                    self._acks[cmd_id] = time.monotonic()
                    self._ack_cond.notify_all()

        elif t == "touch":
            if self.on_touch:
                self.on_touch()

        elif t == "audio":
            n, rate = msg.get("bytes"), msg.get("rate", 16000)
            if not isinstance(n, int) or n <= 0 or n > 16000 * 2 * 10:
                return
            # ~1 s to send 3 s of sound at 921600 baud; allow plenty more
            pcm = self._read_exact(n, timeout=n / 16000 + 5)
            if pcm is None:
                log.warning("sound clip cut short")
                return
            if self.on_audio:
                self.on_audio(pcm, int(rate))

        elif t == "boot":
            if self.on_boot:
                self.on_boot()
