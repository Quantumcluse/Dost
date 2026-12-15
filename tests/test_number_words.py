import pytest

from app.math_solver import to_expression, words_to_digits


@pytest.mark.parametrize("words, digits", [
    ("zero", "0"),
    ("seven", "7"),
    ("twelve", "12"),
    ("nineteen", "19"),
    ("twenty", "20"),
    ("twenty one", "21"),
    ("twenty-one", "21"),
    ("ninety nine", "99"),
    ("one hundred", "100"),
    ("a hundred", "a 100"),
    ("one hundred and five", "105"),
    ("three hundred forty two", "342"),
    ("one thousand", "1000"),
    ("two thousand three hundred", "2300"),
    ("one million", "1000000"),
    ("TWELVE", "12"),
])
def test_words_to_digits(words, digits):
    assert words_to_digits(words) == digits


def test_digits_left_alone():
    assert words_to_digits("12 and 7") == "12 and 7"


def test_and_between_two_numbers_is_kept():
    # "and" only joins inside a number after hundred/thousand
    assert words_to_digits("five and six") == "5 and 6"


def test_two_numbers_with_operator():
    assert to_expression("twelve times seven") == "12 * 7"


def test_operator_words():
    assert to_expression("1 plus 2 minus 3 times 4 divided by 5") == "1 + 2 - 3 * 4 / 5"
    assert to_expression("6 multiplied by 8") == "6 * 8"


def test_symbols():
    assert to_expression("6 × 8") == "6 * 8"
    assert to_expression("6 ÷ 8") == "6 / 8"
    assert to_expression("12x7") == "12 * 7"
    assert to_expression("12 x 7") == "12 * 7"
