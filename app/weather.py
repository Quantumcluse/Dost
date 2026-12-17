"""Weather lookup (plan section 8, step 3b).

Asks Open-Meteo for Islamabad and gives up after 3 seconds. The last good answer is
saved with its time; with no internet that saved answer is returned with its age.

Contract: get_weather() -> dict
"""

from __future__ import annotations

import datetime as dt
import json
import logging
from pathlib import Path

import requests

log = logging.getLogger("dost.weather")

URL = "https://api.open-meteo.com/v1/forecast"
LATITUDE = 33.68
LONGITUDE = 73.05
PLACE = "Islamabad"
TIMEOUT_S = 3
FRESH_MIN = 10      # the interface may reuse an answer this old

# last good answer; main.py keeps it next to the database
saved_path = Path(__file__).resolve().parent.parent / "data" / "weather.json"

# WMO weather codes -> short words for the screen
DESCRIPTIONS = {
    0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Cloudy",
    45: "Fog", 48: "Fog",
    51: "Drizzle", 53: "Drizzle", 55: "Drizzle", 56: "Icy drizzle", 57: "Icy drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Icy rain", 67: "Icy rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow",
    80: "Showers", 81: "Showers", 82: "Heavy showers", 85: "Snow showers", 86: "Snow showers",
    95: "Thunderstorm", 96: "Thunderstorm", 99: "Thunderstorm",
}


def configure(cfg: dict | None):
    """Another place (config: weather.place, latitude, longitude)."""
    global LATITUDE, LONGITUDE, PLACE
    if cfg and (cfg.get("latitude"), cfg.get("longitude")) != (None, None):
        LATITUDE, LONGITUDE, PLACE = cfg["latitude"], cfg["longitude"], cfg.get("place") or ""


def _fetch() -> dict:
    r = requests.get(URL, timeout=TIMEOUT_S, params={
        "latitude": LATITUDE, "longitude": LONGITUDE,
        "current": "temperature_2m,weather_code",
    })
    r.raise_for_status()
    current = r.json()["current"]
    code = int(current["weather_code"])
    return {
        "temp": float(current["temperature_2m"]),
        "code": code,
        "desc": DESCRIPTIONS.get(code, "Weather"),
        "time": dt.datetime.now().isoformat(timespec="seconds"),
        "at": [LATITUDE, LONGITUDE],
    }


def _save(answer: dict) -> None:
    try:
        saved_path.parent.mkdir(parents=True, exist_ok=True)
        saved_path.write_text(json.dumps(answer), encoding="utf-8")
    except OSError as e:
        log.warning("could not save the weather: %s", e)


def _load_saved() -> dict | None:
    """The saved answer with its age, or None if there is none (or it is broken)."""
    try:
        saved = json.loads(saved_path.read_text(encoding="utf-8"))
        if saved.get("at", [LATITUDE, LONGITUDE]) != [LATITUDE, LONGITUDE]:
            return None         # saved for another place
        age = dt.datetime.now() - dt.datetime.fromisoformat(saved["time"])
        return {
            "temp": float(saved["temp"]), "code": int(saved["code"]),
            "desc": str(saved["desc"]), "time": saved["time"], "cached": True,
            "age_min": max(0.0, round(age.total_seconds() / 60, 1)),
        }
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def get_weather() -> dict:
    """Returns {"temp": float, "code": int, "desc": str, "time": str,
    "cached": bool, "age_min": float}. Raises only if there is no fresh answer
    and no saved one."""
    try:
        answer = _fetch()
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        saved = _load_saved()
        if saved is None:
            raise RuntimeError(f"no fresh weather and no saved weather: {e}") from e
        log.warning("no fresh weather, using the saved answer: %s", e)
        return saved
    _save(answer)
    answer.pop("at")
    return {**answer, "cached": False, "age_min": 0.0}


def recent_weather() -> dict:
    """get_weather(), but an answer from the last few minutes is used again. For the
    interface, which asks often."""
    saved = _load_saved()
    if saved and saved["age_min"] < FRESH_MIN:
        return {**saved, "cached": False}
    return get_weather()
