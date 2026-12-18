"""Little games on his face, played with the touch pad, the window or your voice.

Reaction: he says "wait...", and after a random two to five seconds "NOW!" with a buzz. Tap as
fast as you can; tapping before is too soon. The time is measured here, from the moment "NOW!"
is sent to the moment the tap arrives, so it includes the trip to the desk and back.

Rock, paper, scissors: tap the pad once for rock, twice for paper, three times for scissors (or
press a button, or say it). He picks at the same moment, at random, without looking.

Everything is decided here with the time passed in, so it can be tested without waiting.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass

_rand = random.SystemRandom()

WAIT_S = (2.0, 5.0)      # "wait..." lasts this long, at random
TOO_SLOW_S = 3.0         # no tap this long after "NOW!": the round is over
TAPS_GAP_S = 1.2         # pad taps closer than this belong to one choice
OVER_AFTER_S = 120.0     # a game nobody plays ends by itself

HANDS = ("rock", "paper", "scissors")
BEATS = {"rock": "scissors", "paper": "rock", "scissors": "paper"}


@dataclass
class Look:
    """What the game shows: his face and one short line (21 characters fit on the desk)."""
    face: str
    text: str
    say: str = ""
    buzz: str = "none"


@dataclass
class Reaction:
    kind: str = "reaction"
    phase: str = "wait"             # wait, go, done, early, slow
    go_at: float = 0.0
    ms: int | None = None
    best_ms: int | None = None
    rounds: int = 0
    played_at: float = 0.0

    def start(self, now: float) -> Look:
        self.phase, self.ms = "wait", None
        self.go_at = now + _rand.uniform(*WAIT_S)
        self.played_at = now
        return Look("curious", "Wait for it...", "Wait for it. Tap when I say now.")

    def tick(self, now: float) -> Look | None:
        if self.phase == "wait" and now >= self.go_at:
            self.phase = "go"
            return Look("happy", "NOW!", buzz="short")
        if self.phase == "go" and now - self.go_at > TOO_SLOW_S:
            self.phase = "slow"
            self.rounds += 1
            return Look("sleepy", "Too slow! Again?", "Too slow! Tap to try again.")
        return None

    def tap(self, now: float) -> Look:
        self.played_at = now
        if self.phase == "wait":
            self.phase = "early"
            return Look("smug", "Too soon! Again?", "Too soon! I didn't say now yet.")
        if self.phase != "go":
            return self.start(now)          # a tap after a round starts the next
        self.ms = round((now - self.go_at) * 1000)
        self.phase, self.rounds = "done", self.rounds + 1
        best = self.best_ms is None or self.ms < self.best_ms
        if best:
            self.best_ms = self.ms
        if best and self.rounds > 1:
            return Look("love", f"{self.ms} ms! Best yet", f"{self.ms} milliseconds. Your best yet!")
        if self.ms < 300:
            return Look("happy", f"{self.ms} ms! Fast!", f"{self.ms} milliseconds. Fast!")
        return Look("curious", f"{self.ms} ms", f"{self.ms} milliseconds. Tap to go again.")

    def as_dict(self) -> dict:
        return {"kind": self.kind, "phase": self.phase, "ms": self.ms, "best_ms": self.best_ms,
                "rounds": self.rounds, "you": None, "me": None, "last": None}


@dataclass
class Rps:
    kind: str = "rps"
    phase: str = "choose"           # choose, counting (pad taps come in), shown
    you: int = 0
    me: int = 0
    rounds: int = 0
    last: dict | None = None
    taps: int = 0
    tapped_at: float = 0.0
    played_at: float = 0.0

    def start(self, now: float) -> Look:
        self.phase, self.played_at = "choose", now
        return Look("curious", "Rock paper scissors?",
                    "Rock, paper, scissors! Tap once for rock, twice for paper, three times for scissors. Or just say it.")

    def tap(self, now: float) -> Look | None:
        """A pad tap: they are counted, and the choice is made when they stop."""
        self.played_at = now
        if self.phase == "counting" and now - self.tapped_at <= TAPS_GAP_S:
            self.taps = min(3, self.taps + 1)
        else:
            self.phase, self.taps = "counting", 1
        self.tapped_at = now
        return Look("thinking", "." * self.taps)

    def tick(self, now: float) -> Look | None:
        if self.phase == "counting" and now - self.tapped_at > TAPS_GAP_S:
            return self.choose(HANDS[self.taps - 1], now)
        return None

    def choose(self, hand: str, now: float) -> Look:
        self.played_at = now
        mine = _rand.choice(HANDS)
        winner = "draw" if hand == mine else "you" if BEATS[hand] == mine else "me"
        self.you += winner == "you"
        self.me += winner == "me"
        self.rounds += 1
        self.phase, self.taps = "shown", 0
        self.last = {"you": hand, "me": mine, "winner": winner}
        def line(words: str) -> str:            # with the score when it fits on the desk
            full = f"{words} {self.you}-{self.me}"
            return full if len(full) <= 21 else words
        if winner == "draw":
            return Look("curious", line(f"{mine.title()}! Draw"), f"{mine.title()}! Same. Again!")
        if winner == "you":
            return Look("sad", line(f"{mine.title()}. You win"), f"{mine.title()}. {hand.title()} {beat(hand)} {mine}. You win this one.")
        return Look("laugh", line(f"{mine.title()}! I win"), f"{mine.title()}! {mine.title()} {beat(mine)} {hand}. Ha!")

    def as_dict(self) -> dict:
        return {"kind": self.kind, "phase": self.phase, "ms": None, "best_ms": None,
                "rounds": self.rounds, "you": self.you, "me": self.me, "last": self.last}


def beat(hand: str) -> str:
    """"scissors beat", "rock beats"."""
    return "beat" if hand == "scissors" else "beats"


Game = Reaction | Rps


def new(kind: str) -> Game:
    return Reaction() if kind == "reaction" else Rps()


# ----- words -----

_START_RPS = re.compile(r"\b(rock,? paper,? (and )?scissors?|roshambo)\b", re.I)
_START_REACTION = re.compile(r"\b(reaction|reflex(es)?)( game| test)?\b|\bhow fast am i\b", re.I)
_PLAY = re.compile(r"\b(play|start|let'?s|wanna|want to|game|test|challenge)\b", re.I)
_ANY_GAME = re.compile(r"^\s*(let'?s |can we |wanna |i want to )?play (a |some )?(game|games)\b|^\s*(a )?game\??\s*$", re.I)
_STOP = re.compile(r"^\s*(stop|end|quit|exit|enough|no more)( the| this)?( game| playing)?( please)?\s*[.!]*\s*$", re.I)
_HAND = re.compile(r"^\s*(i (choose|pick|go|play)( with)? )?(rock|paper|scissors?|stone)\s*[.!]*\s*$", re.I)


def parse(text: str, playing: str | None = None) -> tuple[str, str] | None:
    """-> ("start", "rps" | "reaction"), ("choose", hand), ("stop", "") or None.
    A bare "rock" only counts while rock, paper, scissors is being played."""
    t = (text or "").strip()
    if not t:
        return None
    if _START_RPS.search(t) and (_PLAY.search(t) or len(t.split()) <= 4):
        return "start", "rps"
    if _START_REACTION.search(t) and (_PLAY.search(t) or "how fast" in t.lower()):
        return "start", "reaction"
    if _ANY_GAME.search(t):
        return "start", "rps"
    if playing and _STOP.match(t):
        return "stop", ""
    m = _HAND.match(t)
    if playing == "rps" and m:
        hand = m.group(4).lower()
        return "choose", "rock" if hand == "stone" else "scissors" if hand.startswith("scissor") else hand
    return None
