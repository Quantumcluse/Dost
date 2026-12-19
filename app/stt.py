"""Speech-to-text (plan section 8, step 1).

faster-whisper base.en on the CPU. The sound is cleaned first: the hum is removed
and the volume is evened out. An almost silent clip gives "" and Dost then replies
"I didn't hear anything".

Contract: transcribe(audio) -> str
"""

from __future__ import annotations

import logging
import os
import re
import threading
from io import BytesIO

import numpy as np

log = logging.getLogger("dost.stt")

RATE = 16000
DEFAULT_MODEL = "base.en"       # too slow? tiny.en (config.yaml)
HINTS = ("Dost, Saathi, study mode, weather, plus, minus, times, divided by, happy, sad, sleepy, angry, "
         "joke, play, pause, Spotify, deadlines, attendance, GPA")

# What Whisper often writes when you start with his name. Only at the start of a sentence
# (after a "hi" or "hey"), where his name is far more likely than these words.
_MISHEARD_NAME = re.compile(
    r"^((?:hey|hi|hello|ok(?:ay)?)[\s,]+)?(?:those|dose|doze|dust|toast|thost|dosed|doast)\b[,.!]?\s*",
    re.I)

HUM_HZ = (100, 150)             # overtones of the 50 Hz mains hum (50 is below the cut)
LOW_CUT_HZ = 80                 # nothing in a voice is below this
FRAME = RATE * 30 // 1000       # 30 ms, for measuring loudness
DEFAULT_SILENCE_RMS = 0.003     # 0..1; loudest parts below this mean "almost silent"
TARGET_RMS = 0.1                # volume after levelling

silence_rms = DEFAULT_SILENCE_RMS
_model = None
_model_name = DEFAULT_MODEL
_model_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Reading the sound
# ---------------------------------------------------------------------------

def wav_to_pcm(source) -> bytes:
    """WAV file (path or bytes) -> 16-bit mono PCM bytes at 16000 Hz.
    Raises ValueError if it can't be read."""
    from faster_whisper.audio import decode_audio

    if isinstance(source, (bytes, bytearray)):
        source = BytesIO(source)
    else:
        source = os.fspath(source)
    try:
        sound = decode_audio(source, sampling_rate=RATE)
    except Exception as e:  # noqa: BLE001 - the decoder has many error types
        raise ValueError(f"not a readable WAV file: {e}") from e
    return (np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes()


def _to_float(audio) -> np.ndarray:
    pcm = bytes(audio) if isinstance(audio, (bytes, bytearray)) else wav_to_pcm(audio)
    pcm = pcm[: len(pcm) // 2 * 2]     # a cut clip can end in half a sample
    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768


# ---------------------------------------------------------------------------
# Cleaning the sound
# ---------------------------------------------------------------------------

def remove_hum(sound: np.ndarray) -> np.ndarray:
    """Cuts everything below a voice and narrow bands at the hum frequencies."""
    if not len(sound):
        return sound
    spectrum = np.fft.rfft(sound)
    freqs = np.fft.rfftfreq(len(sound), 1 / RATE)
    spectrum[freqs < LOW_CUT_HZ] = 0
    for hz in HUM_HZ:
        spectrum[np.abs(freqs - hz) <= 2] = 0
    return np.fft.irfft(spectrum, len(sound)).astype(np.float32)


def loudness(sound: np.ndarray) -> float:
    """RMS of the loudest parts (95th percentile of 30 ms frames), so a short word in
    a long quiet clip still counts and one click does not."""
    n = len(sound) // FRAME
    if n == 0:
        return float(np.sqrt(np.mean(sound ** 2))) if len(sound) else 0.0
    frames = sound[: n * FRAME].reshape(n, FRAME)
    return float(np.percentile(np.sqrt(np.mean(frames ** 2, axis=1)), 95))


def level(sound: np.ndarray) -> np.ndarray:
    """Evens out the volume between clips."""
    loud = loudness(sound)
    if loud == 0:
        return sound
    return np.clip(sound * (TARGET_RMS / loud), -1, 1)


# ---------------------------------------------------------------------------
# Whisper
# ---------------------------------------------------------------------------

def load(model: str = DEFAULT_MODEL, silence: float = DEFAULT_SILENCE_RMS):
    """Loads the model once. Called at program start."""
    global _model, _model_name, silence_rms
    from faster_whisper import WhisperModel

    with _model_lock:
        silence_rms = silence
        if _model is None or model != _model_name:
            try:    # already downloaded: don't ask the internet at every start
                _model = WhisperModel(model, device="cpu", compute_type="int8", local_files_only=True)
            except Exception:  # noqa: BLE001 - not there, or only half
                _model = WhisperModel(model, device="cpu", compute_type="int8")
            _model_name = model
        return _model


def is_loaded() -> bool:
    return _model is not None


def transcribe(audio) -> str:
    """audio: path to a WAV file, or raw 16-bit mono PCM bytes at 16000 Hz.
    Returns the words heard, or "" if the clip is almost silent."""
    if not audio:
        return ""
    sound = remove_hum(_to_float(audio))
    if loudness(sound) < silence_rms:
        log.info("clip is almost silent")
        return ""
    model = _model or load(_model_name, silence_rms)
    segments, _ = model.transcribe(level(sound), language="en", beam_size=1,
                                   initial_prompt=HINTS)
    return fix_name(" ".join(s.text.strip() for s in segments).strip())


def fix_name(text: str) -> str:
    """'Those play baby shark' -> 'Dost, play baby shark'. Whisper hears 'Dost' as 'Those'
    and similar words, and then commands that start with his name aren't understood."""
    m = _MISHEARD_NAME.match(text)
    if not m or m.end() == len(text):          # "Those." on its own: leave it
        return text
    return (m.group(1) or "") + "Dost, " + text[m.end():]


# ---------------------------------------------------------------------------
# Laptop mic (also the backup if Dost's own mic is noisy or dead)
# ---------------------------------------------------------------------------

def record_laptop_mic(sec: int = 3, device: str | None = None) -> bytes:
    """Records from the laptop mic -> 16-bit mono PCM bytes at 16000 Hz."""
    import sounddevice as sd

    sound = sd.rec(int(sec * RATE), samplerate=RATE, channels=1, dtype="int16",
                   device=device or None)
    sd.wait()
    return sound.tobytes()
