"""FastAPI service (plan section 9.4).

Runs inside the main program (app/main.py) and works through its Core object, so the
main program stays the only owner of the USB port. Open /docs for the automatic page.
"""

from __future__ import annotations

import logging
import threading
from typing import Literal

import uvicorn
from fastapi import FastAPI, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, field_validator

from app import fusion, stt

log = logging.getLogger("dost.api")

MAX_WAV_BYTES = 10_000_000
Command = Literal["weather", "math", "emotion", "room_status", "greeting", "unknown"]


class TextIn(BaseModel):
    text: str = Field(max_length=500, examples=["what is 12 times 7"])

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


def create_app(core) -> FastAPI:
    """core: the running app.main.Core."""
    app = FastAPI(title="Dost API")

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

    @app.post("/infer/text")
    def infer_text(body: TextIn):
        """Typed command -> command type, confidence, answer, face."""
        return core.handle_text(body.text, source="api")

    @app.post("/infer/audio")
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

    @app.get("/history")
    def history(limit: int = Query(20, ge=1, le=500)):
        """Latest commands, newest first."""
        return core.db.recent_interactions(limit)

    @app.get("/state")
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

    return app


def start(core, host: str, port: int) -> uvicorn.Server:
    """Runs the API on its own thread. If it can't start (port in use), that is
    logged and the rest of the program goes on."""
    server = uvicorn.Server(uvicorn.Config(create_app(core), host=host, port=port,
                                           log_level="warning"))

    def run():
        try:
            server.run()
        except SystemExit:      # uvicorn exits like this when the port is in use
            pass
        if not server.started:
            log.error("the API could not start on port %d", port)

    threading.Thread(target=run, name="dost-api", daemon=True).start()
    return server
