"""Jokes: Dost shows the question full screen, waits for "what?", "why?" or
"I don't know", then laughs with the answer below its face."""

from __future__ import annotations

import random
import re
from pathlib import Path

import yaml

JOKES_FILE = Path(__file__).resolve().parent / "jokes.yaml"

# short replies that mean "go on, tell me the answer"
REVEAL = re.compile(
    r"^(?:um+\s+|uh+\s+|hmm+\s+|ok(?:ay)?\s+|so\s+)*"
    r"(?:what|why|how|who|huh|"
    r"i\s*(?:do\s*n[o']?t|dont)\s*know|dunno|no\s+idea|not\s+sure|"
    r"i\s+give\s+up|give\s+up|tell\s+me|go\s+on|"
    r"what(?:'s|\s+is)\s+(?:it|the\s+answer)|"
    r"i\s+have\s+no\s+idea)\b"
)
MAX_REVEAL_WORDS = 7


def load(path: str | Path = JOKES_FILE) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or []
    jokes = [{"q": str(j["q"]).strip(), "a": str(j["a"]).strip()}
             for j in data if j.get("q") and j.get("a") is not None]
    if not jokes:
        raise ValueError(f"no jokes in {path}")
    return jokes


def is_reveal(text: str) -> bool:
    """True for a short reply such as "what?", "why?" or "I don't know"."""
    t = re.sub(r"[^\w\s']", " ", (text or "").lower()).strip()
    t = re.sub(r"\s+", " ", t)
    if not t or len(t.split()) > MAX_REVEAL_WORDS:
        return False
    return REVEAL.match(t) is not None


class JokeBook:
    """Picks jokes at random without repeating one until all have been told."""

    def __init__(self, jokes: list[dict], rng: random.Random | None = None):
        self.jokes = list(jokes)
        self.rng = rng or random.Random()
        self._left: list[dict] = []
        self._last: dict | None = None

    def next(self) -> dict:
        if not self._left:
            self._left = list(self.jokes)
            self.rng.shuffle(self._left)
            if len(self._left) > 1 and self._left[-1] is self._last:
                self._left.insert(0, self._left.pop())   # no repeat across rounds
        self._last = self._left.pop()
        return self._last
