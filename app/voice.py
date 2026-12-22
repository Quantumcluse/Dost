"""Dost's voice: which engine speaks, how a line is delivered, and playing it.

    text + style -> engine (Kitten TTS, or the Windows voice) -> character -> speakers

The character is what makes him Dost, whatever the engine: the sound is resampled, which
makes the whole voice smaller and younger and not just higher (the engine talks slower to
make up for the time), then gets a faint metallic layer and sometimes a chirp in front.

Playback happens here, not in the engine, so it can be stopped at once, the program knows
when it really starts and ends, and the avatar's mouth can follow the loudness.

Finished lines are kept in data/voice_cache, so fixed ones (greetings, jokes) start at once.
"""

from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
import wave
from math import gcd
from pathlib import Path
from typing import Callable

import numpy as np

from app import speak

log = logging.getLogger("dost.voice")

RATE = 24000            # everything is turned into this before playing
STEP_S = 0.05           # one loudness value for the mouth per step
CACHE_FILES = 400
VERSION = 3             # change it when the sound of the character changes
CATCH_UP = 0.02         # gap between chirp and words

# style -> speed, pitch change, pause at the end, chirp in front, chirp behind
STYLES = {
    "answer":    (1.00, 1.00, 0.0, None, None),
    "greeting":  (1.05, 1.03, 0.0, "hello", None),
    "joke":      (0.94, 1.00, 0.1, None, None),
    "punchline": (1.04, 1.04, 0.0, None, "giggle"),
    "music":     (0.98, 1.00, 0.0, "note", None),
    "notice":    (1.00, 1.02, 0.0, "ding", None),
    "sorry":     (0.93, 0.97, 0.0, "down", None),
    "sleepy":    (0.86, 0.95, 0.0, None, None),
}


# ---------------------------------------------------------------------------
# Sound (pure functions)
# ---------------------------------------------------------------------------

