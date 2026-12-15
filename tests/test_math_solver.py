"""40 math tests (plan section 10: "Math right, 100%, 40 automatic tests")."""

import pytest

from app.math_solver import ERROR_TEXT, calculate, looks_like_math, solve

CASES = [
    ("what is 12 times 7", 84),
    ("What is 12 times 7?", 84),
    ("twelve times seven", 84),
    ("5 plus 3", 8),
    ("five plus three", 8),
    ("what's 9 minus 2", 7),
    ("nine minus two", 7),
    ("100 divided by 4", 25),
    ("one hundred divided by four", 25),
    ("7 divided by 2", 3.5),
    ("1 divided by 3", 1 / 3),
    ("6 multiplied by 8", 48),
    ("how much is 15 plus 27", 42),
    ("solve 81 divided by 9", 9),
    ("work out 7 times 6", 42),
    ("what does 45 minus 12 equal", 33),
    ("compute 1000 divided by 8", 125),
    ("2 plus 3 times 4", 14),
    ("10 minus 4 minus 3", 3),
    ("2.5 times 4", 10),
    ("0.1 plus 0.2", 0.3),
    ("twenty one plus twenty-one", 42),
    ("one hundred and five plus five", 110),
    ("three hundred times two", 600),
    ("one thousand minus one", 999),
    ("3 minus 10", -7),
    ("minus five plus three", -2),
    ("zero times 99", 0),
    ("12 x 7", 84),
    ("12x7", 84),
    ("6 × 7", 42),
    ("56 ÷ 8", 7),
    ("what is 999 times 999", 998001),
    ("forty two divided by six", 7),
    ("eighteen plus nineteen", 37),
]

ERRORS = [
    "five divided by zero",
    "10 divided by 0",
    "what is 5",            # no operator
    "hello there",          # no numbers
    "2 ** 8",               # power is not allowed
]


@pytest.mark.parametrize("text, expected", CASES)
def test_solves(text, expected):
    r = solve(text)
    assert r.ok, r
    assert r.value == pytest.approx(expected)
    assert " = " in r.text


@pytest.mark.parametrize("text", ERRORS)
def test_errors_never_crash(text):
    r = solve(text)
    assert not r.ok
    assert r.text == ERROR_TEXT


def test_display_text():
    assert solve("what is 12 times 7?").text == "12 x 7 = 84"
    assert solve("7 divided by 2").text == "7 / 2 = 3.5"
    assert solve("minus five plus three").text == "-5 + 3 = -2"


def test_no_eval_names_or_calls():
    for bad in ("__import__('os')", "abs(-1)", "x + 1", "[1, 2]", "2 ** 3", "1 if 1 else 2"):
        with pytest.raises(ValueError):
            calculate(bad)


@pytest.mark.parametrize("text, expected", [
    ("what is 12 times 7", True),
    ("twelve plus one", True),
    ("6 ÷ 2", True),
    ("what's the weather", False),
    ("what time is it", False),
    ("be happy", False),
    ("I am 5", False),
])
def test_math_shortcut(text, expected):
    assert looks_like_math(text) is expected
