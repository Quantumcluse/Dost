"""The shapes of the API's replies. web/src/live/api.ts is generated from these
(npm run types), so the interface and the program can't disagree unnoticed."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

Face = Literal["neutral", "happy", "sad", "sleepy", "confused", "hot", "listening", "offline",
               "angry", "music", "joke", "laugh", "smug", "curious", "thinking", "love",
               "saathi", "saathi_read", "saathi_think", "saathi_write", "saathi_smug", "saathi_shock",
               "transform"]
Mode = Literal["dost", "saathi"]     # Dost, or Saathi the study personality
Mood = Literal["cheerful", "proud", "sleepy", "calm", "quiet"]   # app/mood.py
Activity = Literal["idle", "listening", "thinking", "speaking"]
SensorStatus = Literal["valid", "invalid", "missing", "stale", "disconnected"]


class Sensor(BaseModel):
    value: float | None
    status: SensorStatus
    age_s: float | None


class Sensors(BaseModel):
    temp: Sensor
    hum: Sensor
    light: Sensor
    dark: bool | None


class Speech(BaseModel):
    text: str
    duration_ms: int
    started_at: float


class SpeechEvent(Speech):
    loudness: list[float]
    step_ms: int
    heard_in_ms: int = 0        # the speaker's delay: the voice is heard this long after the event


class Music(BaseModel):
    playing: bool
    track: str | None
    artist: str | None
    image: str | None
    device: str | None
    uri: str | None
    progress_ms: int | None
    duration_ms: int | None
    at: float | None            # when progress_ms was read (seconds since 1970)
    connected: bool
    configured: bool
    account: str | None


class TimerState(BaseModel):
    kind: Literal["timer", "focus"]
    total_s: int
    ends_at: float


class Soon(BaseModel):
    """A date coming up: one you count down to, or your birthday."""
    id: int | None
    label: str
    day: str                    # YYYY-MM-DD
    days: int                   # from today
    yearly: bool
    kind: Literal["event", "birthday"]


class Fact(BaseModel):
    key: str
    label: str
    value: str


class Throw(BaseModel):
    you: Literal["rock", "paper", "scissors"]
    me: Literal["rock", "paper", "scissors"]
    winner: Literal["you", "me", "draw"]


class Game(BaseModel):
    kind: Literal["reaction", "rps"]
    phase: str          # reaction: wait, go, done, early, slow; rps: choose, counting, shown
    rounds: int
    ms: int | None      # reaction: the last time, from "NOW!" to the tap arriving here
    best_ms: int | None
    you: int | None     # rps: the score
    me: int | None
    last: Throw | None


class Beat(BaseModel):
    bpm: float
    at: float           # time.time() of one beat; the others fall every 60/bpm seconds from it
    confidence: float


class FocusDay(BaseModel):
    day: str            # YYYY-MM-DD
    seconds: int
    sessions: int
    finished: int


class Focus(BaseModel):
    today_s: int
    week_s: int         # the last 7 days, today too
    days: list[FocusDay]    # the last 7 days, oldest first


class AboutYou(BaseModel):
    facts: list[Fact]
    likes: list[str]
    dates: list[Soon]


class Device(BaseModel):
    connected: bool
    simulator: bool
    port: str | None
    firmware: str | None
    proto: int
    last_ack_ms: float | None
    last_touch: float | None


class Problem(BaseModel):
    code: str
    message: str


class Weather(BaseModel):
    place: str
    temp: float
    code: int
    desc: str
    time: str
    cached: bool
    age_min: float


class State(BaseModel):
    connected: bool
    reading: dict | None
    face: Face
    text: str
    led: list[int] | None
    servo: str | int | None
    buzz: str | None
    rule: str
    reason: str
    asleep: bool
    joke_waiting: bool
    music_playing: bool
    music_track: str | None
    activity: Activity
    layer: str
    listen_until: float | None
    speech: Speech | None
    music: Music
    timer: TimerState | None
    device: Device
    sensors: Sensors
    problems: list[Problem]
    voice_on: bool
    soon: Soon | None
    outside: Weather | None     # looked at every few minutes; None until the first look
    game: Game | None
    beat: Beat | None   # heard from the laptop's sound while a song plays; None: no clear beat
    mode: Mode
    mood: Mood                  # his mood of the day: idle moments and line choice, never answers


class SaathiAccount(BaseModel):
    email: str | None
    name: str | None


class SaathiSettings(BaseModel):
    url: str                    # the Saathi website
    email: str | None           # the student account Saathi is read for
    token_set: bool             # the sync token itself is never sent back
    configured: bool
    account: SaathiAccount | None   # who Saathi said the token belongs to, once checked
    error: str | None           # the last problem talking to Saathi


class Interaction(BaseModel):
    id: int
    ts: str
    source: str | None
    heard: str | None
    command: str | None
    confidence: float | None
    answer: str | None
    rule: str | None
    face: str | None
    response_ms: float | None
    error: str | None


class Result(BaseModel):
    heard: str
    command: str
    confidence: float
    answer: str | None
    face: Face
    text: str
    say: str
    rule: str
    reason: str
    led: list[int] | None
    servo: str | int | None
    buzz: str
    response_ms: float | None
    error: str | None


class Series(BaseModel):
    start: float
    step_s: float
    temp: list[float | None]
    hum: list[float | None]
    light: list[float | None]


class Count(BaseModel):
    name: str | int
    count: int


class ResponseTime(BaseModel):
    count: int
    median: float | None
    slowest: float | None


class Analytics(BaseModel):
    days: int
    commands: int
    spoken: int
    not_understood: int
    errors: int
    typed_ms: ResponseTime
    voice_ms: ResponseTime
    commands_by_type: list[Count]
    faces: list[Count]
    by_hour: list[Count]
    by_day: list[Count]


class JournalDay(BaseModel):
    date: str
    lines: list[str]


class Track(BaseModel):
    uri: str
    track: str
    artist: str
    album: str | None
    image: str | None
    duration_ms: int | None


class LogLine(BaseModel):
    at: float
    level: str
    name: str
    message: str


class VoiceEngine(BaseModel):
    name: str
    label: str


class VoiceInfo(BaseModel):
    engine: str | None
    label: str
    available: list[VoiceEngine]
    outputs: list[str]
    inputs: list[str]


class Ok(BaseModel):
    ok: bool = True
