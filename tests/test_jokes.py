"""Joke list, spotting "what?"/"why?" replies, and picking jokes without repeats."""

import random

import pytest

from app import jokes


def test_the_joke_list_loads():
    book = jokes.load()
    assert len(book) == 12
    assert {"q": "Why was the Wi-Fi single?", "a": "No connection"} in book
    assert all(j["q"].endswith("?") and j["a"] for j in book)


def test_answers_are_text():
    # "58" must stay text, not become the number 58
    assert any(j["a"] == "58" for j in jokes.load())


def test_jokes_fit_the_screen():
    # the firmware keeps 120 characters; the answer goes on one line under the face
    for j in jokes.load():
        assert len(j["q"]) <= 120 and len(j["a"]) <= 21, j


@pytest.mark.parametrize("text", [
    "what", "What?", "why", "Why?", "why?!", "huh", "how",
    "I don't know", "i dont know", "I do not know", "dunno", "no idea", "I have no idea",
    "I give up", "tell me", "go on", "what is it", "what's the answer", "um what",
    "okay why", "why is that", "what do you call it",
])
def test_reveal_replies(text):
    assert jokes.is_reveal(text)


@pytest.mark.parametrize("text", [
    "", "   ", "hello", "be happy", "play music", "tell",
    "why did the robot fail its driving test because it had a hard drive",
])
def test_not_reveal_replies(text):
    assert not jokes.is_reveal(text)


def test_book_tells_every_joke_before_repeating():
    book = jokes.JokeBook(jokes.load(), rng=random.Random(1))
    first_round = [book.next()["q"] for _ in range(12)]
    assert len(set(first_round)) == 12


def test_book_never_tells_the_same_joke_twice_in_a_row():
    book = jokes.JokeBook(jokes.load(), rng=random.Random(7))
    told = [book.next()["q"] for _ in range(120)]
    assert all(a != b for a, b in zip(told, told[1:]))


def test_empty_list_is_refused(tmp_path):
    p = tmp_path / "jokes.yaml"
    p.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError):
        jokes.load(p)
