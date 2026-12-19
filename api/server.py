"""FastAPI service (plan section 9.4).

Runs inside the main program (app/main.py) and works through its Core object, so the
main program stays the only owner of the USB port. Open /docs for the automatic page.
"""

from __future__ import annotations

import logging
import threading
from typing import Literal

import uvicorn
from html import escape

from fastapi import FastAPI, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field, field_validator

from api import interface, schemas
from app import fusion, spotify, stt

log = logging.getLogger("dost.api")

MAX_WAV_BYTES = 10_000_000
Command = Literal["weather", "math", "emotion", "room_status", "greeting", "music", "joke",
                  "timer", "memory", "game", "time", "deadlines", "attendance", "grades", "study",
                  "unknown"]


class TextIn(BaseModel):
    text: str = Field(max_length=500, examples=["what is 12 times 7"])
    source: Literal["api", "dashboard"] = "api"

    @field_validator("text")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("text is empty")
        return v.strip()


class Reading(BaseModel):
    temp: float | None = Field(None, examples=[24.6])
    hum: float | None = Field(None, examples=[41.2])
    light: int | None = Field(None, examples=[2310])


class WeatherIn(BaseModel):
    temp: float
    code: int
    desc: str
    cached: bool = False
    age_min: float = 0


class DecisionIn(BaseModel):
    command: Command = Field(examples=["emotion"])
    reading: Reading
    confidence: float = Field(1.0, ge=0, le=1)
    answer: str | None = Field(None, examples=["happy"])
    weather: WeatherIn | None = Field(None, examples=[None])


class ListenIn(BaseModel):
    mic: Literal["dost", "laptop"] = "dost"
    sec: int = Field(3, ge=1, le=5)


class SpotifySettingsIn(BaseModel):
    client_id: str = Field(min_length=1, max_length=64,
                           examples=["0123456789abcdef0123456789abcdef"])


class MusicIn(BaseModel):
    action: Literal["play", "pause", "resume", "next", "previous"] = "play"
    uri: str | None = Field(None, pattern=r"^spotify:track:[A-Za-z0-9]{1,40}$")
    source: Literal["api", "dashboard"] = "api"
    song: str | None = Field(None, max_length=200, examples=["blinding lights"])


def _page(title: str, message: str, ok: bool) -> HTMLResponse:
    colour = "#5b8c6a" if ok else "#b5636b"
    return HTMLResponse(
        f"""<!doctype html><html><head><meta charset="utf-8"><title>{escape(title)}</title></head>
<body style="font-family:system-ui,sans-serif;background:#f6f7fb;color:#2f3441;
display:flex;align-items:center;justify-content:center;height:100vh;margin:0">
<div style="background:#fff;border-radius:16px;padding:32px 40px;max-width:460px;
box-shadow:0 4px 20px rgba(60,70,110,.08);text-align:center">
<h2 style="color:{colour};margin-top:0">{escape(title)}</h2><p>{escape(message)}</p>
<p style="color:#8a90a2">You can close this tab and go back to Dost.</p></div></body></html>""",
        status_code=200 if ok else 400)


