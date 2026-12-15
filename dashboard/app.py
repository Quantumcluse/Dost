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

import altair as alt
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
        r = requests.get(API + path, timeout=(0.3, 2))   # connect, read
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


@st.cache_data(ttl=5, show_spinner=False)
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
# Controls
# ---------------------------------------------------------------------------

def csv(table: str) -> bytes:
    # the BOM makes Excel read the degree sign correctly
    return query(f"SELECT * FROM {table} ORDER BY id").to_csv(index=False).encode("utf-8-sig")


def listen(mic: str, name: str):
    _, error = api_post("/listen", {"mic": mic, "sec": CFG["voice"]["listen_s"]})
    if error:
        st.error(error)
    else:
        st.success(f"Listening on {name}. Speak now; the answer appears on the Live tab.")


def controls_tab():
    st.subheader("Type a command")
    with st.form("command", clear_on_submit=True):
        text = st.text_input("Command", placeholder="What is 12 times 7?", max_chars=500)
        sent = st.form_submit_button("Send")
    if sent and text.strip():
        reply, error = api_post("/infer/text", {"text": text})
        if error:
            st.error(error)
        else:
            st.success(f"{reply['say'] or reply['text']}  \n"
                       f"{reply['command']} · confidence {reply['confidence']:.2f} · "
                       f"face {reply['face']}")
            if reply["error"]:
                st.warning(reply["error"])
    elif sent:
        st.warning("Type a command first.")

    st.subheader("Listen")
    dost, laptop = st.columns(2)
    if dost.button("Listen: Dost mic", width="stretch"):
        listen("dost", "Dost's mic")
    if laptop.button("Listen: laptop mic", width="stretch"):
        listen("laptop", "the laptop mic")

    st.subheader("Export CSV")
    if not db_path().is_file():
        st.info("No database yet. It is made when the Dost program first runs.")
        return
    commands, readings = st.columns(2)
    commands.download_button("Export CSV: commands", lambda: csv("interactions"),
                             "interactions.csv", "text/csv", width="stretch")
    readings.download_button("Export CSV: readings", lambda: csv("sensor_readings"),
                             "sensor_readings.csv", "text/csv", width="stretch")


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------

BLUE, ORANGE = "#257de0", "#f47230"


def line(df: pd.DataFrame, column: str, title: str, color: str) -> alt.Chart:
    # one unit of room above and below, so sensor noise doesn't look like a trend
    scale = alt.Scale(domain=[df[column].min() - 1, df[column].max() + 1])
    return alt.Chart(df, height=180).mark_line(color=color, strokeWidth=2).encode(
        x=alt.X("time:T", title=None, axis=alt.Axis(format="%H:%M", tickCount=8)),
        y=alt.Y(f"{column}:Q", title=title, scale=scale),
        tooltip=[alt.Tooltip("time:T", title="Time", format="%d %b %H:%M"),
                 alt.Tooltip(f"{column}:Q", title=title, format=".1f")],
    )


def bars(df: pd.DataFrame, name: str, amount: str, title: str, fmt: str) -> alt.LayerChart:
    base = alt.Chart(df, height=alt.Step(34)).encode(
        x=alt.X(f"{amount}:Q", title=title, axis=alt.Axis(tickCount=5, format="~g")),
        y=alt.Y(f"{name}:N", title=None, sort="-x"),
        tooltip=[alt.Tooltip(f"{name}:N", title="Name"),
                 alt.Tooltip(f"{amount}:Q", title=title, format=fmt)],
    )
    return (base.mark_bar(color=BLUE, size=20, cornerRadiusEnd=4)
            + base.mark_text(align="left", dx=5, color="gray").encode(
                text=alt.Text(f"{amount}:Q", format=fmt)))


def draw(title: str, df: pd.DataFrame, make):
    st.subheader(title)
    if df.empty:
        st.info("No data yet.")
    else:
        st.altair_chart(make(df), width="stretch")


@st.fragment(run_every=REFRESH_S)
def analytics_tab():
    # one point a minute, from the last day of readings (one row a second)
    room = query("""SELECT substr(ts, 1, 16) AS time, avg(temp) AS temp, avg(hum) AS hum
                    FROM sensor_readings
                    WHERE id > (SELECT max(id) FROM sensor_readings) - 86400
                    GROUP BY 1 ORDER BY 1""")
    if not room.empty:
        room["time"] = pd.to_datetime(room["time"])
    draw("1. Temperature and humidity over time", room, lambda df: alt.vconcat(
        line(df, "temp", "Temperature (°C)", BLUE), line(df, "hum", "Humidity (%)", ORANGE)))

    left, right = st.columns(2)
    with left:
        draw("2. Commands by type",
             query("""SELECT command, count(*) AS n FROM interactions
                      WHERE command IS NOT NULL GROUP BY command"""),
             lambda df: bars(df, "command", "n", "Commands", "d"))
    with right:
        draw("3. Faces shown",
             query("""SELECT face, count(*) AS n FROM interactions
                      WHERE face IS NOT NULL GROUP BY face"""),
             lambda df: bars(df, "face", "n", "Times shown", "d"))
    draw("4. Average response time by type",
         query("""SELECT command, avg(response_ms) / 1000 AS seconds FROM interactions
                  WHERE response_ms IS NOT NULL AND command IS NOT NULL GROUP BY command"""),
         lambda df: bars(df, "command", "seconds", "Seconds", ".2f"))


# ---------------------------------------------------------------------------

st.set_page_config(page_title="Dost", layout="wide")
st.title("Dost")
status_bar()
live, controls, analytics = st.tabs(["Live", "Controls", "Analytics"])
with live:
    live_tab()
with controls:
    controls_tab()
with analytics:
    analytics_tab()
