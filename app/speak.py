"""The Windows voice. Dost uses it when no better voice is installed (app/voice.py decides
and gives it Dost's character). speak() still works on its own, as it did before V3.

Contract: speak(text) -> None

Dost's voice: the Windows voice is saved to a sound file, then pitched up (cute) and
given a faint metallic buzz (a little robotic) before it is played. The amounts are in
config.yaml (speak:); with "effect: false" the plain Windows voice is used.
"""

from __future__ import annotations

import io
import logging
import sys
import tempfile
import threading
import wave
from pathlib import Path

import numpy as np

log = logging.getLogger("dost.speak")

_lock = threading.Lock()    # one sentence at a time

# overwritten from config.yaml by configure()
SETTINGS = {
    "effect": True,
    "voice": "Zira",        # part of the Windows voice name; the first voice if not found
    "rate": 165,            # words per minute before the pitch change (it speeds speech up)
    "pitch": 1.2,           # 1.0 = unchanged; higher = smaller, cuter voice
    "robot": 0.22,          # 0 = none; how much metallic buzz is mixed in
    "robot_hz": 55,         # the buzz frequency
    "volume": 0.9,
}


def configure(cfg: dict | None):
    if cfg:
        SETTINGS.update(cfg)


def speak(text: str) -> None:
    """Laptop reads the text aloud. Returns when it has finished; a failure (no
    voice, no speakers) is logged and never raised."""
    if not text or not text.strip():
        return
    with _lock:
        try:
            if SETTINGS["effect"] and sys.platform == "win32":
                _say_with_effect(text)
            else:
                _say(text)
        except Exception as e:  # noqa: BLE001 - the answer is still on Dost's screen
            log.warning("could not speak: %s", e)


# ---------------------------------------------------------------------------
# The voice effect
# ---------------------------------------------------------------------------

def dost_voice(samples: np.ndarray, rate: int, pitch: float, robot: float,
               robot_hz: float, volume: float) -> tuple[np.ndarray, int]:
    """Mono 16-bit samples -> (samples, playback rate) in Dost's voice.

    Pitch: the sound is played back faster, which raises the voice like a small
    character's. Robot: a little ring modulation, the classic metallic robot sound."""
    x = samples.astype(np.float32) / 32768.0
    if robot > 0:
        t = np.arange(len(x), dtype=np.float32) / rate
        x = (1 - robot) * x + robot * x * np.sin(2 * np.pi * robot_hz * t)
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    if peak > 0:
        x = x / peak * volume
    out = np.clip(x * 32767, -32768, 32767).astype("<i2")
    return out, int(round(rate * pitch))


def _wav_bytes(samples: np.ndarray, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())
    return buf.getvalue()


def _read_mono(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        rate, channels, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        data = w.readframes(w.getnframes())
    if width != 2:
        raise ValueError(f"unexpected sample width {width}")
    samples = np.frombuffer(data, dtype="<i2")
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1).astype("<i2")
    return samples, rate


# ---------------------------------------------------------------------------
# Windows voice
# ---------------------------------------------------------------------------

def _engine(voice: str | None = None):
    import pyttsx3

    engine = pyttsx3.init()
    want = (SETTINGS.get("voice") if voice is None else voice or "").lower()
    if want:
        for v in engine.getProperty("voices"):
            if want in v.name.lower():
                engine.setProperty("voice", v.id)
                break
    return engine


def render(text: str, voice: str, rate: int) -> tuple[np.ndarray, int]:
    """The plain Windows voice as sound: (16-bit mono samples, sample rate)."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "say.wav"

        def run():
            engine = _engine(voice)
            try:
                engine.setProperty("rate", rate)
                engine.save_to_file(text, str(path))
                engine.runAndWait()
            finally:
                engine.stop()
                del engine              # released before COM is closed
        _with_com(run)
        return _read_mono(path)


def _with_com(fn):
    windows = sys.platform == "win32"
    if windows:
        import pythoncom            # comes with pyttsx3; each thread must do this

        pythoncom.CoInitialize()
    try:
        return fn()
    finally:
        if windows:
            pythoncom.CoUninitialize()


def _say(text: str) -> None:
    def run():
        engine = _engine()
        try:
            engine.say(text)
            engine.runAndWait()
        finally:
            engine.stop()
            del engine              # released before COM is closed
    _with_com(run)


def _say_with_effect(text: str) -> None:
    import winsound

    samples, rate = render(text, SETTINGS["voice"], SETTINGS["rate"])
    out, out_rate = dost_voice(samples, rate, SETTINGS["pitch"], SETTINGS["robot"],
                               SETTINGS["robot_hz"], SETTINGS["volume"])
    winsound.PlaySound(_wav_bytes(out, out_rate), winsound.SND_MEMORY)
