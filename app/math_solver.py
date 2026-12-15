"""Safe math for spoken sums (plan section 8, step 3a).

1. Words to digits: "twelve" -> 12.
2. Words to symbols: plus -> +, minus -> -, times -> x, divided by -> /.
3. Calculate with the ast module. Only numbers and + - x / are allowed. Never eval().
4. Errors such as dividing by zero give "can't do that", not a crash.
"""

from __future__ import annotations

import ast
import operator
import re
from dataclasses import dataclass

ERROR_TEXT = "can't do that"

UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
SCALES = {"hundred": 100, "thousand": 1_000, "million": 1_000_000}
NUMBER_WORDS = set(UNITS) | set(TENS) | set(SCALES)

# longest phrases first
OPERATOR_WORDS = [
    ("multiplied by", "*"),
    ("divided by", "/"),
    ("times", "*"),
    ("plus", "+"),
    ("minus", "-"),
]
SYMBOLS = {"×": "*", "÷": "/", "−": "-", "–": "-"}

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}


@dataclass
class MathResult:
    ok: bool
    value: float | int | None
    expression: str      # e.g. "12 x 7"
    text: str            # e.g. "12 x 7 = 84" or "can't do that"


# ---------------------------------------------------------------------------
# Words to digits
# ---------------------------------------------------------------------------

def _group_value(words: list[str]) -> int:
    total, current = 0, 0
    for w in words:
        if w in UNITS:
            current += UNITS[w]
        elif w in TENS:
            current += TENS[w]
        elif w == "hundred":
            current = (current or 1) * 100
        elif w in ("thousand", "million"):
            total += (current or 1) * SCALES[w]
            current = 0
    return total + current


def words_to_digits(text: str) -> str:
    """"twelve times seven" -> "12 times 7"; "one hundred and five" -> "105"."""
    tokens = re.findall(r"[a-z]+(?:-[a-z]+)*|[^a-z\s]+", text.lower())
    out: list[str] = []
    group: list[str] = []

    def flush():
        if group:
            out.append(str(_group_value(group)))
            group.clear()

    i = 0
    while i < len(tokens):
        tok = tokens[i]
        parts = tok.split("-")
        if all(p in NUMBER_WORDS for p in parts):
            group.extend(parts)
        elif (tok == "and" and group and i + 1 < len(tokens)
              and tokens[i + 1] in NUMBER_WORDS and group[-1] in SCALES):
            pass  # "one hundred and five"
        else:
            flush()
            out.append(tok)
        i += 1
    flush()
    return " ".join(out)


# ---------------------------------------------------------------------------
# Words to symbols
# ---------------------------------------------------------------------------

def words_to_symbols(text: str) -> str:
    text = text.lower()
    for sym, rep in SYMBOLS.items():
        text = text.replace(sym, f" {rep} ")
    for phrase, sym in OPERATOR_WORDS:
        text = re.sub(rf"\b{phrase}\b", f" {sym} ", text)
    # "12 x 7"
    text = re.sub(r"(?<=\d)\s*x\s*(?=\d)", " * ", text)
    return text


def to_expression(text: str) -> str:
    """Spoken sum -> plain expression like "12 * 7". Other words are dropped."""
    text = words_to_symbols(words_to_digits(text))
    tokens = re.findall(r"\d+(?:\.\d+)?|[+\-*/()]", text)
    return " ".join(tokens)


def looks_like_math(text: str) -> bool:
    """Shortcut: a number plus a word like "plus" or "times" means it's math."""
    expr = words_to_symbols(words_to_digits(text))
    has_number = re.search(r"\d", expr) is not None
    has_op = re.search(r"[+*/]|(?<![a-z])-", expr) is not None
    return has_number and has_op


# ---------------------------------------------------------------------------
# Safe calculation
# ---------------------------------------------------------------------------

def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand))
    raise ValueError(f"not allowed: {type(node).__name__}")


def calculate(expression: str):
    """Calculates a plain expression with only numbers and + - * /."""
    tree = ast.parse(expression, mode="eval")
    return _eval(tree)


def format_number(v) -> str:
    if isinstance(v, float):
        if v.is_integer():
            return str(int(v))
        return f"{v:.4f}".rstrip("0").rstrip(".")
    return str(v)


def solve(text: str) -> MathResult:
    expr = to_expression(text)
    shown = re.sub(r"(^|[(+\-*/] )- (?=\d)", r"\1-", expr).replace("*", "x")
    if not expr or not re.search(r"\d", expr) or not re.search(r"\d\s*[+\-*/]", expr):
        return MathResult(False, None, shown, ERROR_TEXT)
    try:
        value = calculate(expr)
    except (ZeroDivisionError, SyntaxError, ValueError, TypeError, OverflowError, RecursionError):
        return MathResult(False, None, shown, ERROR_TEXT)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return MathResult(True, value, shown, f"{shown} = {format_number(value)}")
