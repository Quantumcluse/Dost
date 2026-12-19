"""The little games: reaction and rock, paper, scissors."""

import time

import pytest

from app import games
from app.companion import Layer
from tests.test_live import core, mp, wait_for  # noqa: F401 - the fixtures


@pytest.mark.parametrize("text, playing, want", [
    ("play rock paper scissors", None, ("start", "rps")),
    ("let's play rock, paper, scissors", None, ("start", "rps")),
    ("rock paper scissors", None, ("start", "rps")),
    ("reaction game", None, ("start", "reaction")),
    ("test my reflexes", None, ("start", "reaction")),
    ("how fast am I", None, ("start", "reaction")),
    ("let's play a game", None, ("start", "rps")),
    ("rock", "rps", ("choose", "rock")),
    ("Scissors!", "rps", ("choose", "scissors")),
    ("I pick paper", "rps", ("choose", "paper")),
    ("stone", "rps", ("choose", "rock")),
    ("stop the game", "rps", ("stop", "")),
    ("quit", "reaction", ("stop", "")),
])
def test_words(text, playing, want):
    assert games.parse(text, playing) == want


@pytest.mark.parametrize("text, playing", [
    ("rock", None),                       # not playing: maybe a song
    ("play some rock music", None),
    ("play Paper Planes", None),
    ("stop", None),
    ("what is my reaction time to coffee", None),
    ("rock", "reaction"),
])
def test_not_games(text, playing):
    assert games.parse(text, playing) is None


def test_reaction_round():
    g = games.Reaction()
    g.start(0.0)
    assert 2.0 <= g.go_at <= 5.0
    assert g.tick(1.0) is None
    look = g.tick(g.go_at)
    assert look.text == "NOW!" and look.buzz == "short"
    look = g.tap(g.go_at + 0.234)
    assert g.ms == 234 and g.best_ms == 234 and "234 ms" in look.text and len(look.text) <= 21
    g.tap(10.0)                                     # a tap after a round: the next one
    assert g.phase == "wait"
    g.tap(10.5)
    assert g.phase == "early" and g.ms is None and g.best_ms == 234


def test_reaction_too_slow():
    g = games.Reaction()
    g.start(0.0)
    g.tick(g.go_at)
    assert g.tick(g.go_at + games.TOO_SLOW_S + 0.1).text.startswith("Too slow")


def test_rps_by_taps(monkeypatch):
    monkeypatch.setattr(games._rand, "choice", lambda hands: "rock")
    g = games.Rps()
    g.start(0.0)
    for t in (1.0, 1.5, 2.0):                       # three taps: scissors
        g.tap(t)
    assert g.tick(2.5) is None                      # more might come
    look = g.tick(2.0 + games.TAPS_GAP_S + 0.1)
    assert g.last == {"you": "scissors", "me": "rock", "winner": "me"} and (g.you, g.me) == (0, 1)
    assert look.face == "laugh" and len(look.text) <= 21
    g.choose("paper", 5.0)
    assert g.last["winner"] == "you" and (g.you, g.me) == (1, 1)
    g.choose("rock", 6.0)
    assert g.last["winner"] == "draw" and g.rounds == 3


def test_every_line_fits_the_desk(monkeypatch):
    for mine in games.HANDS:
        monkeypatch.setattr(games._rand, "choice", lambda hands, m=mine: m)
        for hand in games.HANDS:
            g = games.Rps(you=10, me=10)
            assert len(g.choose(hand, 0).text) <= 21


def test_the_pad_plays_during_a_game(core, monkeypatch):  # noqa: F811
    monkeypatch.setattr(games._rand, "choice", lambda hands: "paper")
    r = core.handle_text("play rock paper scissors")
    assert r["command"] == "game" and core.game.kind == "rps"
    assert core.companion.current().layer == Layer.GAME
    heard = []
    monkeypatch.setattr(core, "listen", lambda *a, **kw: heard.append(a))
    monkeypatch.setattr(core, "listen_laptop", lambda *a: heard.append(a))
    core._on_touch()                                 # one tap: rock
    assert heard == [] and core.game.phase == "counting"
    assert wait_for(lambda: core.game.phase == "shown", 3)
    assert core.state()["game"]["last"] == {"you": "rock", "me": "paper", "winner": "me"}
    core.handle_text("scissors")
    assert core.state()["game"]["you"] == 1
    core.handle_text("stop the game")
    assert core.game is None and core.state()["game"] is None
    assert core.companion.get(Layer.GAME) is None
    core._on_touch()
    assert len(heard) == 1                           # after the game the pad listens again


def test_reaction_best_is_kept(core):  # noqa: F811
    core.play("start", "reaction")
    g = core.game
    g.go_at = time.monotonic() - 0.01
    core._check_game()
    assert g.phase == "go"
    core.play("tap")
    assert g.phase == "done" and g.ms is not None and g.ms < 1000
    assert core.memory.facts["_best_reaction_ms"] == str(g.ms)
    assert all(not f["key"].startswith("_") for f in core.memory.everything()["facts"])
    core.play("stop")
    core.play("start", "reaction")
    assert core.game.best_ms == g.ms                 # remembered for next time


def test_a_new_game_is_not_hidden_by_the_last_one(core):  # noqa: F811
    core.play("start", "rps")
    core.play("choose", "rock")
    core.play("stop")                                  # "Good game!" for a few seconds
    core.play("start", "reaction")
    assert core.companion.current().layer == Layer.GAME
    assert core.companion.current().look.text == "Wait for it..."


def test_scissors_beat(monkeypatch):
    monkeypatch.setattr(games._rand, "choice", lambda hands: "paper")
    assert "Scissors beat paper" in games.Rps().choose("scissors", 0).say
