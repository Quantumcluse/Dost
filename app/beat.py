"""The beat of the song the laptop is playing, so Dost can bob to it.

Spotify no longer gives new apps the tempo of a song, so it is heard instead: while music plays,
what the laptop sends to its speakers is recorded (Windows loopback, through `soundcard`), a few
seconds at a time, at a low rate. From it come the tempo and when the beats fall. The sound is
only analysed in memory and never saved or sent anywhere.

When there is no clear beat (quiet, speech, no loopback device) there is no beat at all: Dost
then sways the way he always did, and nothing pretends to follow the music.
"""

from __future__ import annotations

import logging
import threading
import time

import numpy as np

log = logging.getLogger("dost.beat")

RATE = 11025            # plenty for the beat
FRAME = 512             # samples in one spectrum
HOP = 256               # 23 ms between spectra: 43 a second
WINDOW_S = 8.0          # this much sound for one estimate
EVERY_S = 2.0           # a new estimate this often
MIN_BPM, MAX_BPM = 70, 180
SURE = 0.32             # less clear than this: no beat


def onsets(samples: np.ndarray) -> np.ndarray:
    """How much new sound starts in each hop (spectral flux, log-compressed), one value per hop."""
    n = (len(samples) - FRAME) // HOP
    if n < 8:
        return np.zeros(0)
    idx = np.arange(FRAME)[None, :] + HOP * np.arange(n)[:, None]
    frames = samples[idx] * np.hanning(FRAME)
    mag = np.log1p(100 * np.abs(np.fft.rfft(frames, axis=1)))
    flux = np.maximum(0.0, np.diff(mag, axis=0)).sum(axis=1)
    flux = np.concatenate([[0.0], flux])
    flux -= np.convolve(flux, np.ones(16) / 16, mode="same")       # only what stands out locally
    return np.maximum(0.0, flux)


def tempo(samples: np.ndarray, rate: int = RATE) -> tuple[float, float, float] | None:
    """-> (bpm, seconds from the start of `samples` to the last beat in them, confidence 0..1),
    or None when there is no clear beat."""
    env = onsets(samples)
    if len(env) < 64 or env.std() < 1e-6:
        return None
    fps = rate / HOP
    # a beat seldom falls on a whole hop: widen each onset a little, so beats a fraction of a
    # hop apart still line up
    env = np.convolve(env, np.array([1, 2, 3, 2, 1]) / 9, mode="same")
    env = (env - env.mean()) / (env.std() + 1e-9)
    ac = np.correlate(env, env, mode="full")[len(env) - 1:]
    ac /= ac[0] + 1e-9
    lags = np.arange(len(ac))
    lo, hi = int(fps * 60 / MAX_BPM), int(fps * 60 / MIN_BPM) + 1
    if hi >= len(ac):
        return None
    bpm_of = 60 * fps / np.maximum(lags[lo:hi], 1)
    prefer = np.exp(-0.5 * (np.log2(bpm_of / 120) / 0.9) ** 2)     # people tap near 120
    # a beat also shows at twice its period: that helps the right one stand out
    double = np.array([ac[min(len(ac) - 2, 2 * k) - 1: min(len(ac) - 2, 2 * k) + 2].max() for k in lags[lo:hi]])
    score = (ac[lo:hi] + 0.5 * double) * prefer
    k = int(np.argmax(score))
    lag = lo + k
    # the peak between two lags, for a tempo between whole hops
    if 0 < k < len(score) - 1:
        a, b, c = score[k - 1], score[k], score[k + 1]
        lag = lag + 0.5 * (a - c) / (a - 2 * b + c + 1e-12)
    confidence = float(max(0.0, min(1.0, ac[lo + k])))
    if confidence < SURE:
        return None
    period = lag                                   # in hops
    # where the beats fall: the offset whose comb catches the most onsets
    comb = lambda o: env[np.round(np.arange(o, len(env) - 0.5, period)).astype(int)].sum()  # noqa: E731
    best = max(range(int(round(period))), key=comb)
    beats = np.arange(best, len(env), period)
    last = float(beats[-1]) * HOP / rate + FRAME / 2 / rate
    return float(60 * fps / period), last, confidence


class Listener:
    """Records the laptop's sound while music plays and keeps the latest beat."""

    def __init__(self, on_beat, wanted):
        """on_beat(beat dict or None) when it changes. wanted() -> "listen", "pause" (keep the
        beat, but don't record: Dost is talking, and his voice would be heard too) or "off"."""
        self.on_beat, self.wanted = on_beat, wanted
        self.beat: dict | None = None
        self.problem: str | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self):
        self._thread = threading.Thread(target=self._run, name="dost-beat", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _set(self, beat: dict | None):
        """Tells only a new beat: a later beat of the same tempo and phase is the same beat."""
        old = self.beat
        if beat and old and abs(beat["bpm"] - old["bpm"]) <= 1:
            period = 60 / old["bpm"]
            drift = ((beat["at"] - old["at"]) / period) % 1
            if min(drift, 1 - drift) * period <= 0.04:
                return
        if beat is None and old is None:
            return
        self.beat = beat
        self.on_beat(beat)

    def _run(self):
        try:
            import soundcard as sc
        except Exception as e:  # noqa: BLE001 - not installed, or no audio system
            self.problem = f"no loopback sound: {e}"
            log.info(self.problem)
            return
        while not self._stop.is_set():
            want = self.wanted()
            if want != "listen":
                if want == "off":
                    self._set(None)
                self._stop.wait(0.5)
                continue
            try:
                self._listen(sc)
            except Exception as e:  # noqa: BLE001 - the device went away, or can't be opened
                self.problem = str(e)
                log.info("beat listening stopped: %s", e)
                self._set(None)
                self._stop.wait(10.0)

    def _listen(self, sc):
        speaker = sc.default_speaker()
        mic = sc.get_microphone(id=str(speaker.name), include_loopback=True)
        step = RATE * 2 // 4                                     # half a second at a time
        keep = np.zeros(0, dtype=np.float32)
        last = 0.0
        with mic.recorder(samplerate=RATE * 4, channels=1, blocksize=1024) as rec:
            self.problem = None
            while not self._stop.is_set() and self.wanted() == "listen":
                block = rec.record(numframes=step * 4)[:, 0]
                ended = time.time()
                block = block[: len(block) // 4 * 4].reshape(-1, 4).mean(axis=1)    # to RATE
                keep = np.concatenate([keep, block.astype(np.float32)])[-int(WINDOW_S * RATE):]
                if ended - last < EVERY_S or len(keep) < WINDOW_S * RATE * 0.75:
                    continue
                last = ended
                start = ended - len(keep) / RATE                      # when the kept sound began
                found = tempo(keep)
                self._set({"bpm": round(found[0], 1), "at": round(start + found[1], 3),
                           "confidence": round(found[2], 2)} if found else None)
