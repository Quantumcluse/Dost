"""What Dost remembers about you, because you told him: your name, your birthday, your
favourite things, what you like, and dates you count down to ("my exam is on 25 December").

Only what you say in so many words is kept, in the local database, and never sent anywhere.
"Forget my ..." removes one thing, "forget everything about me" all of it.

parse(text) -> Said | None works out whether a sentence tells or asks Dost something about
you. Memory holds what is known, in the database and in a copy in memory for the screen.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import dataclass

from app.math_solver import words_to_digits

MONTHS = {m: i for i, m in enumerate(
    ("january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"), 1)}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())})
MONTHS["sept"] = 9
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTH = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"

SHOW_EVENT_DAYS = 30        # a date you count down to shows this many days before
SHOW_BIRTHDAY_DAYS = 7      # your birthday this many
MAX_VALUE = 60


@dataclass
class Said:
    """kind: remember, event, recall, recall_event, about_me, forget, forget_all"""
    kind: str
    key: str = ""
    value: str = ""
    day: dt.date | None = None
    yearly: bool = False


# ---------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------

def _year(y: str | None) -> int | None:
    if not y:
        return None
    n = int(y)
    return n + 2000 if n < 100 else n


def _next(month: int, day: int, today: dt.date) -> dt.date | None:
    """The next time this day comes, today included."""
    for year in (today.year, today.year + 1, today.year + 2):     # 29 February
        try:
            d = dt.date(year, month, day)
        except ValueError:
            continue
        if d >= today:
            return d
    return None


def parse_date(text: str, today: dt.date | None = None) -> tuple[dt.date, bool] | None:
    """Words -> (the date, whether a year was said). Without a year it is the next such day.
    "25 December", "December 25th", "25/12", "2027-01-05", "tomorrow", "in 3 weeks",
    "next friday". Day before month for numbers, as in Pakistan."""
    today = today or dt.date.today()
    t = re.sub(r"(\d+)(?:st|nd|rd|th)\b", r"\1", (text or "").lower())
    t = re.sub(r"\bthe\b|\bof\b|,", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    try:
        if m := re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", t):
            return dt.date(int(m[1]), int(m[2]), int(m[3])), True
        if m := re.search(r"\b(\d{1,2})[/.](\d{1,2})(?:[/.](\d{2,4}))?\b", t):
            if y := _year(m[3]):
                return dt.date(y, int(m[2]), int(m[1])), True
            d = _next(int(m[2]), int(m[1]), today)
            return (d, False) if d else None
        m = re.search(rf"\b(\d{{1,2}}) {_MONTH}\b(?: (\d{{4}}))?", t) or \
            re.search(rf"\b{_MONTH} (\d{{1,2}})\b(?: (\d{{4}}))?", t)
        if m:
            day, month = (m[1], m[2]) if m[1].isdigit() else (m[2], m[1])
            month_n = MONTHS[month[:4] if month.startswith("sept") else month[:3]]
            if y := _year(m[3]):
                return dt.date(y, month_n, int(day)), True
            d = _next(month_n, int(day), today)
            return (d, False) if d else None
    except ValueError:
        return None
    if re.search(r"\bday after tomorrow\b", t):
        return today + dt.timedelta(days=2), False
    if re.search(r"\btomorrow\b", t):
        return today + dt.timedelta(days=1), False
    if re.search(r"\btoday\b|\btonight\b", t):
        return today, False
    n = words_to_digits(t)
    if m := re.search(r"\bin (?:(\d+)|an?) (day|week|month|year)s?\b", n):
        k = int(m[1] or 1)
        days = {"day": 1, "week": 7, "month": 30, "year": 365}[m[2]] * k
        if m[2] == "month":
            month = today.month - 1 + k
            try:
                return today.replace(year=today.year + month // 12, month=month % 12 + 1), False
            except ValueError:
                pass
        return today + dt.timedelta(days=days), False
    if m := re.search(rf"\b(next )?({'|'.join(DAYS)})\b", t):
        ahead = (DAYS.index(m[2]) - today.weekday()) % 7 or 7
        return today + dt.timedelta(days=ahead), False
    return None


def days_until(day: dt.date, today: dt.date | None = None) -> int:
    return (day - (today or dt.date.today())).days


def in_days(n: int) -> str:
    return "today" if n == 0 else "tomorrow" if n == 1 else f"in {n} days"


# ---------------------------------------------------------------------------
# Words
# ---------------------------------------------------------------------------

_FAV = r"fav(?:ou?rite|e)"
_PETS = r"(dog|cat|pet|bird|fish|rabbit|parrot|hamster|puppy|kitten)"
_NOT_LIKES = re.compile(r"^(?:you|it|this|that|these|those|them|him|her|when|how|to be|being|the way)\b")
_PLACES = {"university": "university", "uni": "university", "college": "college",
           "school": "school", "job": "job", "work": "job", "company": "job"}
_EVENT_WORDS = re.compile(r"\b(exams?|tests?|quiz|interview|trip|holidays?|vacation|wedding|party|"
                          r"presentation|deadline|match|game|flight|appointment|concert|result|"
                          r"anniversary|eid|ramadan|semester|finals?|viva|submission|meeting)\b")


def _clean(text: str) -> str:
    t = re.sub(r"[\"“”]", "", (text or "").strip())
    t = re.sub(r"^(?:hey |hi |ok(?:ay)? |so |um |uh |well )?(?:dost[, ]+)?", "", t, flags=re.I)
    t = re.sub(r"^(?:please )?(?:remember (?:that )?|note (?:that )?|just so you know,? )", "", t, flags=re.I)
    return re.sub(r"[.!?]+$", "", t).strip()


def _value(v: str) -> str:
    v = re.sub(r"\s+", " ", v).strip(" ,.;:'")
    v = re.sub(r"^(?:called|named) ", "", v, flags=re.I)
    return v[:MAX_VALUE]


def _name(v: str) -> str:
    return " ".join(w[:1].upper() + w[1:] for w in _value(v).split())


def fav_key(thing: str) -> str:
    thing = re.sub(r"\bcolor\b", "colour", thing.lower().strip())
    thing = re.sub(r"\b(singer|band|musician)\b", "artist", thing)
    thing = re.sub(r"\b(film)\b", "movie", thing)
    thing = re.sub(r"\btrack\b", "song", thing)
    return "favourite:" + thing


def label(key: str) -> str:
    """For sentences: "your favourite song"."""
    if key.startswith("favourite:"):
        return f"your favourite {key.split(':', 1)[1]}"
    if key.startswith("pet:"):
        return f"your {key.split(':', 1)[1]}'s name"
    return {"name": "your name", "birthday": "your birthday", "best_friend": "your best friend",
            "city": "where you live", "from": "where you're from", "university": "your university",
            "college": "your college", "school": "your school", "job": "where you work",
            "study": "what you study"}.get(key, key.replace("_", " "))


def parse(text: str, today: dt.date | None = None) -> Said | None:
    """A sentence that tells or asks Dost something about you, or None."""
    t = _clean(text)
    low = t.lower()
    if not low:
        return None
    F = re.I

    # ----- forgetting -----
    if re.fullmatch(r"(?:please )?forget (?:everything|all) (?:about me|you know about me|i told you)", low):
        return Said("forget_all")
    if m := re.fullmatch(r"(?:please )?(?:forget|delete|remove) (?:my |the )?(.+?)(?: countdown)?", low):
        what = m[1]
        if re.fullmatch(rf"{_FAV} (.+)", what):
            return Said("forget", fav_key(re.fullmatch(rf"{_FAV} (.+)", what)[1]))
        if re.fullmatch(r"name|birthday|best friend|job|school|university|college", what):
            return Said("forget", {"best friend": "best_friend"}.get(what, what))
        if m2 := re.fullmatch(rf"{_PETS}'?s? name", what):
            return Said("forget", f"pet:{m2[1]}")
        if what.startswith(("countdown to ", "countdown for ")):
            return Said("forget", "event:" + what.split(" ", 2)[2])
        if _EVENT_WORDS.search(what):
            return Said("forget", "event:" + what)
        return None

    # ----- asking -----
    if re.fullmatch(r"what do you (?:know|remember) about me|what have i told you(?: about me)?|"
                    r"do you (?:know|remember) (?:anything )?about me|tell me what you (?:know|remember) about me", low):
        return Said("about_me")
    if re.fullmatch(r"(?:what(?:'s| is) my name|who am i|do you (?:know|remember) my name)", low):
        return Said("recall", "name")
    if re.fullmatch(r"(?:when(?:'s| is) my birthday|do you (?:know|remember) (?:when )?my birthday(?: is)?|"
                    r"how (?:many|long) (?:days )?(?:until|till|to|before) my birthday)", low):
        return Said("recall", "birthday")
    if m := re.fullmatch(rf"(?:what(?:'s| is| are)|do you (?:know|remember)) my {_FAV} (.+?)(?: is)?", low):
        return Said("recall", fav_key(m[1]))
    if m := re.fullmatch(rf"what(?:'s| is) my {_PETS}(?:'s| s)? name|what(?:'s| is) my {_PETS} called", low):
        return Said("recall", f"pet:{m[1] or m[2]}")
    if re.fullmatch(r"who(?:'s| is) my best friend", low):
        return Said("recall", "best_friend")
    if re.fullmatch(r"where do i live", low):
        return Said("recall", "city")
    if re.fullmatch(r"where am i from", low):
        return Said("recall", "from")
    if re.fullmatch(r"what do i (?:like|love)|what (?:things )?do i like", low):
        return Said("recall", "likes")
    if m := re.fullmatch(r"(?:how (?:many|long) (?:days )?(?:until|till|to|before)|when(?:'s| is)) (?:my |the )?(.+?)", low):
        if _EVENT_WORDS.search(m[1]):
            return Said("recall_event", m[1])

    # ----- dates to count down to -----
    if m := re.fullmatch(r"(?:(?:start |add |make )?(?:a )?count ?down (?:to|for|until)|remind me (?:about|of)) (?:my |the )?(.+?) "
                         r"((?:on|in|at|this|next) .+|tomorrow|today|the day after tomorrow)", t, F):
        if when := parse_date(m[2], today):
            return Said("event", value=_value(m[1]), day=when[0])
    if m := re.fullmatch(r"my birthday is(?: on)? (.+)|i was born on (.+)", t, F):
        if when := parse_date(m[1] or m[2], today):
            return Said("remember", "birthday", f"{when[0].month:02d}-{when[0].day:02d}", day=when[0], yearly=True)
    if m := re.fullmatch(r"(?:my |our |the )?(.+?) (?:is|are|starts?|begins?)( (?:on|in) .+| tomorrow| today| next \w+| this \w+)", t, F):
        if _EVENT_WORDS.search(m[1].lower()) and (when := parse_date(m[2], today)):
            yearly = bool(re.search(r"\banniversary\b", m[1], F))
            return Said("event", value=_value(m[1]), day=when[0], yearly=yearly)

    # ----- telling -----
    if m := re.fullmatch(r"my name is (.+)|call me (.+)|i am called (.+)|i'm called (.+)", t, F):
        v = next(g for g in m.groups() if g)
        if len(v.split()) <= 3:
            return Said("remember", "name", _name(v))
    if m := re.fullmatch(rf"my {_FAV} (.+?) (?:is|are) (.+)", t, F):
        return Said("remember", fav_key(m[1]), _value(m[2]))
    if m := re.fullmatch(rf"my {_PETS}(?:'s| s)? name is (.+)|my {_PETS} is called (.+)|i have a {_PETS} called (.+)", t, F):
        pet = m[1] or m[3] or m[5]
        return Said("remember", f"pet:{pet.lower()}", _name(m[2] or m[4] or m[6]))
    if m := re.fullmatch(r"my best friend is (.+)", t, F):
        return Said("remember", "best_friend", _name(m[1]))
    if m := re.fullmatch(r"i live in (.+)", t, F):
        return Said("remember", "city", _name(m[1]))
    if m := re.fullmatch(r"i(?: am|'m) from (.+)", t, F):
        return Said("remember", "from", _name(m[1]))
    if m := re.fullmatch(r"my (university|uni|college|school|job|company) is (.+)|i (?:go to|study at) (.+? (?:university|college|school))|i work (?:at|for) (.+)", t, F):
        if m[1]:
            return Said("remember", _PLACES[m[1].lower()], _value(m[2]))
        if m[3]:
            return Said("remember", _PLACES[m[3].lower().rsplit(" ", 1)[1]], _value(m[3]))
        return Said("remember", "job", _value(m[4]))
    if m := re.fullmatch(r"i study (.+)", t, F):
        return Said("remember", "study", _value(m[1]))
    if m := re.fullmatch(r"i (?:really |also )?(?:like|love|enjoy|adore) (.+)", t, F):
        thing = _value(m[1])
        if not _NOT_LIKES.match(thing.lower()) and len(thing.split()) <= 6:
            return Said("remember", "like", thing)
    return None


# ---------------------------------------------------------------------------
# What is known
# ---------------------------------------------------------------------------

class Memory:
    """Facts (key -> value) and dates, in the database and in a copy here."""

    def __init__(self, db):
        self.db = db
        self.reload()

    def reload(self):
        self.facts: dict[str, str] = {r["key"]: r["value"] for r in self.db.facts()}
        self.dates: list[dict] = self.db.dates()

    # ----- facts -----

    @property
    def likes(self) -> list[str]:
        return json.loads(self.facts.get("likes", "[]"))

    def remember(self, key: str, value: str):
        if key == "like":
            likes = [x for x in self.likes if x.lower() != value.lower()] + [value]
            self.db.set_fact("likes", json.dumps(likes[-20:]))
        else:
            self.db.set_fact(key, value)
        self.reload()

    def forget(self, key: str) -> bool:
        if key.startswith("event:"):
            found = self.find_event(key[6:])
            if found:
                self.db.delete_date(found["id"])
        else:
            found = key in self.facts
            self.db.delete_fact(key)
        self.reload()
        return bool(found)

    def forget_like(self, thing: str):
        likes = [x for x in self.likes if x.lower() != thing.lower()]
        if likes:
            self.db.set_fact("likes", json.dumps(likes))
        else:
            self.db.delete_fact("likes")
        self.reload()

    def forget_all(self):
        self.db.forget_everything()
        self.reload()

    @property
    def name(self) -> str | None:
        return self.facts.get("name")

    def birthday(self, today: dt.date | None = None) -> dt.date | None:
        b = self.facts.get("birthday")
        if not b:
            return None
        month, day = map(int, b.split("-"))
        return _next(month, day, today or dt.date.today())

    # ----- dates -----

    def add_event(self, label_: str, day: dt.date, yearly: bool = False) -> dict:
        old = self.find_event(label_)
        if old:
            self.db.delete_date(old["id"])
        self.db.add_date(label_, day.isoformat(), yearly)
        self.reload()
        return self.find_event(label_)

    def delete_event(self, date_id: int) -> bool:
        ok = self.db.delete_date(date_id)
        self.reload()
        return ok

    def find_event(self, words: str) -> dict | None:
        """The date whose name fits these words best."""
        w = set(re.findall(r"[a-z0-9]+", words.lower())) - {"my", "the", "a"}
        best, score = None, 0
        for d in self.dates:
            s = len(w & set(re.findall(r"[a-z0-9]+", d["label"].lower())))
            if s > score:
                best, score = d, s
        return best

    def next_day(self, d: dict, today: dt.date | None = None) -> dt.date:
        today = today or dt.date.today()
        day = dt.date.fromisoformat(d["day"])
        if d["yearly"] and day < today:
            day = _next(day.month, day.day, today) or day
        return day

    def upcoming(self, today: dt.date | None = None) -> list[dict]:
        """Every date still to come (and today's), soonest first, your birthday among them."""
        today = today or dt.date.today()
        out = []
        for d in self.dates:
            day = self.next_day(d, today)
            if day >= today:
                out.append({"id": d["id"], "label": d["label"], "day": day.isoformat(),
                            "days": (day - today).days, "yearly": bool(d["yearly"]), "kind": "event"})
        if b := self.birthday(today):
            out.append({"id": None, "label": "Your birthday", "day": b.isoformat(),
                        "days": (b - today).days, "yearly": True, "kind": "birthday"})
        return sorted(out, key=lambda x: x["days"])

    def soon(self, today: dt.date | None = None) -> dict | None:
        """The date to show above him now: a date within a month, your birthday within a week."""
        for u in self.upcoming(today):
            if u["days"] <= (SHOW_BIRTHDAY_DAYS if u["kind"] == "birthday" else SHOW_EVENT_DAYS):
                return u
        return None

    def everything(self, today: dt.date | None = None) -> dict:
        """For the interface."""
        facts = [{"key": k, "label": label(k)[5:].capitalize() if label(k).startswith("your ") else label(k).capitalize(),
                  "value": v} for k, v in self.facts.items() if k not in ("likes", "birthday") and not k.startswith("_")]
        if b := self.facts.get("birthday"):
            month, day = map(int, b.split("-"))
            facts.insert(0, {"key": "birthday", "label": "Birthday",
                             "value": dt.date(2000, month, day).strftime("%d %B").lstrip("0")})
        if n := self.facts.get("name"):
            facts = [f for f in facts if f["key"] != "name"]
            facts.insert(0, {"key": "name", "label": "Name", "value": n})
        return {"facts": facts, "likes": self.likes, "dates": self.upcoming(today)}

    def summary(self) -> str:
        """Everything in a few spoken sentences."""
        parts = []
        if n := self.name:
            parts.append(f"Your name is {n}.")
        if b := self.facts.get("birthday"):
            month, day = map(int, b.split("-"))
            parts.append(f"Your birthday is on {dt.date(2000, month, day).strftime('%d %B').lstrip('0')}.")
        for k, v in self.facts.items():
            if k.startswith("favourite:") or k.startswith("pet:") or k in (
                    "best_friend", "city", "from", "university", "college", "school", "job", "study"):
                parts.append(f"{label(k)[0].upper()}{label(k)[1:]} is {v}." if k not in ("city", "from")
                             else f"You {'live in' if k == 'city' else 'are from'} {v}.")
        if self.likes:
            parts.append(f"You like {_and(self.likes[-5:])}.")
        dates = [d for d in self.upcoming() if d["kind"] == "event"][:3]
        for d in dates:
            parts.append(f"Your {d['label'].lower()} is {in_days(d['days'])}.")
        return " ".join(parts)


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
