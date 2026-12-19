"""Speech-to-text without the Whisper model: silence, cleaning and bad audio."""

import wave

import numpy as np
import pytest

from app import stt


class FakeModel:
    """Stands in for Whisper and remembers how it was called."""

    def __init__(self):
        self.calls = []

    def transcribe(self, sound, **kw):
        self.calls.append((sound, kw))
        return iter([type("S", (), {"text": " What is"})(), type("S", (), {"text": " 12x7? "})()]), None


@pytest.fixture
def model(monkeypatch):
    m = FakeModel()
    monkeypatch.setattr(stt, "_model", m)
    monkeypatch.setattr(stt, "silence_rms", stt.DEFAULT_SILENCE_RMS)
    return m


def tone(hz, volume, sec=3.0, rate=stt.RATE):
    return volume * np.sin(2 * np.pi * hz * np.arange(int(sec * rate)) / rate)


def pcm(sound):
    return (sound * 32767).astype("<i2").tobytes()


def noise(volume):
    return np.random.default_rng(1).normal(0, volume, stt.RATE * 3)


@pytest.mark.parametrize("clip", [
    b"", bytes(1), bytes(96000), pcm(noise(0.0005)), pcm(tone(300, 0.001)),
], ids=["empty", "half a sample", "zeros", "faint noise", "faint tone"])
def test_silent_clip_gives_empty_text(model, clip):
    assert stt.transcribe(clip) == ""
    assert model.calls == []      # Whisper is never asked


def test_loud_hum_alone_is_silence(model):
    hum = tone(50, 0.2) + tone(100, 0.1) + tone(150, 0.05)
    assert stt.transcribe(pcm(hum)) == ""


def test_short_word_in_a_quiet_clip_is_not_silence(model):
    sound = np.zeros(stt.RATE * 3)
    sound[16000:20800] = tone(300, 0.2, sec=0.3)
    assert stt.transcribe(pcm(sound)) == "What is 12x7?"


def test_whisper_gets_the_planned_settings(model):
    stt.transcribe(pcm(tone(300, 0.2)))
    (_, kw), = model.calls
    assert kw["beam_size"] == 1
    assert kw["initial_prompt"] == (
        "Dost, Saathi, study mode, weather, plus, minus, times, divided by, happy, sad, sleepy, "
        "angry, joke, play, pause, Spotify, deadlines, attendance, GPA")


def test_volume_is_evened_out(model):
    stt.transcribe(pcm(tone(300, 0.02)))
    stt.transcribe(pcm(tone(300, 0.8)))
    quiet, loud = (stt.loudness(sound) for sound, _ in model.calls)
    assert quiet == pytest.approx(stt.TARGET_RMS, rel=0.05)
    assert loud == pytest.approx(stt.TARGET_RMS, rel=0.05)


def test_hum_is_removed_and_voice_kept():
    clean = stt.remove_hum((tone(50, 0.2) + tone(300, 0.2)).astype(np.float32))
    spectrum = np.abs(np.fft.rfft(clean))
    assert spectrum[50 * 3] < spectrum[300 * 3] / 1000
    assert stt.loudness(clean) == pytest.approx(0.2 / np.sqrt(2), rel=0.05)


def test_wav_file_is_converted_to_16k_mono(model, tmp_path):
    path = tmp_path / "stereo.wav"
    mono = (tone(300, 0.2, rate=44100) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(np.column_stack([mono, mono]).tobytes())
    assert stt.transcribe(str(path)) == "What is 12x7?"
    sound, _ = model.calls[0]
    assert len(sound) == pytest.approx(stt.RATE * 3, rel=0.01)


def test_unreadable_audio_raises_value_error(model, tmp_path):
    bad = tmp_path / "bad.wav"
    bad.write_text("this is not sound")
    for path in (bad, tmp_path / "missing.wav"):
        with pytest.raises(ValueError):
            stt.transcribe(str(path))


@pytest.mark.parametrize("heard, fixed", [
    ("Those play baby shark.", "Dost, play baby shark."),
    ("Those, what's the weather?", "Dost, what's the weather?"),
    ("Dose tell me a joke", "Dost, tell me a joke"),
    ("Hi, Those how are you?", "Hi, Dost, how are you?"),
    ("hey toast play Julia", "hey Dost, play Julia"),
    ("Dost, play baby shark", "Dost, play baby shark"),          # heard right: unchanged
    ("Play those songs again", "Play those songs again"),        # not at the start
    ("Those.", "Those."),                                        # nothing after it
    ("Thousand times two", "Thousand times two"),                # only whole words
])
def test_misheard_name_at_the_start_is_fixed(heard, fixed):
    assert stt.fix_name(heard) == fixed


def test_a_fixed_name_makes_a_music_command_work():
    from app import spotify
    assert spotify.parse_command("Those play baby shark.") is None
    assert spotify.parse_command(stt.fix_name("Those play baby shark.")) == "play:baby shark"
