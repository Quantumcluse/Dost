"""Saathi: Dost's study personality, and the student platform it reads from.

The Saathi website (deadlines from Google Classroom, marks and attendance from the university
portal, a study plan) has a read-only route, /api/dost, that answers with a summary for the
account its sync token belongs to. This file asks it, keeps the answer for a little while, and
turns it into what Saathi says (with some sarcasm) and shows, one short page at a time, on the
21 characters of the small screen.

The site, the student account and the sync token are kept in data/saathi.json, on this laptop
only. The token is never sent anywhere but to the Saathi site, and never shown again.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import requests

log = logging.getLogger("dost.saathi")

DEFAULT_URL = "https://saathi-au.vercel.app"
TIMEOUT_S = 10
FRESH_S = 120               # an answer from the site is used again for this long
STALE_DAYS = 2              # older data than this gets a warning
SCREEN = 21                 # characters on one line of the small screen
MIN_ATTENDANCE = 75

TOPICS = ("deadlines", "attendance", "grades", "study")

# ---------------------------------------------------------------------------
# Words
# ---------------------------------------------------------------------------

_NAME = r"(?:saathi|sathi|saati|sati|sarthi|saathy|sathy|sathee)"
_TO_SAATHI = re.compile(
    rf"\b(?:transform|switch|change|turn|go)\b.{{0,20}}\b{_NAME}\b"
    rf"|\b{_NAME}\s+(?:mode|time|on|activate|activated)\b"
    rf"|\b(?:become|be)\s+{_NAME}\b"
    r"|\bstudy\s+mode(?:\s+on)?\b|\bnerd\s+mode\b", re.I)
_TO_DOST = re.compile(
    r"\b(?:transform|switch|change|turn|go)\b.{0,20}\bdost\b"
    r"|\bdost\s+mode\b|\b(?:become|be)\s+dost\b|\bback\s+to\s+dost\b"
    r"|\bstudy\s+mode\s+off\b|\b(?:exit|leave|stop|end)\s+(?:study|saathi|sathi)(?:\s+mode)?\b"
    r"|\bnerd\s+mode\s+off\b", re.I)

_TOPIC_WORDS = [
    ("attendance", re.compile(r"\battendance\b|\babsen(?:t|ce|ces)\b|\bbunk|\bbarred\b|\bdanger zone\b"
                              r"|\bclasses (?:can i |i can )?miss\b|\bshort (?:in|on)\b", re.I)),
    ("grades", re.compile(r"\b[cs]?gpa\b|\bg\.p\.a\b|\bgrades?\b|\bmarks\b|\bresults?\b"
                          r"|\bhow am i doing\b|\btranscript\b", re.I)),
    ("study", re.compile(r"\bwhat (?:should|do|can) i (?:study|revise|read|prepare)\b|\bstudy (?:plan|timetable|schedule)\b"
                         r"|\btimetable\b|\bwhat to study\b|\bstudy next\b|\bnext study\b|\brevise\b"
                         r"|\bwhat(?:'s| is) (?:on )?my study\b|\bshould i study\b", re.I)),
    ("deadlines", re.compile(r"\bdeadlines?\b|\bdue\b|\bassignments?\b|\bhomework\b|\bquiz(?:zes)?\b"
                             r"|\bsubmissions?\b|\bpending (?:work|tasks?)\b|\bexams?\b|\bprojects? due\b"
                             r"|\blab reports?\b", re.I)),
]

_NEXT = re.compile(r"^\s*(?:next|more|next (?:one|page)|show more|go on|continue|and then)\s*[.!?]?\s*$", re.I)
_BACK = re.compile(r"^\s*(?:previous|back|go back|previous (?:one|page)|last one)\s*[.!?]?\s*$", re.I)


def transform_to(text: str) -> str | None:
    """"study mode on" -> "saathi", "transform to Dost" -> "dost", else None."""
    if _TO_DOST.search(text or ""):
        return "dost"
    if _TO_SAATHI.search(text or ""):
        return "saathi"
    return None


def topic(text: str) -> str | None:
    """Which of Saathi's topics a sentence asks about, from its words."""
    for name, words in _TOPIC_WORDS:
        if words.search(text or ""):
            return name
    return None


