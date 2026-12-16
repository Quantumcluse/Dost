"""Dost's voice effect. Nothing is played: the sound is only computed."""

import numpy as np

from app import speak


def tone(sec=0.5, rate=22050):
    t = np.arange(int(sec * rate)) / rate
    return (0.5 * 32767 * np.sin(2 * np.pi * 200 * t)).astype("<i2"), rate


def test_pitch_plays_faster():
    x, rate = tone()
    out, out_rate = speak.dost_voice(x, rate, pitch=1.2, robot=0, robot_hz=55, volume=0.9)
    assert out_rate == round(rate * 1.2) and len(out) == len(x)


def test_robot_buzz_changes_the_sound_a_little():
    x, rate = tone()
    plain, _ = speak.dost_voice(x, rate, pitch=1, robot=0, robot_hz=55, volume=0.9)
    robot, _ = speak.dost_voice(x, rate, pitch=1, robot=0.22, robot_hz=55, volume=0.9)
    diff = np.abs(plain.astype(float) - robot).mean() / np.abs(plain.astype(float)).mean()
    assert 0.05 < diff < 0.6          # different, but still mostly the same voice


def test_volume_and_no_clipping():
    x, rate = tone()
    out, _ = speak.dost_voice(x, rate, pitch=1.2, robot=0.22, robot_hz=55, volume=0.9)
    assert out.dtype == np.dtype("<i2")
    assert abs(int(np.abs(out).max()) - int(0.9 * 32767)) <= 1


def test_silence_stays_silent():
    out, _ = speak.dost_voice(np.zeros(1000, "<i2"), 22050, 1.2, 0.22, 55, 0.9)
    assert not out.any()


def test_wav_round_trip(tmp_path):
    x, rate = tone(0.1)
    p = tmp_path / "a.wav"
    p.write_bytes(speak._wav_bytes(x, rate))
    back, back_rate = speak._read_mono(p)
    assert back_rate == rate and np.array_equal(back, x)


def test_config_is_used(monkeypatch):
    monkeypatch.setattr(speak, "SETTINGS", dict(speak.SETTINGS))
    speak.configure({"pitch": 1.3, "voice": "David"})
    assert speak.SETTINGS["pitch"] == 1.3 and speak.SETTINGS["voice"] == "David"
    assert speak.SETTINGS["robot"] == 0.22


def test_failure_is_never_raised(monkeypatch):
    def broken(text):
        raise OSError("no speakers")
    monkeypatch.setattr(speak, "_say_with_effect", broken)
    monkeypatch.setattr(speak, "_say", broken)
    speak.speak("hello")       # logged, not raised
