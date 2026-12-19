"""The routes behind the React interface, and the interface itself."""

from __future__ import annotations

import asyncio
import csv
import datetime as dt
import io
import json
import logging
from typing import Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api import schemas as s
from app import journal, settings, timers, voice, weather
from app.core import ROOT
from app.saathi import SaathiError
from app.spotify import SpotifyError

log = logging.getLogger("dost.api")
PING_S = 10


class ReactIn(BaseModel):
    face: s.Face = "neutral"
    text: str = Field("", max_length=120)
    led: list[int] | None = Field(None, min_length=3, max_length=3)
    buzz: Literal["none", "short", "double", "alert"] = "none"
    seconds: float = Field(30, ge=1, le=600)


class TimerIn(BaseModel):
    minutes: float = Field(gt=0, le=timers.MAX_S / 60)
    kind: Literal["timer", "focus"] = "timer"


class GameIn(BaseModel):
    action: Literal["start", "tap", "choose", "stop"]
    kind: Literal["reaction", "rps"] | None = None
    hand: Literal["rock", "paper", "scissors"] | None = None


class DateIn(BaseModel):
    label: str = Field(min_length=1, max_length=60)
    day: dt.date
    yearly: bool = False


class SayIn(BaseModel):
    text: str = Field(min_length=1, max_length=200)


class SaathiIn(BaseModel):
    url: str | None = Field(None, max_length=200, examples=["https://saathi-au.vercel.app"])
    email: str | None = Field(None, max_length=120, examples=["student@students.au.edu.pk"])
    token: str | None = Field(None, max_length=200, description="the sync token from Saathi's Settings")


class ModeIn(BaseModel):
    mode: s.Mode


def _sse(event: str, data, seq: int | None = None) -> str:
    head = f"id: {seq}\n" if seq else ""
    return f"{head}event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def guard(app: FastAPI, hosts: set[str], origins: set[str]):
    """Only Dost's own page may change anything or listen in. Without this, any website open
    in a browser on this laptop could make Dost record. Programs that send no Origin
    (api/client.py, the Streamlit dashboard) are not browsers and pass."""

    @app.middleware("http")
    async def check(request: Request, call_next):
        if request.headers.get("host", "") not in hosts:        # a foreign name for this address
            return JSONResponse({"detail": "unknown host"}, 403)
        if request.method not in ("GET", "HEAD") or request.url.path == "/events":
            origin = request.headers.get("origin")
            foreign = origin not in origins if origin else \
                request.headers.get("sec-fetch-site") in ("cross-site", "same-site")
            if foreign:
                return JSONResponse({"detail": "only Dost's own page may do this"}, 403)
        response = await call_next(request)
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response