def page_word(text: str) -> int:
    """+1 for "next" or "more", -1 for "back", 0 for anything else."""
    if _NEXT.match(text or ""):
        return 1
    if _BACK.match(text or ""):
        return -1
    return 0


# ---------------------------------------------------------------------------
# Talking to the site
# ---------------------------------------------------------------------------

class SaathiError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code            # not_setup, auth, wrong_account, network, server
        self.message = message


_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def clean_url(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    if not url:
        return DEFAULT_URL
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    if not re.match(r"^https?://[^\s/]+(?::\d+)?(?:/[^\s]*)?$", url, re.I):
        raise ValueError("that isn't a web address")
    if url.lower().startswith("http://") and not re.match(r"^http://(localhost|127\.0\.0\.1)(:\d+)?", url, re.I):
        raise ValueError("use https, so the sync token isn't sent in the open")
    return url


class Saathi:
    """The connection to the Saathi website. Thread-safe."""

    def __init__(self, path: str | Path, session: requests.Session | None = None,
                 clock=time.monotonic):
        self.path = Path(path)
        self.http = session or requests.Session()
        self.clock = clock
        self._lock = threading.Lock()
        self._data: dict | None = None
        self._data_at = -1e9
        self.last_error: str | None = None
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            self.saved = saved if isinstance(saved, dict) else {}
        except FileNotFoundError:
            self.saved = {}
        except (OSError, ValueError) as e:
            log.warning("saathi settings not readable: %s", e)
            self.saved = {}

    # ----- settings -----

    @property
    def url(self) -> str:
        return self.saved.get("url") or DEFAULT_URL

    @property
    def email(self) -> str | None:
        return self.saved.get("email")

    @property
    def configured(self) -> bool:
        return bool(self.saved.get("token") and self.saved.get("email"))

    def settings(self) -> dict:
        """For the interface. The token itself is never given back."""
        return {"url": self.url, "email": self.email, "token_set": bool(self.saved.get("token")),
                "configured": self.configured, "account": self.saved.get("account"),
                "error": self.last_error}

    def configure(self, url: str | None = None, email: str | None = None,
                  token: str | None = None) -> dict:
        """Saves what is given; None keeps what was there. Raises ValueError with a sentence."""
        new = dict(self.saved)
        if url is not None:
            new["url"] = clean_url(url)
        if email is not None:
            email = email.strip().lower()
            if not _EMAIL.match(email):
                raise ValueError("the student account must be an email address")
            if email != (self.saved.get("email") or ""):
                new.pop("account", None)
            new["email"] = email
        if token is not None:
            token = token.strip()
            if not 8 <= len(token) <= 200 or re.search(r"\s", token):
                raise ValueError("that doesn't look like a sync token: copy it from Saathi's Settings")
            new["token"] = token
            new.pop("account", None)
        with self._lock:
            self.saved = new
            self._data, self._data_at, self.last_error = None, -1e9, None
            self._save()
        return self.settings()

    def forget(self) -> dict:
        """Forgets the token (the site and the account stay)."""
        with self._lock:
            self.saved.pop("token", None)
            self.saved.pop("account", None)
            self._data, self._data_at, self.last_error = None, -1e9, None
            self._save()
        return self.settings()

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.saved, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    # ----- data -----

    def fetch(self, force: bool = False) -> dict:
        """The summary from the site. A recent one is used again. If the site can't be
        reached, the last one is given back with "stale": True. Raises SaathiError."""
        with self._lock:
            if not self.configured:
                raise SaathiError("not_setup", "Saathi isn't set up. Add your student account and "
                                               "sync token in Settings.")
            if not force and self._data and self.clock() - self._data_at < FRESH_S:
                return self._data
            url, token, email = self.url, self.saved["token"], self.saved["email"]
        try:
            r = self.http.get(f"{url}/api/dost", params={"email": email}, timeout=TIMEOUT_S,
                              headers={"Authorization": f"Bearer {token}"})
        except requests.RequestException as e:
            log.warning("saathi not reachable: %s", e)
            return self._failed(SaathiError("network", "I can't reach Saathi. Is the internet on?"))
        if r.status_code == 401:
            return self._failed(SaathiError("auth", "Saathi didn't accept the sync token. Copy it "
                                                    "again from Saathi's Settings."), keep=False)
        if r.status_code == 403:
            return self._failed(SaathiError("wrong_account", f"That sync token isn't for {email}."),
                                keep=False)
        if r.status_code == 404:
            return self._failed(SaathiError("server", "This Saathi site doesn't talk to Dost yet. "
                                                      "It needs the newest version."), keep=False)
        try:
            data = r.json()
        except ValueError:
            data = None
        if r.status_code != 200 or not isinstance(data, dict) or "deadlines" not in data:
            why = data.get("error") if isinstance(data, dict) else None
            return self._failed(SaathiError("server", f"Saathi had a problem{': ' + why if why else ''}."))
        with self._lock:
            self._data, self._data_at, self.last_error = data, self.clock(), None
            account = data.get("account") or {}
            if account and account != self.saved.get("account"):
                self.saved["account"] = {"email": account.get("email"), "name": account.get("name")}
                self._save()
        return data

    def _failed(self, err: SaathiError, keep: bool = True) -> dict:
        with self._lock:
            self.last_error = err.message
            if keep and self._data:
                return {**self._data, "stale": True}
        raise err


# ---------------------------------------------------------------------------
# What Saathi says
# ---------------------------------------------------------------------------

@dataclass
class Reply:
    face: str
    say: str
    pages: list[str] = field(default_factory=list)
    rule: str = ""
    reason: str = ""


KIND = {"assignment": "Asg", "quiz": "Quiz", "project": "Proj", "exam": "Exam", "lab": "Lab"}
KIND_SAID = {"assignment": "assignment", "quiz": "quiz", "project": "project", "exam": "exam",
             "lab": "lab"}
_SMALL = {"and", "of", "the", "for", "to", "in", "a", "an", "lab", "i", "ii", "iii"}


def _course_name(name: str) -> str:
    """Classroom names often carry the section first: "F-26-BS - 7B | Pakistan Studies"."""
    name = name or ""
    if "|" in name:
        name = max(name.split("|"), key=lambda part: len(re.findall(r"[A-Za-z]{3,}", part)))
    return re.sub(r"\(.*?\)", " ", name).strip()


def short_course(name: str, most: int = 6) -> str:
    """"CS-301 Operating Systems (BSCS-5A)" -> "CS301"; "Database Systems" -> "DS"."""
    name = _course_name(name)
    code = re.search(r"\b([A-Z]{2,4})[- ]?(\d{3})\b", name)
    if code:
        return (code.group(1) + code.group(2))[:most]
    words = [w for w in re.findall(r"[A-Za-z]+", name) if w.lower() not in _SMALL]
    if len(words) == 1:
        return words[0][:4]
    letters = "".join(w[0].upper() for w in words)
    if re.search(r"\blab\b", name, re.I):
        letters += "L"
    return letters[:most] or "?"


def said_course(name: str) -> str:
    """The course as it is said aloud: no codes or sections."""
    name = _course_name(name)
    name = re.sub(r"\b[A-Z]{2,4}[- ]?\d{3}\b", " ", name)
    name = re.sub(r"\b[A-Z]{2,6}-\d[A-Z]?\b", " ", name)
    name = re.sub(r"\s+", " ", name).strip(" -:,")
    return name or "a course"


def _local(ms: int) -> dt.datetime:
    return dt.datetime.fromtimestamp(ms / 1000)


def _clock(t: dt.datetime) -> str:
    h = t.hour % 12 or 12
    return f"{h}{'' if t.minute == 0 else f':{t.minute:02d}'}{'am' if t.hour < 12 else 'pm'}"


def when_short(due_ms: int, now: dt.datetime) -> str:
    """For the screen: "late", "4pm", "tmrw", "Fri", "12 Jan"."""
    t = _local(due_ms)
    if t < now:
        return "late"
    days = (t.date() - now.date()).days
    if days == 0:
        return _clock(t)
    if days == 1:
        return "tmrw"
    if days < 7:
        return t.strftime("%a")
    return f"{t.day} {t.strftime('%b')}"


def when_said(due_ms: int, now: dt.datetime) -> str:
    t = _local(due_ms)
    if t < now:
        days = (now.date() - t.date()).days
        return "already late" if days < 1 else f"late by {days} day{'s' if days != 1 else ''}"
    days = (t.date() - now.date()).days
    at = _clock(t).replace("am", " a m").replace("pm", " p m")
    if days == 0:
        return f"due today at {at}"
    if days == 1:
        return f"due tomorrow at {at}"
    if days < 7:
        return f"due on {t.strftime('%A')}"
    return f"due on {t.day} {t.strftime('%B')}"


def fit(s: str, most: int = SCREEN) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= most else s[:most].rstrip()     # the screen's font has no "…"


def numbered(lines: list[str]) -> list[str]:
    """"1/4 ..." in front of each, when there is more than one."""
    if len(lines) < 2:
        return [fit(x) for x in lines]
    n = len(lines)
    return [fit(f"{i}/{n} {x}") for i, x in enumerate(lines, 1)]


def _age_note(data: dict, key: str) -> str:
    if data.get("stale"):
        return " Saathi isn't answering, so this is the last thing it told me."
    ms = (data.get("updated") or {}).get(key)
    if not ms or not data.get("now"):
        return ""
    days = (data["now"] - ms) / 86_400_000
    if days >= STALE_DAYS:
        return f" Heads up: Saathi last synced this {int(days)} days ago."
    return ""


def _listing(items: list[str]) -> str:
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


# deadlines are told with a calm face, however many there are: the words carry the sarcasm
CALM = "saathi"


def deadlines_reply(data: dict, now: dt.datetime | None = None) -> Reply:
    now = now or dt.datetime.now()
    items = [d for d in data.get("deadlines") or [] if d.get("state") != "submitted"]
    items.sort(key=lambda d: d["dueAt"])
    late = [d for d in items if _local(d["dueAt"]) < now]
    soon = [d for d in items if d not in late and (_local(d["dueAt"]) - now).days < 7]
    n = len(items)
    age = _age_note(data, "deadlines")

    if n == 0:
        return Reply(CALM, "Zero deadlines. Either you're a genius, or Google Classroom "
                     "forgot about you. I'm betting on the second one." + age,
                     ["No deadlines. Sus."], "saathi_deadlines_none", "nothing pending in Saathi")

    pages = numbered([f"{KIND.get(d['kind'], 'Due')} {short_course(d['course'])} "
                      f"{when_short(d['dueAt'], now)}" for d in items])
    told = [f"a {KIND_SAID.get(d['kind'], 'deadline')} for {said_course(d['course'])}, "
            f"{when_said(d['dueAt'], now)}" for d in items[:3]]
    rest = n - len(told)
    more = f" And {rest} more on my screen." if rest > 0 else ""

    if late:
        opening = (f"You have {n} pending, and {len(late)} of them {'is' if len(late) == 1 else 'are'} "
                   f"already late. Bold strategy.")
        face, rule = CALM, "saathi_deadlines_late"
    elif n <= 2:
        opening = (f"Just {'one deadline' if n == 1 else 'two deadlines'}. Look at you, "
                   f"almost a functioning student.")
        face, rule = CALM, "saathi_deadlines_few"
    elif n <= 5:
        opening = (f"{n} deadlines. Not a crisis yet, but I can see one from here.")
        face, rule = CALM, "saathi_deadlines_some"
    else:
        opening = (f"{n} deadlines. {len(soon)} of them this week. I'd start panicking, "
                   f"but you're clearly the expert at that.")
        face, rule = CALM, "saathi_deadlines_many"
    say = f"{opening} First: {_listing(told)}.{more}{age}"
    return Reply(face, say, pages, rule, f"{n} pending, {len(late)} late, {len(soon)} this week")


def _match_course(text: str, courses: list[dict]) -> list[dict]:
    """The courses a sentence names ("attendance in databases"), or [] if none."""
    words = set(re.findall(r"[a-z]{3,}", (text or "").lower())) - {
        "attendance", "what", "whats", "my", "how", "the", "much", "many", "can", "miss",
        "classes", "class", "am", "danger", "zone", "short", "for", "about", "tell", "and",
        "grade", "grades", "marks", "gpa", "cgpa", "study", "should", "next", "lab"}
    if not words:
        return []
    out = []
    for c in courses:
        title = set(re.findall(r"[a-z]{3,}", f"{c.get('title', '')} {c.get('code', '')}".lower()))
        if words & title:
            out.append(c)
    return out


def attendance_reply(data: dict, text: str = "") -> Reply:
    courses = [c for c in data.get("attendance") or [] if c.get("percent") is not None]
    age = _age_note(data, "courses")
    if not courses:
        return Reply("saathi_think", "Saathi has no attendance for you. Sync your attendance page "
                     "from the portal first." + age, ["No attendance yet"],
                     "saathi_attendance_none", "no attendance synced")
    picked = _match_course(text, courses)
    if picked:
        c = picked[0]
        status = {"short": "below the line", "risk": "on thin ice", "safe": "fine"}.get(c["status"], "unknown")
        face = {"short": "saathi_shock", "risk": "saathi_think"}.get(c["status"], "saathi_smug")
        say = f"{said_course(c['title'])}: {c['percent']:.0f} percent, {status}. {c['advice']}{age}"
        return Reply(face, say, [fit(f"{short_course(c['title'])} {c['percent']:.0f}% {_tag(c)}")],
                     "saathi_attendance_one", f"{c['title']} is {c['status']}")

    order = {"short": 0, "risk": 1, "safe": 2}
    courses.sort(key=lambda c: (order.get(c["status"], 3), c["percent"]))
    short = [c for c in courses if c["status"] == "short"]
    risk = [c for c in courses if c["status"] == "risk"]
    pages = numbered([f"{short_course(c['title'])} {c['percent']:.0f}% {_tag(c)}" for c in courses])

    if short:
        names = _listing([said_course(c["title"]) for c in short[:3]])
        first = short[0]
        say = (f"Danger zone. You're under {MIN_ATTENDANCE} percent in {names}. "
               f"{first['advice']} Unless you enjoy repeating courses.")
        if risk:
            say += f" Also close to the line: {_listing([said_course(c['title']) for c in risk[:2]])}."
        return Reply("saathi_shock", say + age, pages, "saathi_attendance_short",
                     f"{len(short)} short, {len(risk)} at risk")
    if risk:
        names = _listing([said_course(c["title"]) for c in risk[:3]])
        say = (f"Not in danger yet, but {names} {'is' if len(risk) == 1 else 'are'} getting cozy with "
               f"the {MIN_ATTENDANCE} percent line. {risk[0]['advice']} Maybe go to class?")
        return Reply("saathi_think", say + age, pages, "saathi_attendance_risk", f"{len(risk)} at risk")
    low = courses[0]
    say = (f"Above {MIN_ATTENDANCE} percent in everything. Honestly, I'm shocked. Your lowest is "
           f"{said_course(low['title'])} at {low['percent']:.0f} percent.")
    return Reply("saathi_smug", say + age, pages, "saathi_attendance_safe", "every course is safe")


def _tag(c: dict) -> str:
    if c["status"] == "short":
        return f"+{c['mustAttend']}" if c.get("mustAttend") is not None else "SHORT"
    if c["status"] == "risk":
        return f"{c['canMiss']} left" if c.get("canMiss") is not None else "risk"
    return "ok"


def grades_reply(data: dict, text: str = "") -> Reply:
    g = data.get("grades") or {}
    age = _age_note(data, "transcript")
    cgpa, last, change = g.get("cgpa"), g.get("lastSgpa"), g.get("lastChange")
    # 0 % means nothing has been marked yet, not a failing course
    current = [c for c in g.get("current") or [] if c.get("percent")]

    picked = _match_course(text, current)
    if picked:
        c = picked[0]
        say = f"{said_course(c['title'])}: {c['percent']:.0f} percent so far."
        if c.get("grade"):
            say += f" That's a {c['grade']}."
        face = "saathi_smug" if c["percent"] >= 80 else "saathi_think" if c["percent"] >= 60 else "saathi_shock"
        return Reply(face, say + age, [fit(f"{short_course(c['title'])} {c['percent']:.0f}%"
                                          + (f" {c['grade']}" if c.get("grade") else ""))],
                     "saathi_grades_one", f"{c['title']} at {c['percent']:.0f}%")

    if cgpa is None and not current:
        return Reply("saathi_think", "Saathi has no grades for you yet. Sync your grade report "
                     "from the portal first." + age, ["No grades yet"], "saathi_grades_none",
                     "no transcript or marks synced")

    pages = []
    parts = []
    if cgpa is not None:
        pages.append(f"CGPA {cgpa:.2f}")
        parts.append(f"Your CGPA is {cgpa:.2f}")
    if last is not None:
        delta = f" ({change:+.2f})" if change is not None else ""
        pages.append(f"SGPA {last:.2f}{delta}")
        if change is not None and abs(change) >= 0.01:
            parts.append(f"last semester was {last:.2f}, {'up' if change > 0 else 'down'} "
                         f"{abs(change):.2f}")
        else:
            parts.append(f"last semester was {last:.2f}")
    weakest = min(current, key=lambda c: c["percent"]) if current else None
    if weakest:
        pages.append(f"Low: {short_course(weakest['title'])} {weakest['percent']:.0f}%")
    say = ", and ".join(parts) + "." if parts else ""

    if cgpa is None:
        jab, face = "", "saathi_think"
    elif cgpa >= 3.5:
        jab, face = " Fine, you're smart. Don't let it go to your head.", "saathi_smug"
    elif cgpa >= 3.0:
        jab, face = " Solid. Not dean's list solid, but solid.", "saathi_think"
    elif cgpa >= 2.0:
        jab, face = " We need to talk. Preferably with a textbook open.", "saathi_shock"
    else:
        jab, face = " Okay. Deep breath. We fix this together.", "saathi_shock"
    if weakest:
        say += (f" Right now {said_course(weakest['title'])} is your weakest, at "
                f"{weakest['percent']:.0f} percent.")
    return Reply(face, (say + jab).strip() + age, numbered(pages), "saathi_grades",
                 f"CGPA {cgpa}, last SGPA {last}")


def _block_page(block: dict, now: dt.datetime) -> str:
    """"DS now", "DS 5pm" (today), "DS tmrw 5pm", "DS Fri 2:30pm"."""
    start = _local(block["start"])
    course = short_course(block["course"])
    if start <= now:
        return f"{course} now"
    w = when_short(block["start"], now)
    return f"{course} {w}" if w.endswith(("am", "pm")) else f"{course} {w} {_clock(start)}"


def study_reply(data: dict, now: dt.datetime | None = None) -> Reply:
    now = now or dt.datetime.now()
    s = data.get("study") or {}
    blocks = sorted(s.get("blocks") or [], key=lambda b: b["start"])
    ranked = s.get("priorities") or []
    age = _age_note(data, "courses")
    if not blocks and not ranked:
        return Reply("saathi_think", "I don't have a study plan for you. Sync your marks from the "
                     "portal and let Saathi build one." + age, ["No study plan"],
                     "saathi_study_none", "no study plan in Saathi")

    pages, say = [], ""
    if blocks:
        b = blocks[0]
        start = _local(b["start"])
        when = when_said(b["start"], now).replace("due ", "")
        if start <= now:
            say = f"You should be studying {said_course(b['course'])} right now. Yes, now."
        else:
            say = f"Next on your timetable: {said_course(b['course'])}, {when}."
        pages += [_block_page(x, now) for x in blocks[:5]]
    if ranked:
        top = ranked[0]
        why = "; ".join(top.get("reasons") or [])[:120]
        lead = "Most urgent overall" if blocks else "Start with"
        say += (f" {lead}: {said_course(top['title'])}, about {top['hours']:g} hours this week"
                f"{', because ' + why if why else ''}.")
        if len(ranked) > 1:
            say += f" Then {said_course(ranked[1]['title'])}."
        pages += [f"{short_course(p['title'])} {p['hours']:g}h/week" for p in ranked[:4]]
    jab = " You're welcome." if ranked else ""
    return Reply("saathi_write", (say.strip() + jab + age).strip(), numbered(pages), "saathi_study",
                 f"{len(blocks)} study blocks, {len(ranked)} ranked courses")


def reply_for(topic_name: str, data: dict, text: str = "") -> Reply:
    if topic_name == "deadlines":
        return deadlines_reply(data)
    if topic_name == "attendance":
        return attendance_reply(data, text)
    if topic_name == "grades":
        return grades_reply(data, text)
    return study_reply(data)


def error_reply(err: SaathiError) -> Reply:
    pages = {"not_setup": "Set up Saathi first", "auth": "Check sync token",
             "wrong_account": "Wrong account", "network": "Saathi offline",
             "server": "Saathi problem"}
    return Reply("saathi_think", err.message, [pages.get(err.code, "Saathi problem")],
                 f"saathi_{err.code}", err.message)
