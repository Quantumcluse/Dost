"""Dost dashboard (plan section 9.5).

    streamlit run dashboard/app.py
    streamlit run dashboard/app.py -- --db data/sample.db    # look at another database

Live data and controls go through the API of the running Dost program; history and
charts are read from its database. The dashboard never touches the USB port.
"""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

import pandas as pd
import requests
import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parent.parent
REFRESH_S = 1

with open(ROOT / "app" / "config.yaml", encoding="utf-8") as f:
    CFG = yaml.safe_load(f)
API = f"http://{CFG['api']['host']}:{CFG['api']['port']}"

parser = argparse.ArgumentParser()
parser.add_argument("--db", type=Path, help="database file (default: the running program's)")
ARGS = parser.parse_args()


# ---------------------------------------------------------------------------
# API and database
# ---------------------------------------------------------------------------

def api_get(path: str):
    """The reply, or None if the Dost program can't be reached."""
    try:
        r = requests.get(API + path, timeout=2)
        r.raise_for_status()
        return r.json()
    except (requests.RequestException, ValueError):
        return None


def api_post(path: str, body: dict) -> tuple[dict | None, str | None]:
    """-> (reply, None) or (None, what went wrong)"""
    try:
        r = requests.post(API + path, json=body, timeout=20)
    except requests.RequestException:
        return None, "The Dost program can't be reached. Is app/main.py running?"
    if not r.ok:
        try:
            detail = r.json().get("detail")
        except ValueError:
            detail = None
        return None, f"{detail if isinstance(detail, str) else 'Request refused'} (HTTP {r.status_code})"
    return r.json(), None


def db_path() -> Path:
    if ARGS.db:
        return ARGS.db
    health = api_get("/health")     # the running program knows which file it writes
    return Path(health["database"]) if health else ROOT / CFG["db"]["path"]


def query(sql: str) -> pd.DataFrame:
    """Reads the database without ever writing to it. Empty if there is none yet."""
    path = db_path()
    if not path.is_file():
        return pd.DataFrame()
    con = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
    try:
        return pd.read_sql_query(sql, con)
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Live
# ---------------------------------------------------------------------------

@st.fragment(run_every=REFRESH_S)
def status_bar():
    state = api_get("/state")
    if state is None:
        st.error("The Dost program is not running, so there is no live data. "
                 "Start it with: python app/main.py", icon="🔴")
    elif not state["connected"]:
        st.error("Dost is disconnected. Check the USB cable. Reconnecting...", icon="🔴")


def value(v, unit: str = "", digits: int = 1) -> str:
    if v is None:
        return "–"
    return (f"{v:.{digits}f}" if isinstance(v, (int, float)) else str(v)) + unit


@st.fragment(run_every=REFRESH_S)
def live_tab():
    state = api_get("/state")
    if state is None:
        st.info("No live data.")
        return

    reading = state["reading"] or {}
    if not state["connected"]:
        st.caption("Dost is disconnected: these are the last known values.")
    elif reading and not reading["ok"]:
        st.caption("A sensor gave a bad reading: the last good value is shown.")
    temp, hum, light = st.columns(3)
    temp.metric("Temperature", value(reading.get("temp"), " °C"))
    hum.metric("Humidity", value(reading.get("hum"), " %"))
    light.metric("Light (0–4095)", value(reading.get("light"), digits=0))

    history = api_get("/history?limit=20") or []
    last = next((h for h in history if h["source"] != "idle"), None)
    words, command = st.columns(2)
    words.markdown("Last words heard")
    words.text((last["heard"] or "(nothing)") if last else "–")     # can be a long sentence
    command.metric("Command type", last["command"] if last else "–")

    rule, why = st.columns(2)
    rule.metric("Rule used", value(state["rule"]))
    why.markdown("Why")
    why.write(value(state["reason"]))

    face, servo, led, buzzer = st.columns(4)
    face.metric("Current face", value(state["face"]))
    servo.metric("Servo", value(state["servo"]))
    buzzer.metric("Buzzer", value(state["buzz"]))
    led.markdown("LED colour")
    if state["led"] is None:
        led.write("–")
    else:
        r, g, b = (int(v) for v in state["led"])
        led.markdown(
            f'<span style="display:inline-block;width:1.4em;height:1.4em;border-radius:50%;'
            f'border:1px solid #888;vertical-align:middle;background:rgb({r},{g},{b})"></span> '
            f'{"off" if r == g == b == 0 else f"{r}, {g}, {b}"}', unsafe_allow_html=True)


# ---------------------------------------------------------------------------

st.set_page_config(page_title="Dost", layout="wide")
st.title("Dost")
status_bar()
live, = st.tabs(["Live"])
with live:
    live_tab()