def create_app(core) -> FastAPI:
    """core: the running app.core.Core."""
    app = FastAPI(title="Dost API")
    port = core.cfg["api"]["port"]
    hosts = {f"{h}:{port}" for h in ("127.0.0.1", "localhost")}
    dev = {f"http://{h}:5173" for h in ("127.0.0.1", "localhost")}      # npm run dev
    interface.guard(app, hosts, {f"http://{h}" for h in hosts} | dev)

    @app.get("/health")
    def health():
        """Is everything running and connected."""
        connected, speech = core.link.connected, stt.is_loaded()
        return {
            "status": "ok" if connected and speech else "degraded",
            "connected": connected,
            "speech_model": speech,
            "simulator": core.sim is not None,
            "database": str(core.db.path.resolve()),
        }

    @app.post("/infer/text", response_model=schemas.Result)
    def infer_text(body: TextIn):
        """Typed command -> command type, confidence, answer, face."""
        return core.handle_text(body.text, source=body.source)

    @app.post("/infer/audio", response_model=schemas.Result)
    def infer_audio(file: UploadFile):
        """WAV file -> the same, plus the words heard."""
        data = file.file.read(MAX_WAV_BYTES + 1)
        if len(data) > MAX_WAV_BYTES:
            raise HTTPException(413, "the WAV file is too big (10 MB at most)")
        try:
            pcm = stt.wav_to_pcm(data)
        except ValueError:
            raise HTTPException(400, "not a readable WAV file") from None
        result = core.handle_audio(pcm, source="api")
        if result["error"] == "speech-to-text failed":
            raise HTTPException(503, result["error"])
        return result

    @app.post("/decision")
    def decision(body: DecisionIn):
        """Command type and readings -> the decision only. Nothing is sent to Dost."""
        wx = body.weather.model_dump() if body.weather else None
        if wx is None and body.command == "weather":
            wx = core.get_weather()
        return fusion.decide(body.command, body.confidence, body.answer,
                             body.reading.model_dump(), core.cfg, weather=wx).as_dict()

    @app.get("/history", response_model=list[schemas.Interaction])
    def history(limit: int = Query(20, ge=1, le=500)):
        """Latest commands, newest first."""
        return core.db.recent_interactions(limit)

    @app.get("/state", response_model=schemas.State)
    def state():
        """Live readings, current face, LED, servo, connection."""
        return core.state()

    @app.post("/listen")
    def listen(body: ListenIn | None = None):
        """Start recording. The result appears in /state and /history."""
        body = body or ListenIn()
        if body.mic == "laptop":
            if not core.listen_laptop(body.sec):
                raise HTTPException(409, "the laptop mic is already recording")
        elif not core.link.connected:
            raise HTTPException(503, "Dost is not connected")
        else:
            core.listen(body.sec)
        return {"listening": True, "mic": body.mic, "sec": body.sec}

    # ----- Spotify -----

    @app.get("/spotify/status")
    def spotify_status():
        """Is Spotify connected, and what's playing."""
        return core.spotify.status()

    @app.get("/spotify/settings")
    def spotify_settings():
        """The saved Client ID and the redirect URI to add to your Spotify app."""
        sp = core.spotify
        return {"client_id": sp.client_id, "redirect_uri": sp.redirect_uri,
                "configured": sp.configured, "connected": sp.connected,
                "account": sp.data.get("account"), "product": sp.data.get("product")}

    @app.post("/spotify/settings")
    def save_spotify_settings(body: SpotifySettingsIn):
        """Saves your Spotify app's Client ID."""
        try:
            core.spotify.set_client_id(body.client_id)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        return spotify_settings()

    @app.get("/spotify/login", include_in_schema=False)
    def spotify_login():
        try:
            return RedirectResponse(core.spotify.login_url())
        except spotify.SpotifyError as e:
            return _page("Spotify isn't set up", e.message, ok=False)

    @app.get("/spotify/callback", include_in_schema=False)
    def spotify_callback(code: str | None = None, state: str | None = None,
                         error: str | None = None):
        if error or not code or not state:
            why = "you didn't allow access" if error == "access_denied" else (error or "no code")
            return _page("Spotify not connected", f"Spotify said: {why}.", ok=False)
        try:
            core.spotify.finish_login(code, state)
        except spotify.SpotifyError as e:
            return _page("Spotify not connected", e.message, ok=False)
        who = core.spotify.data.get("account") or "your account"
        note = "" if core.spotify.data.get("product") in (None, "premium") else \
            " Note: playing songs needs Spotify Premium."
        return _page("Spotify connected", f"Dost can now play music on {who}.{note}", ok=True)

    @app.post("/spotify/disconnect")
    def spotify_disconnect():
        """Forgets the Spotify login (the Client ID is kept)."""
        core.spotify.disconnect()
        return spotify_settings()

    @app.post("/spotify/play", response_model=schemas.Result)
    def spotify_play(body: MusicIn):
        """Play a song (or resume), pause, or skip. Dost reacts as for a spoken command."""
        if body.action == "play" and body.uri:
            return core.music(f"play:{body.uri}", source=body.source)
        action = f"play:{body.song.strip()}" if body.action == "play" and body.song and \
            body.song.strip() else body.action
        return core.music(action, source=body.source)

    interface.add_routes(app, core)
    return app


def start(core, host: str, port: int) -> uvicorn.Server:
    """Runs the API on its own thread. If it can't start (port in use), that is
    logged and the rest of the program goes on."""
    server = uvicorn.Server(uvicorn.Config(create_app(core), host=host, port=port,
                                           log_level="warning", timeout_graceful_shutdown=2))

    def run():
        try:
            server.run()
        except SystemExit:      # uvicorn exits like this when the port is in use
            pass
        if not server.started:
            log.error("the API could not start on port %d", port)

    threading.Thread(target=run, name="dost-api", daemon=True).start()
    return server