def add_routes(app: FastAPI, core) -> None:
    r = APIRouter()

    # ----- live -----

    @r.get("/events", response_class=StreamingResponse)
    async def live_events():
        """Server-Sent Events: "state" (the whole state, first thing and after every
        change), "sensors" (every second), "speech", "interaction" and "settings"."""
        async def stream():
            sub = core.hub.subscribe()
            try:
                yield "retry: 1000\n\n"
                yield _sse("state", await asyncio.to_thread(core.state))
                while True:
                    try:
                        item = await asyncio.wait_for(sub.queue.get(), PING_S)
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
                        continue
                    if item is None:
                        return
                    if sub.overflowed:
                        sub.overflowed = False
                        yield _sse("state", await asyncio.to_thread(core.state))
                    seq, event, data = item
                    yield _sse(event, data, seq)
            finally:
                core.hub.unsubscribe(sub)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache"})

    # ----- the past -----

    @r.get("/interactions", response_model=list[s.Interaction])
    def interactions(limit: int = Query(40, ge=1, le=200), before: int | None = None,
                     search: str | None = Query(None, max_length=100)):
        """What was said, newest first. before: an id, for older ones."""
        return core.db.history(limit, before, search=search)

    @r.get("/readings", response_model=s.Series)
    def readings(hours: float = Query(24, gt=0, le=24 * 31), points: int = Query(240, ge=10, le=1000)):
        """Averages for a chart. None where there was no valid value."""
        return core.db.readings(hours, points)

    @r.get("/analytics", response_model=s.Analytics)
    def analytics(days: int = Query(7, ge=1, le=366)):
        return core.db.analytics(days)

    @r.get("/journal", response_model=list[s.JournalDay])
    def read_journal(days: int = Query(7, ge=1, le=31)):
        """The last days in Dost's own words."""
        today = dt.date.today()
        out = []
        for back in range(days):
            day = today - dt.timedelta(days=back)
            rows, light = core.db.day(day)
            if back and not rows and not light:
                continue
            out.append({"date": day.isoformat(), "lines": journal.write(day, rows, light, not back)})
        return out

    @r.get("/export/{table}.csv", response_class=StreamingResponse)
    def export(table: Literal["interactions", "sensor_readings"]):
        def rows():
            yield "﻿"          # makes Excel read the file as UTF-8
            for row in core.db.export(table):
                buf = io.StringIO()
                # a cell starting with = would run as a formula in Excel
                csv.writer(buf).writerow(
                    [f"'{v}" if isinstance(v, str) and v[:1] in ("=", "+", "@", "-") else v for v in row])
                yield buf.getvalue()
        return StreamingResponse(rows(), media_type="text/csv", headers={
            "Content-Disposition": f'attachment; filename="dost_{table}.csv"'})

    # ----- the device, by hand -----

    @r.post("/device/react", response_model=s.Ok)
    def react(body: ReactIn):
        """Shows a face, a message or a light for a while."""
        if body.led and not all(0 <= v <= 255 for v in body.led):
            raise HTTPException(422, "led values go from 0 to 255")
        core.react(body.face, body.text.strip(), body.led, body.buzz, body.seconds)
        return {}

    @r.post("/device/{action}", response_model=s.Ok)
    def device(action: Literal["clear", "sleep", "wake", "pet"]):
        getattr(core, action)()
        return {}

    @r.post("/timer", response_model=s.Result)
    def start_timer(body: TimerIn):
        return core.start_timer(max(1, round(body.minutes * 60)), body.kind, "dashboard")

    @r.delete("/timer", response_model=s.Ok)
    def stop_timer():
        core.set_timer(0)
        return {}

    @r.post("/game", response_model=s.State)
    def game(body: GameIn):
        """Starts a game, taps, chooses a hand or stops. The tap is timed when it arrives here."""
        if body.action == "start" and body.kind is None:
            raise HTTPException(422, "say which game: reaction or rps")
        if body.action == "choose" and body.hand is None:
            raise HTTPException(422, "say which hand: rock, paper or scissors")
        core.play(body.action, body.kind or body.hand or "")
        return core.state()

    # ----- Saathi, the study personality -----

    @r.post("/mode", response_model=s.Result)
    def change_mode(body: ModeIn):
        """Transforms Dost into Saathi (study mode), or back."""
        return core.transform(body.mode, source="dashboard")

    @r.get("/saathi", response_model=s.SaathiSettings)
    def saathi_settings():
        """The Saathi website and the student account it is read for."""
        return core.saathi.settings()

    @r.put("/saathi", response_model=s.SaathiSettings)
    def save_saathi(body: SaathiIn):
        """Saves the site, the student account and the sync token (each only if given)."""
        try:
            return core.saathi.configure(body.url, body.email, body.token)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None

    @r.post("/saathi/check", response_model=s.SaathiSettings)
    def check_saathi():
        """Asks Saathi now, to see that the account and token work."""
        try:
            core.saathi.fetch(force=True)
        except SaathiError as e:
            raise HTTPException(400 if e.code in ("not_setup", "auth", "wrong_account") else 502,
                                e.message) from None
        return core.saathi.settings()

    @r.delete("/saathi/token", response_model=s.SaathiSettings)
    def forget_saathi():
        """Forgets the sync token (the site and the account stay)."""
        return core.saathi.forget()

    @r.get("/focus", response_model=s.Focus)
    def focus():
        """How much you focused today and on each of the last 7 days."""
        return core.focus()

    # ----- what you told Dost about you -----

    @r.get("/memory", response_model=s.AboutYou)
    def about_you():
        return core.memory.everything()

    @r.post("/memory/dates", response_model=s.AboutYou)
    def add_date(body: DateIn):
        if body.day < dt.date.today() and not body.yearly:
            raise HTTPException(422, "that day is already over")
        core.memory.add_event(body.label.strip(), body.day, body.yearly)
        core._publish()
        return core.memory.everything()

    @r.delete("/memory/dates/{date_id}", response_model=s.AboutYou)
    def delete_date(date_id: int):
        core.memory.delete_event(date_id)
        core._publish()
        return core.memory.everything()

    @r.delete("/memory/facts/{key}", response_model=s.AboutYou)
    def forget_fact(key: str):
        if key.startswith("like:"):
            core.memory.forget_like(key[5:])
        else:
            core.memory.forget(key)
        core._publish()
        return core.memory.everything()

    @r.delete("/memory", response_model=s.AboutYou)
    def forget_everything():
        core.memory.forget_all()
        core._publish()
        return core.memory.everything()

    # ----- settings, voice, weather, logs -----

    @r.get("/settings")
    def read_settings() -> dict:
        return {"values": core.settings.all(), "defaults": core.settings.defaults}

    @r.patch("/settings")
    def change_settings(changes: dict) -> dict:
        try:
            core.change_settings(changes)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        return read_settings()

    @r.get("/voice", response_model=s.VoiceInfo)
    def voice_info():
        try:
            found = voice.devices()
        except Exception as e:  # noqa: BLE001 - no sound card at all
            log.warning("no audio devices: %s", e)
            found = {"outputs": [], "inputs": []}
        return {**core.voice.info(), **found}

    @r.post("/voice/say", response_model=s.Ok)
    def say(body: SayIn):
        """Reads a sentence aloud, to try the voice."""
        core.voice.say(body.text, "answer")
        return {}

    @r.post("/voice/stop", response_model=s.Ok)
    def stop():
        core.hush()
        return {}

    @r.get("/weather", response_model=s.Weather)
    def read_weather():
        try:
            return {**weather.recent_weather(), "place": weather.PLACE}
        except RuntimeError:
            raise HTTPException(503, "no weather right now") from None

    @r.get("/spotify/search", response_model=list[s.Track])
    def search(q: str = Query(min_length=1, max_length=200)):
        try:
            return core.spotify.find(q)
        except SpotifyError as e:
            raise HTTPException(503, e.message) from None

    @r.get("/logs", response_model=list[s.LogLine])
    def logs():
        return list(core.log_tail)

    app.include_router(r)

    # ----- the interface -----

    dist = next((p for p in (ROOT / "web" / "dist", ROOT / "web") if (p / "index.html").is_file()
                 and (p / "assets").is_dir()), None)
    if dist is None:
        @app.get("/", include_in_schema=False)
        def not_built():
            return JSONResponse({"detail": "The interface isn't built yet: run "
                                           "'npm install' and 'npm run build' in the web folder."}, 503)
        return

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/", StaticFiles(directory=dist), name="web")
