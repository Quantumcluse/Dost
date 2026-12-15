"""Intent matcher (all-MiniLM-L6-v2). Sentences here are not copied from
intents.yaml, so they check that the matcher generalises."""

from pathlib import Path

import pytest
import yaml

from app import intent

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def matcher(cfg):
    return intent.load(ROOT / "app" / "intents.yaml", cfg["intent"]["model"])


def test_intents_file_has_15_to_20_examples_per_command():
    data = yaml.safe_load((ROOT / "app" / "intents.yaml").read_text(encoding="utf-8"))
    for command in ("weather", "math", "emotion", "room_status", "greeting"):
        assert 15 <= len(data[command]) <= 20, command
    assert len(data["unknown"]) >= 3
    assert set(data) <= set(intent.COMMANDS)


@pytest.mark.parametrize("text, command", [
    ("what's the weather?", "weather"),
    ("is it going to rain later", "weather"),
    ("how's it looking outside today", "weather"),
    ("hi dost", "greeting"),
    ("hello buddy", "greeting"),
    ("good night dost", "greeting"),
    ("how's the room?", "room_status"),
    ("what's the temperature in this room", "room_status"),
    ("is it humid in here", "room_status"),
    ("be happy", "emotion"),
    ("can you look sad for me", "emotion"),
    ("show a sleepy face", "emotion"),
])
def test_command_types(matcher, cfg, text, command):
    got, conf = matcher.classify(text)
    assert got == command, (text, got, conf)
    assert conf >= cfg["intent"]["confidence_min"]


@pytest.mark.parametrize("text", ["play music", "play some songs", "book a taxi"])
def test_unknown_requests(matcher, cfg, text):
    got, conf = matcher.classify(text)
    assert got == "unknown" or conf < cfg["intent"]["confidence_min"], (got, conf)


@pytest.mark.parametrize("text", ["", "   "])
def test_empty_text(matcher, text):
    assert matcher.classify(text) == ("unknown", 0.0)


def test_mumble_is_not_confident(matcher, cfg):
    got, conf = matcher.classify("mmm uhh hmm")
    assert got == "unknown" or conf < cfg["intent"]["confidence_min"]


def test_math_shortcut_gives_full_confidence(matcher):
    assert matcher.classify("what is 12 times 7") == ("math", 1.0)
    assert matcher.classify("twelve plus three") == ("math", 1.0)


def test_understand_math_answer(matcher):
    assert intent.understand("What is 12 times 7?") == ("math", 1.0, "12 x 7 = 84")
    command, _, answer = intent.understand("five divided by zero")
    assert (command, answer) == ("math", "can't do that")


def test_understand_emotion_answer(matcher):
    command, _, answer = intent.understand("be sad")
    assert (command, answer) == ("emotion", "sad")


def test_understand_other_answer_is_none(matcher):
    command, _, answer = intent.understand("hi dost")
    assert (command, answer) == ("greeting", None)


@pytest.mark.parametrize("text, face", [
    ("be happy", "happy"), ("give me a smile", "happy"), ("look sad", "sad"),
    ("you look tired", "sleepy"), ("act confused", "confused"), ("be hot", "hot"),
    ("be normal", "neutral"), ("dance", None),
])
def test_find_emotion(text, face):
    assert intent.find_emotion(text) == face