def resample(x: np.ndarray, from_rate: int, to_rate: int) -> np.ndarray:
    if from_rate == to_rate or not len(x):
        return x.astype(np.float32)
    from scipy.signal import resample_poly

    g = gcd(int(from_rate), int(to_rate))
    return resample_poly(x, to_rate // g, from_rate // g).astype(np.float32)


def character(x: np.ndarray, rate: int, pitch: float, robot: float, robot_hz: float) -> np.ndarray:
    """Any voice -> Dost's, at RATE. The engine must have spoken `pitch` times too slowly."""
    # reading the samples faster raises pitch and resonances together: a smaller head
    x = resample(x, round(rate * pitch / 50) * 50, RATE)
    if not len(x):
        return x
    if robot > 0:
        t = np.arange(len(x), dtype=np.float32) / RATE
        ring = x * np.sin(2 * np.pi * robot_hz * t)
        delay = int(0.007 * RATE)       # a very short echo: a voice in a small metal box
        box = np.concatenate([np.zeros(delay, np.float32), x[:-delay]]) if len(x) > delay else x
        x = (1 - robot) * x + robot * ring + 0.8 * robot * box
    peak = float(np.max(np.abs(x)))
    return (x / peak * 0.95).astype(np.float32) if peak > 0 else x


def chirp(name: str) -> np.ndarray:
    """Dost's own little sounds: (from Hz, to Hz, seconds, pause after) notes."""
    notes = {
        "hello":  [(700, 1050, 0.07, 0.03), (1050, 1500, 0.09, 0.05)],
        "down":   [(900, 620, 0.12, 0.05)],
        "ding":   [(1318, 1318, 0.09, 0.04), (1760, 1760, 0.16, 0.06)],
        "note":   [(988, 988, 0.07, 0.02), (1318, 1318, 0.10, 0.05)],
        "giggle": [(900, 1250, 0.06, 0.03), (1000, 1350, 0.06, 0.03), (900, 1250, 0.06, 0.03),
                   (1050, 1500, 0.08, 0.02)],
    }[name]
    parts = []
    for low, high, sec, pause in notes:
        n = int(sec * RATE)
        freq = np.linspace(low, high, n)
        phase = 2 * np.pi * np.cumsum(freq) / RATE
        wave_ = np.sin(phase) + 0.25 * np.sin(2 * phase)
        parts += [0.28 * wave_ * np.sin(np.linspace(0, np.pi, n)) ** 0.6, np.zeros(int(pause * RATE))]
    return np.concatenate(parts).astype(np.float32)


def loudness(x: np.ndarray) -> list[float]:
    """0..1 for every STEP_S, for the mouth."""
    n = int(STEP_S * RATE)
    if not len(x):
        return []
    x = np.pad(x, (0, -len(x) % n))
    rms = np.sqrt(np.mean(x.reshape(-1, n) ** 2, axis=1))
    top = float(np.percentile(rms, 95)) or 1.0
    return [round(float(v), 2) for v in np.clip(rms / top, 0, 1)]


def talk_spans(loud: list[float], step_s: float = STEP_S, level: float = 0.12,
               gap_s: float = 0.18, shortest_s: float = 0.1) -> list[tuple[float, float]]:
    """When the voice is really sounding, as (start, seconds): the mouth on the desk moves then
    and rests in the pauses. Gaps shorter than gap_s (between words) don't close it."""
    spans: list[list[float]] = []
    for i, v in enumerate(loud):
        if v < level:
            continue
        t = i * step_s
        if spans and t - (spans[-1][0] + spans[-1][1]) <= gap_s:
            spans[-1][1] = t + step_s - spans[-1][0]
        else:
            spans.append([t, step_s])
    return [(round(a, 3), round(d, 3)) for a, d in spans if d >= shortest_s]


def trim(x: np.ndarray, rate: int) -> np.ndarray:
    """Without the silence most engines put around a sentence."""
    loud = np.flatnonzero(np.abs(x) > 0.01 * (np.max(np.abs(x)) if len(x) else 0))
    if not len(loud):
        return x
    edge = int(0.03 * rate)
    return x[max(0, loud[0] - edge): loud[-1] + 2 * edge]


# ---------------------------------------------------------------------------
# Engines: synth(text, speed) -> (samples -1..1, rate)
# ---------------------------------------------------------------------------

class WindowsVoice:
    """Part of Windows; always there."""

    name = "windows"
    label = "Windows voice"
    quick = True        # fast enough that nothing needs preparing

    def __init__(self, cfg: dict):
        self.cfg = cfg

    @property
    def key(self) -> str:
        return f"windows-{self.cfg.get('windows_voice')}"

    def synth(self, text: str, speed: float) -> tuple[np.ndarray, int]:
        samples, rate = speak.render(text, self.cfg.get("windows_voice") or "", round(198 * speed))
        return samples.astype(np.float32) / 32768, rate


class KittenVoice:
    """Kitten TTS nano 0.8 (Apache 2.0), a small neural voice that runs on the processor.

    Chosen by measuring on our laptop (docs/V3_STATUS.md): its voice "Leo" has the pitch of a
    real boy, and a sentence takes about half a second. Needs the files that
    `python app/get_voice.py` puts in models/kitten-nano-0.8."""

    name = "kitten"
    label = "Dost's own voice"
    quick = False
    folder = "kitten-nano-0.8"
    model = "kitten_tts_nano_v0_8.onnx"
    rate = 24000
    pace = 1.38             # this voice is slow by nature; 1.0 should be a normal pace
    tail = 5000             # samples of noise the model adds at the end

    _pad, _end = 0, 10
    _symbols = ("$;:,.!?¡¿—…\"«»\"\" ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
                "ɑɐɒæɓʙβɔɕçɗɖðʤəɘɚɛɜɝɞɟʄɡɠɢʛɦɧħɥʜɨɪʝɭɬɫɮʟɱɯɰŋɳɲɴøɵɸθœɶʘɹɺɾɻʀʁɽʂʃʈʧʉʊʋⱱʌɣɤʍχʎʏʑʐʒʔʡʕ"
                "ʢǀǁǂǃˈˌːˑʼʴʰʱʲʷˠˤ˞↓↑→↗↘'̩'ᵻ")

    def __init__(self, cfg: dict, models: Path, voice: str = "expr-voice-5-m"):
        self.cfg = cfg
        self.path = models / self.folder
        self.voice = voice
        self.key = f"{self.folder}-{voice}"
        self._ids = {c: i for i, c in enumerate(self._symbols)}
        self._session = None
        self._styles = None
        self._phonemizer = None

    def usable(self) -> bool:
        from importlib.util import find_spec
        return (self.path / self.model).is_file() and (self.path / "voices.npz").is_file() and \
            all(find_spec(m) for m in ("onnxruntime", "phonemizer", "espeakng_loader"))

    def _load(self):
        import espeakng_loader
        import onnxruntime as ort
        from phonemizer.backend import EspeakBackend
        from phonemizer.backend.espeak.wrapper import EspeakWrapper

        EspeakWrapper.set_library(espeakng_loader.get_library_path())
        EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
        quiet = logging.getLogger("dost.phonemizer")
        quiet.setLevel(logging.ERROR)       # it warns about every number it spells out
        self._phonemizer = EspeakBackend("en-us", preserve_punctuation=True, with_stress=True,
                                         logger=quiet)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        self._styles = np.load(self.path / "voices.npz")[self.voice]
        self._session = ort.InferenceSession(str(self.path / self.model), options,
                                             providers=["CPUExecutionProvider"])

    def synth(self, text: str, speed: float) -> tuple[np.ndarray, int]:
        if self._session is None:
            self._load()
        sounds = " ".join(re.findall(r"\w+|[^\w\s]", self._phonemizer.phonemize([text])[0]))
        ids = [self._ids[c] for c in sounds if c in self._ids]
        if not ids:
            return np.zeros(0, np.float32), self.rate
        style = self._styles[min(len(text), len(self._styles) - 1)][None].astype(np.float32)
        out = self._session.run(None, {
            "input_ids": np.array([[self._pad, *ids, self._end, self._pad]], np.int64),
            "style": style,
            "speed": np.array([speed * self.pace], np.float32)})[0]
        return np.asarray(out, np.float32).squeeze()[:-self.tail], self.rate


def _engines(cfg: dict, models: Path) -> list:
    """The engines that can be used here, best first."""
    kitten = KittenVoice(cfg, models)
    return [*([kitten] if kitten.usable() else []), WindowsVoice(cfg)]


# ---------------------------------------------------------------------------
# Playing
# ---------------------------------------------------------------------------

def play(x: np.ndarray, volume: float, output: str | None, stop: threading.Event,
         started: Callable[[float], None] = lambda _delay: None) -> bool:
    """Plays until the end or until stop is set. True if it finished. started(delay) is called
    once the sound is on its way: it is heard delay seconds later, the speaker's own buffer."""
    import sounddevice as sd

    block = int(0.03 * RATE)
    with sd.OutputStream(samplerate=RATE, channels=1, dtype="float32", device=output or None,
                         latency="low") as out:
        for i in range(0, len(x), block):
            piece = x[i:i + block] * volume
            if stop.is_set():
                out.write((piece * np.linspace(1, 0, len(piece), dtype=np.float32))[:, None])
                return False
            out.write(piece[:, None].astype(np.float32))
            if i == 0:
                started(float(out.latency))
        out.write(np.zeros((int(0.05 * RATE), 1), np.float32))
    return True


def devices() -> dict:
    """Names of the speakers and microphones Windows offers, each once."""
    import sounddevice as sd

    out: dict = {"outputs": [], "inputs": []}
    api = sd.query_hostapis(sd.default.hostapi)
    for i in api["devices"]:
        d = sd.query_devices(i)
        for kind, channels in (("outputs", "max_output_channels"), ("inputs", "max_input_channels")):
            if d[channels] > 0 and d["name"] not in out[kind] and "Sound Mapper" not in d["name"]:
                out[kind].append(d["name"])
    return out


class Voice:
    """Speaks one line at a time on its own thread. A new line replaces a waiting one."""

    def __init__(self, cfg: dict, models: str | Path, cache: str | Path,
                 engines: list | None = None, player: Callable = play):
        self.cfg = cfg          # the live settings; read again for every line
        self.cache = Path(cache)
        self.player = player
        self._engines = _engines(cfg, Path(models)) if engines is None else engines
        self._failed: set[str] = set()

        self.on_start: Callable | None = None       # (text, seconds, loudness, step, heard in s)
        self.on_end: Callable | None = None         # (finished)
        self.on_problem: Callable | None = None     # (sentence)

        self._cond = threading.Condition()
        self._job: tuple | None = None
        self._working = False
        self._stop = threading.Event()
        self._closed = False
        self._render_lock = threading.Lock()
        self._to_prepare: list[tuple[str, str]] = []
        self._worker: threading.Thread | None = None

    # ----- for the rest of the program -----

    def say(self, text: str, style: str = "answer") -> None:
        self._put(("say", text.strip(), style if style in STYLES else "answer"))

    def chirp(self, name: str) -> None:
        self._put(("chirp", name, ""))

    def stop(self) -> None:
        """Stops talking; never waits."""
        with self._cond:
            self._job = None
            self._stop.set()

    @property
    def busy(self) -> bool:
        """Talking, or about to."""
        return self._working or self._job is not None

    def prepare(self, lines: list[tuple[str, str]]) -> None:
        """Renders fixed (text, style) lines in the background, so they start at once."""
        self._to_prepare = list(lines)
        threading.Thread(target=self._prepare, args=(self._to_prepare,), name="dost-prepare",
                         daemon=True).start()

    def configure(self) -> None:
        """The settings changed: the prepared lines need the new sound."""
        if self._to_prepare:
            self.prepare(self._to_prepare)

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._job = None
            self._stop.set()
            self._cond.notify_all()
        if self._worker:
            self._worker.join(timeout=2)

    def info(self) -> dict:
        usable = self._usable()         # the one that speaks is first
        return {"engine": usable[0].name if usable else None,
                "label": usable[0].label if usable else "no voice",
                "available": [{"name": e.name, "label": e.label} for e in self._engines]}

    # ----- inside -----

    def _usable(self) -> list:
        want = self.cfg.get("engine", "auto")
        good = [e for e in self._engines if e.name not in self._failed]
        return sorted(good, key=lambda e: e.name != want) if want != "auto" else good

    def _put(self, job: tuple) -> None:
        with self._cond:
            if self._closed:
                return
            self._stop.set()            # whatever is playing makes room
            self._job = job
            if self._worker is None:
                self._worker = threading.Thread(target=self._run, name="dost-speak", daemon=True)
                self._worker.start()
            self._cond.notify_all()

    def _run(self) -> None:
        while True:
            with self._cond:
                while self._job is None and not self._closed:
                    self._cond.wait()
                if self._closed:
                    return
                job, self._job = self._job, None
                self._stop.clear()
                self._working = True
            try:
                self._do(*job)
            except Exception as e:  # noqa: BLE001 - the answer is still on the screen
                log.warning("could not speak: %s", e)
                if self.on_problem:
                    self.on_problem("I can't make a sound. Is a speaker connected and switched on?")
            finally:
                self._working = False

    def _do(self, kind: str, text: str, style: str) -> None:
        volume = self.cfg["volume"]
        if kind == "chirp":
            self.player(chirp(text), volume, self.cfg.get("output"), self._stop, lambda _delay: None)
            return
        x = self.render(text, style)
        if self._stop.is_set() or not len(x):
            return
        def started(delay_s: float = 0.0):
            # heard delay_s from now, and later still on speakers that hide their delay (Bluetooth)
            if self.on_start:
                hidden = max(0.0, float(self.cfg.get("mouth_delay_ms", 0))) / 1000
                self.on_start(text, len(x) / RATE, loudness(x), STEP_S, delay_s + hidden)

        finished = False
        try:
            finished = self.player(x, volume, self.cfg.get("output"), self._stop, started)
        finally:
            if self.on_end:
                self.on_end(finished)

    def render(self, text: str, style: str = "answer") -> np.ndarray:
        """A line in Dost's voice, from the cache if it was made before."""
        last: Exception | None = None
        for engine in self._usable():
            path = self._path(engine, text, style)
            cached = _read(path)
            if cached is not None:
                return cached
            try:
                with self._render_lock:
                    x = self._make(engine, text, style)
            except Exception as e:  # noqa: BLE001 - the next engine may work
                log.warning("%s failed, trying the next voice: %s", engine.label, e)
                self._failed.add(engine.name)
                last = e
                continue
            self._keep(path, x)
            return x
        raise RuntimeError(f"no voice works: {last}")

    def _make(self, engine, text: str, style: str) -> np.ndarray:
        speed, higher, pause, before, after = STYLES[style]
        pitch = self.cfg["pitch"] * higher
        x, rate = engine.synth(text, self.cfg["speed"] * speed / pitch)
        x = character(trim(x, rate), rate, pitch, self.cfg["robot"], self.cfg["robot_hz"])
        parts = [x, np.zeros(int(pause * RATE), np.float32)]
        if self.cfg["chirps"]:
            gap = np.zeros(int(CATCH_UP * RATE), np.float32)
            if before:
                parts = [chirp(before), gap, *parts]
            if after:
                parts += [gap, chirp(after)]
        return np.concatenate(parts)

    def _path(self, engine, text: str, style: str) -> Path:
        c = self.cfg
        key = "|".join(map(str, (VERSION, engine.key, text, style, c["pitch"], c["robot"],
                                 c["robot_hz"], c["speed"], c["chirps"])))
        return self.cache / f"{hashlib.sha1(key.encode()).hexdigest()[:20]}.wav"

    def _keep(self, path: Path, x: np.ndarray) -> None:
        try:
            self.cache.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(f".{threading.get_ident()}.tmp")
            with wave.open(str(tmp), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(RATE)
                w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
            tmp.replace(path)
            files = sorted(self.cache.glob("*.wav"), key=lambda p: p.stat().st_mtime)
            for old in files[:-CACHE_FILES]:
                old.unlink(missing_ok=True)
        except OSError as e:
            log.info("voice cache not written: %s", e)

    def _prepare(self, lines: list[tuple[str, str]]) -> None:
        engine = next(iter(self._usable()), None)
        if engine is None or engine.quick:
            return
        for text, style in lines:
            while self.busy and not self._closed:
                time.sleep(0.2)         # what he says now goes first
            if self._closed or lines is not self._to_prepare:
                return
            if not self._path(engine, text, style).exists():
                try:
                    self.render(text, style)
                except Exception:  # noqa: BLE001
                    return
        log.info("%d fixed lines are ready to be spoken", len(lines))


def silent_voice(cfg: dict) -> Voice:
    """A voice that takes as long as speaking would, without a sound: for --mute and tests."""
    class Silence:
        name, label, quick, key = "silent", "silent", True, "silent"

        def synth(self, text, speed):
            n = int(RATE * (0.3 + 0.06 * len(text)) / speed)
            t = np.arange(n) / RATE
            return (0.5 * np.sin(2 * np.pi * 220 * t) * np.abs(np.sin(12 * t))).astype(np.float32), RATE

    def wait(x, _volume, _output, stop, started):
        started(0.0)
        return not stop.wait(len(x) / RATE)

    v = Voice(cfg, ".", ".", engines=[Silence()], player=wait)
    v._keep = lambda path, x: None
    return v


def _read(path: Path) -> np.ndarray | None:
    try:
        with wave.open(str(path), "rb") as w:
            return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32767
    except (OSError, EOFError, wave.Error):
        return None
