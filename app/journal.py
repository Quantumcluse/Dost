"""A day as Dost would tell it. Every number comes from the database; a day without
anything says so."""

from __future__ import annotations

import datetime as dt

NAMES = {"music": "music", "weather": "the weather", "math": "sums", "joke": "jokes",
         "emotion": "making faces", "room_status": "the room", "greeting": "saying hello",
         "timer": "timers"}
NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")


def count(n: int, thing: str) -> str:
    return f"{NUMBERS[n] if n < len(NUMBERS) else n} {thing}{'' if n == 1 else 's'}"


def write(day: dt.date, rows: list[dict], light: list[float], today: bool) -> list[str]:
    """rows: that day's interactions, oldest first. light: its light values."""
    asked = [r for r in rows if r["source"] != "idle"]
    own = [r for r in rows if r["source"] == "idle"]
    if not rows and not light:
        return ["I was switched off." if not today else "Nothing yet. The day is young."]
    out = []
    if asked:
        kinds: dict[str, int] = {}
        for r in asked:
            if r["command"] in NAMES:
                kinds[r["command"]] = kinds.get(r["command"], 0) + 1
        line = f"You talked to me {count(len(asked), 'time')}"
        if kinds:
            top = max(kinds, key=lambda k: kinds[k])
            line += f", mostly about {NAMES[top]}" if kinds[top] > 1 and len(kinds) > 1 else \
                f", about {NAMES[top]}" if len(kinds) == 1 else ""
        out.append(line + ".")
        first = dt.datetime.fromisoformat(asked[0]["ts"])
        out.append(f"It started at {first:%H:%M}"
                   + (f" with \"{asked[0]['heard'].rstrip('.')}\"." if asked[0]["heard"] else "."))
        missed = sum(r["rule"] in ("low_confidence", "nothing_heard") for r in asked)
        if missed:
            out.append(f"I didn't understand you {count(missed, 'time')}. Sorry about that.")
        jokes = sum(r["rule"] == "joke_answer" for r in asked)
        if jokes:
            out.append(f"I told {count(jokes, 'joke')} to the end. I liked {'it' if jokes == 1 else 'them all'}.")
    else:
        out.append("Nobody talked to me. I watched the room.")
    naps = sum(r["rule"] in ("light_asleep", "manual_asleep", "idle_asleep") for r in own)
    if naps:
        out.append(f"I took {count(naps, 'nap')}.")
    songs = sum(r["rule"] in ("music_play", "music_resume", "music_next") for r in asked)
    if songs:
        out.append("There was music.")
    focus = sum(r["rule"] == "focus_done" for r in own)
    if focus:
        out.append(f"You finished {count(focus, 'focus session')}. I'm proud of you.")
    return out
