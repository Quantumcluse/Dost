"""Hearing the beat (app/beat.py), on made-up sound: nothing is played aloud."""

import numpy as np
import pytest

from app import beat

R = beat.RATE


def clicks(bpm, seconds=8.0, first=0.13, noise=0.02, seed=1):
    """A drum-like click on every beat, the first at `first` seconds, over a little noise."""
    rng = np.random.default_rng(seed)
    x = rng.normal(0, noise, int(seconds * R)).astype(np.float32)
    hit = np.exp(-np.arange(int(0.05 * R)) / (0.008 * R)) * rng.normal(0, 1, int(0.05 * R))
    t = first
    while t < seconds - 0.06:
        i = int(t * R)
        x[i:i + len(hit)] += hit
        t += 60 / bpm
    return x


@pytest.mark.parametrize("bpm", [75, 92, 120, 128, 140, 170])
def test_tempo_of_clicks(bpm):
    found = beat.tempo(clicks(bpm))
    assert found is not None
    got, last, sure = found
    assert abs(got - bpm) / bpm < 0.03, got
    assert sure >= beat.SURE
    # the last beat it reports falls on a click
    period = 60 / bpm
    off = ((last - 0.13) / period) % 1
    assert min(off, 1 - off) * period < 0.05, (last, off)


def test_a_beat_with_offbeat_hats():
    x = clicks(110) + 0.4 * clicks(110, first=0.13 + 60 / 110 / 2, seed=2)
    got, _, _ = beat.tempo(x)
    assert abs(got - 110) < 3, got                     # not the hats' 220, not 1.5 beats


def test_no_beat_in_noise_or_silence():
    rng = np.random.default_rng(3)
    assert beat.tempo(rng.normal(0, 0.3, 8 * R).astype(np.float32)) is None
    assert beat.tempo(np.zeros(8 * R, dtype=np.float32)) is None
    assert beat.tempo(np.zeros(100, dtype=np.float32)) is None


def test_listener_only_tells_changes():
    told = []
    lis = beat.Listener(told.append, lambda: "off")
    lis._set({"bpm": 120.0, "at": 10.0, "confidence": 0.6})
    lis._set({"bpm": 120.3, "at": 10.01, "confidence": 0.7})     # the same beat
    lis._set({"bpm": 128.0, "at": 11.0, "confidence": 0.6})
    lis._set(None)
    lis._set(None)
    assert [b and b["bpm"] for b in told] == [120.0, 128.0, None]


def test_a_drummer_who_isnt_exact():
    rng = np.random.default_rng(7)
    x = rng.normal(0, 0.02, 8 * R).astype(np.float32)
    hit = np.exp(-np.arange(int(0.05 * R)) / (0.008 * R)) * rng.normal(0, 1, int(0.05 * R))
    for n in range(int(8 / (60 / 100)) - 1):
        i = int((0.1 + n * 0.6 + rng.uniform(-0.01, 0.01)) * R)
        x[i:i + len(hit)] += hit * rng.uniform(0.6, 1.0)
    got, _, _ = beat.tempo(x)
    assert abs(got - 100) < 3, got


def test_a_later_beat_of_the_same_song_is_the_same_beat():
    told = []
    lis = beat.Listener(told.append, lambda: "off")
    lis._set({"bpm": 120.0, "at": 10.0, "confidence": 0.6})
    lis._set({"bpm": 120.2, "at": 14.01, "confidence": 0.6})      # 8 beats later
    lis._set({"bpm": 120.0, "at": 14.25, "confidence": 0.6})      # half a beat off: new
    assert [b["at"] for b in told] == [10.0, 14.25]
