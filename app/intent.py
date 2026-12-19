"""Works out the command (plan section 8, step 2).

all-MiniLM-L6-v2 finds the example sentence in intents.yaml closest in meaning to
what was said; how close it is becomes the confidence. Shortcut: a number plus a
word like "plus" or "times" means it's math, "play ...", "pause" or "next song" means
music, "timer" or "focus session" means a timer, and "what time is it" asks the time.

Contract: understand(text) -> (command, confidence, answer)
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from app import games, math_solver, memory, spotify, timers

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
DEFAULT_INTENTS = APP_DIR / "intents.yaml"
DEFAULT_MODEL = "all-MiniLM-L6-v2"

COMMANDS = ("weather", "math", "emotion", "room_status", "greeting", "music", "joke", "timer",
            "memory", "game", "time", "deadlines", "attendance", "grades", "study", "unknown")

# "what time is it", "what's the time", "tell me the time"
_TIME = re.compile(r"\bwhat(?:'?s| is)? the time\b|\bwhat time is it\b|\btell me the time\b"
                   r"|\bcurrent time\b|\btime (?:is it )?(?:now|right now)\b", re.I)


def asks_time(text: str) -> bool:
    return bool(_TIME.search(text or ""))

# words that name a face for the "emotion" command
EMOTION_WORDS = {
    "happy": "happy", "smile": "happy", "glad": "happy", "cheerful": "happy",
    "sad": "sad", "unhappy": "sad", "upset": "sad",
    "sleepy": "sleepy", "tired": "sleepy", "sleep": "sleepy",
    "confused": "confused", "puzzled": "confused",
    "hot": "hot", "sweaty": "hot",
    "neutral": "neutral", "normal": "neutral", "calm": "neutral",
    "angry": "angry", "mad": "angry", "furious": "angry", "annoyed": "angry", "grumpy": "angry",
}


def find_emotion(text: str) -> str | None:
    for word in re.findall(r"[a-z]+", text.lower()):
        if word in EMOTION_WORDS:
            return EMOTION_WORDS[word]
    return None


def _resolve_model(name: str) -> str:
    """A local folder (relative to the repo) wins over a model name."""
    for base in (Path(name), ROOT / name):
        if base.exists():
            return str(base)
    return name


class IntentMatcher:
    def __init__(self, intents_path: str | Path = DEFAULT_INTENTS, model: str = DEFAULT_MODEL):
        from sentence_transformers import SentenceTransformer

        with open(intents_path, encoding="utf-8") as f:
            data = yaml.safe_load(f)

        self.labels: list[str] = []
        sentences: list[str] = []
        for command, examples in data.items():
            if command not in COMMANDS:
                raise ValueError(f"unknown command type in intents.yaml: {command}")
            for ex in examples:
                self.labels.append(command)
                sentences.append(str(ex))
        self.sentences = sentences

        where = _resolve_model(model)
        try:        # already downloaded: don't ask the internet at every start
            self.model = SentenceTransformer(where, device="cpu", local_files_only=True)
        except (OSError, ValueError):
            self.model = SentenceTransformer(where, device="cpu")
        self.embeddings = self.model.encode(
            sentences, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False
        )

    def classify(self, text: str) -> tuple[str, float]:
        """-> (command, confidence 0..1)"""
        text = (text or "").strip()
        if not text:
            return "unknown", 0.0
        if memory.parse(text):              # "my name is ...", "when is my exam"
            return "memory", 1.0
        if games.parse(text):               # "play rock paper scissors" (before "play ...")
            return "game", 1.0
        if asks_time(text):                 # "what time is it" (before timers: "time")
            return "time", 1.0
        if timers.parse(text):              # "set a timer for ten minutes"
            return "timer", 1.0
        if math_solver.looks_like_math(text):
            return "math", 1.0
        if spotify.parse_command(text):     # "play ...", "pause", "next song"
            return "music", 1.0
        v = self.model.encode([text], normalize_embeddings=True, convert_to_numpy=True,
                              show_progress_bar=False)[0]
        sims = self.embeddings @ v
        best = int(sims.argmax())
        return self.labels[best], max(0.0, min(1.0, float(sims[best])))

    def understand(self, text: str) -> tuple[str, float, str | None]:
        command, confidence = self.classify(text)
        answer = None
        if command == "math":
            answer = math_solver.solve(text).text
        elif command == "emotion":
            answer = find_emotion(text)
        elif command == "music":
            answer = spotify.action_from_words(text)
        return command, confidence, answer


_matcher: IntentMatcher | None = None


def load(intents_path: str | Path = DEFAULT_INTENTS, model: str = DEFAULT_MODEL) -> IntentMatcher:
    """Loads the model once (5 to 10 s). Called at program start."""
    global _matcher
    _matcher = IntentMatcher(intents_path, model)
    return _matcher


def understand(text: str) -> tuple[str, float, str | None]:
    """text -> (command, confidence, answer). See docs/contracts.md."""
    if _matcher is None:
        load()
    return _matcher.understand(text)
