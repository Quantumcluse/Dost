"""Dost dashboard (plan section 9.5).

    streamlit run dashboard/app.py
    streamlit run dashboard/app.py -- --db data/sample.db    # look at another database

Live data and controls go through the API of the running Dost program; history and
charts are read from its database. The dashboard never touches the USB port.
The colours come from .streamlit/config.toml.
"""

from __future__ import annotations

import argparse
import html
import sqlite3
from pathlib import Path

import altair as alt
import pandas as pd
import requests
import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parent.parent
REFRESH_S = 1
MUSIC_REFRESH_S = 3

with open(ROOT / "app" / "config.yaml", encoding="utf-8") as f:
    CFG = yaml.safe_load(f)
API = f"http://{CFG['api']['host']}:{CFG['api']['port']}"

parser = argparse.ArgumentParser()
parser.add_argument("--db", type=Path, help="database file (default: the running program's)")
ARGS = parser.parse_args()

FACES = {
    "happy": "😊", "sad": "😢", "sleepy": "😴", "confused": "😕", "hot": "🥵",
    "neutral": "🙂", "listening": "👂", "offline": "🔌", "angry": "😠",
    "music": "🎵", "joke": "💬", "laugh": "😂",
}

# soft and calm, but still clear on the white cards (checked for contrast and colour blindness)
BLUE, PEACH = "#5b7fd6", "#d06a3f"
INK, INK_SOFT, GRID = "#2f3441", "#7a8194", "#eceef4"

CSS = """
<style>
.block-container {padding-top: 2.2rem; max-width: 1200px;}
h1, h2, h3 {letter-spacing: -0.01em; font-weight: 600;}
div[data-testid="stMetric"] {
    background: #ffffff; border: 1px solid #e3e7f1; border-radius: 14px;
    padding: 14px 18px; box-shadow: 0 1px 3px rgba(60, 70, 110, .05);
}
div[data-testid="stMetricLabel"] p {color: #7a8194; font-size: .85rem;}
div[data-testid="stMetricValue"] {font-size: 1.6rem; color: #2f3441;}
div[data-testid="stVerticalBlockBorderWrapper"] {background: #ffffff;}
.stTabs [data-baseweb="tab-list"] {gap: 6px;}
.stTabs [data-baseweb="tab"] {padding: 6px 16px; border-radius: 10px 10px 0 0;}
.dost-sub {color: #7a8194; margin-top: -0.6rem; margin-bottom: 1rem;}
.pill {display: inline-block; padding: 3px 12px; border-radius: 999px; font-size: .82rem;
       font-weight: 500;}
.pill.ok {background: #e3f1e8; color: #3d6b4c;}
.pill.bad {background: #f8e4e6; color: #8f4a52;}
.pill.wait {background: #eef1f8; color: #5a6178;}
.face-card {text-align: center; padding: 6px 0 2px 0;}
.face-card .emoji {font-size: 4.2rem; line-height: 1.1;}
.face-card .name {font-size: 1.15rem; font-weight: 600; color: #2f3441; margin-top: 4px;}
.face-card .screen {color: #7a8194; font-size: .9rem; margin-top: 2px; min-height: 1.3em;}
.label {color: #7a8194; font-size: .85rem; margin-bottom: 2px;}
.big {font-size: 1.05rem; color: #2f3441;}
.led {display: inline-block; width: 1.1em; height: 1.1em; border-radius: 50%;
      border: 1px solid #d5d9e4; vertical-align: -0.15em; margin-right: 6px;}
.song {font-weight: 600; color: #2f3441; line-height: 1.25;}
.artist {color: #7a8194; font-size: .88rem;}
.eq {display: inline-flex; gap: 2px; align-items: flex-end; height: 12px; margin-right: 6px;}
.eq span {width: 3px; background: #6f86d6; border-radius: 2px; animation: eq 0.9s infinite ease-in-out;}
.eq span:nth-child(2) {animation-delay: .15s;} .eq span:nth-child(3) {animation-delay: .3s;}
@keyframes eq {0%, 100% {height: 3px;} 50% {height: 12px;}}
</style>
"""


# ---------------------------------------------------------------------------
# API and database
# ---------------------------------------------------------------------------

def api_get(path: str):
    """The reply, or None if the Dost program can't be reached."""
    try:
        r = requests.get(API + path, timeout=(0.3, 4))   # connect, read
        r.raise_for_status()
        return r.json()
    except (requests.RequestException, ValueError):
        return None


def api_post(path: str, body: dict | None = None) -> tuple[dict | None, str | None]:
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


def esc(v) -> str:
    return html.escape(str(v))


def value(v, unit: str = "", digits: int = 1) -> str:
    if v is None:
        return "–"
    return (f"{v:.{digits}f}" if isinstance(v, (int, float)) else str(v)) + unit


# ---------------------------------------------------------------------------
# Header and sidebar (on every page)
# ---------------------------------------------------------------------------

@st.fragment(run_every=REFRESH_S)
def connection_pill():
    state = api_get("/state")
    if state is None:
        st.markdown('<span class="pill bad">● Dost program not running</span>',
                    unsafe_allow_html=True)
        st.caption("Start it with: python app/main.py")
    elif not state["connected"]:
        st.markdown('<span class="pill bad">● Dost unplugged, reconnecting…</span>',
                    unsafe_allow_html=True)
    elif state["asleep"]:
        st.markdown('<span class="pill wait">● Dost is asleep</span>', unsafe_allow_html=True)
    else:
        st.markdown('<span class="pill ok">● Dost connected</span>', unsafe_allow_html=True)


def music_button(col, label: str, action: str, help: str):
    if col.button(label, help=help, width="stretch", key=f"music_{action}"):
        reply, error = api_post("/spotify/play", {"action": action})
        if error:
            st.toast(error)
        elif reply and reply.get("error"):
            st.toast(reply["error"])


@st.fragment(run_every=MUSIC_REFRESH_S)
def spotify_widget():
    with st.container(border=True):
        st.markdown("**Spotify**")
        sp = api_get("/spotify/status")
        if sp is None:
            st.caption("Needs the Dost program running.")
            return
        if not sp["configured"]:
            st.markdown('<span class="pill wait">Not set up</span>', unsafe_allow_html=True)
            st.caption("Add your Client ID on the Settings tab.")
            return
        if not sp["connected"]:
            st.markdown('<span class="pill bad">Not connected</span>', unsafe_allow_html=True)
            st.link_button("Connect Spotify", f"{API}/spotify/login", width="stretch")
            return

        who = f" · {esc(sp['account'])}" if sp["account"] else ""
        st.markdown(f'<span class="pill ok">Connected{who}</span>', unsafe_allow_html=True)
        if sp["track"]:
            art, words = st.columns([1, 2], vertical_alignment="center")
            if sp["image"]:
                art.image(sp["image"], width="stretch")
            eq = '<span class="eq"><span></span><span></span><span></span></span>' \
                if sp["playing"] else ""
            words.markdown(
                f'<div class="song">{eq}{esc(sp["track"])}</div>'
                f'<div class="artist">{esc(sp["artist"] or "")}</div>', unsafe_allow_html=True)
            st.caption(("Playing" if sp["playing"] else "Paused") +
                       (f" on {sp['device']}" if sp["device"] else ""))
        else:
            st.caption("Nothing playing.")
        if sp["error"]:
            st.caption(sp["error"])
        play, nxt = st.columns(2)
        if sp["playing"]:
            music_button(play, "⏸ Pause", "pause", "Pause")
        else:
            music_button(play, "▶ Play", "play", "Play or resume")
        music_button(nxt, "⏭ Next", "next", "Next song")


def sidebar():
    with st.sidebar:
        st.markdown("### 🙂 Dost")
        connection_pill()
        st.write("")
        spotify_widget()
        st.caption("Say or type “play believer”, “pause”, or “next song”.")


# ---------------------------------------------------------------------------
# Live
# ---------------------------------------------------------------------------

@st.fragment(run_every=REFRESH_S)
def live_tab():
    state = api_get("/state")
    if state is None:
        st.info("No live data: the Dost program is not running.")
        return

    reading = state["reading"] or {}
    face_col, room_col = st.columns([1, 2], gap="medium")
    with face_col, st.container(border=True, height="stretch"):
        face = state["face"] or "neutral"
        screen = state["text"] or ""
        if state["joke_waiting"]:
            screen = "Waiting for “what?” or “why?”"
        st.markdown(
            f'<div class="face-card"><div class="emoji">{FACES.get(face, "🙂")}</div>'
            f'<div class="name">{esc(face.capitalize())}</div>'
            f'<div class="screen">{esc(screen)}</div></div>', unsafe_allow_html=True)

    with room_col:
        temp, hum, light = st.columns(3)
        temp.metric("Temperature", value(reading.get("temp"), " °C"))
        hum.metric("Humidity", value(reading.get("hum"), " %"))
        light.metric("Light (0–4095)", value(reading.get("light"), digits=0))
        if not state["connected"]:
            st.caption("Dost is disconnected: these are the last known values.")
        elif reading and not reading["ok"]:
            st.caption("A sensor gave a bad reading: the last good value is shown.")

        led, buzz, servo = st.columns(3)
        if state["led"] is None:
            led_text = "–"
        else:
            r, g, b = (int(v) for v in state["led"])
            led_text = (f'<span class="led" style="background:rgb({r},{g},{b})"></span>'
                        f'{"off" if r == g == b == 0 else f"{r}, {g}, {b}"}')
        for col, label, text in ((led, "LED", led_text),
                                 (buzz, "Buzzer", esc(value(state["buzz"]))),
                                 (servo, "Servo", esc(value(state["servo"])))):
            with col, st.container(border=True):
                st.markdown(f'<div class="label">{label}</div><div class="big">{text}</div>',
                             unsafe_allow_html=True)

    history = api_get("/history?limit=20") or []
    last = next((h for h in history if h["source"] != "idle"), None)
    with st.container(border=True):
        heard, command, rule = st.columns([2, 1, 1])
        heard.markdown('<div class="label">Last words heard</div>', unsafe_allow_html=True)
        heard.markdown(f'<div class="big">{esc((last["heard"] or "(nothing)") if last else "–")}</div>',
                       unsafe_allow_html=True)
        command.markdown('<div class="label">Command</div>', unsafe_allow_html=True)
        command.markdown(f'<div class="big">{esc(last["command"] if last else "–")}</div>',
                         unsafe_allow_html=True)
        rule.markdown('<div class="label">Rule used</div>', unsafe_allow_html=True)
        rule.markdown(f'<div class="big">{esc(value(state["rule"]))}</div>', unsafe_allow_html=True)
        st.caption(f"Why: {value(state['reason'])}")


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


def show_reply(reply: dict):
    st.success(f"{reply['say'] or reply['text']}  \n"
               f"{reply['command']} · confidence {reply['confidence']:.2f} · "
               f"face {reply['face']}")
    if reply["error"]:
        st.warning(reply["error"])


def controls_tab():
    left, right = st.columns(2, gap="medium")
    with left, st.container(border=True):
        st.markdown("#### Type a command")
        with st.form("command", clear_on_submit=True, border=False):
            text = st.text_input("Command", placeholder="Tell me a joke",
                                 max_chars=500, label_visibility="collapsed")
            sent = st.form_submit_button("Send", type="primary")
        if sent and text.strip():
            reply, error = api_post("/infer/text", {"text": text})
            if error:
                st.error(error)
            else:
                show_reply(reply)
        elif sent:
            st.warning("Type a command first.")
        st.caption("Try: what is 12 times 7 · be angry · tell me a joke · play believer")

    with right, st.container(border=True):
        st.markdown("#### Listen")
        dost, laptop = st.columns(2)
        if dost.button("🎙️ Dost mic", width="stretch"):
            listen("dost", "Dost's mic")
        if laptop.button("💻 Laptop mic", width="stretch"):
            listen("laptop", "the laptop mic")
        st.caption(f"Records for {CFG['voice']['listen_s']} seconds.")

    left, right = st.columns(2, gap="medium")
    with left, st.container(border=True):
        st.markdown("#### Play a song")
        with st.form("song", clear_on_submit=True, border=False):
            song = st.text_input("Song", placeholder="Blinding Lights by The Weeknd",
                                 label_visibility="collapsed")
            play = st.form_submit_button("▶ Play on Spotify")
        if play and song.strip():
            reply, error = api_post("/spotify/play", {"action": "play", "song": song})
            if error:
                st.error(error)
            else:
                show_reply(reply)
        elif play:
            st.warning("Type a song name first.")

    with right, st.container(border=True):
        st.markdown("#### Export CSV")
        if not db_path().is_file():
            st.info("No database yet. It is made when the Dost program first runs.")
        else:
            commands, readings = st.columns(2)
            commands.download_button("Commands", lambda: csv("interactions"),
                                     "interactions.csv", "text/csv", width="stretch")
            readings.download_button("Sensor readings", lambda: csv("sensor_readings"),
                                     "sensor_readings.csv", "text/csv", width="stretch")


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------

def soft(chart):
    """Quiet axes and grid, so the data stands out."""
    return chart.configure_axis(
        gridColor=GRID, domain=False, tickColor=GRID, labelColor=INK_SOFT, titleColor=INK_SOFT,
        labelFontSize=11, titleFontSize=11, titleFontWeight="normal",
    ).configure_view(stroke=None)


def line(df: pd.DataFrame, column: str, title: str, color: str) -> alt.Chart:
    # one unit of room above and below, so sensor noise doesn't look like a trend
    scale = alt.Scale(domain=[df[column].min() - 1, df[column].max() + 1])
    return alt.Chart(df, height=170, title=alt.Title(title, anchor="start", color=INK,
                                                       fontWeight="normal", fontSize=13)).mark_line(
        color=color, strokeWidth=2, interpolate="monotone").encode(
        x=alt.X("time:T", title=None, axis=alt.Axis(format="%H:%M", tickCount=8, grid=False)),
        y=alt.Y(f"{column}:Q", title=None, scale=scale, axis=alt.Axis(tickCount=4)),
        tooltip=[alt.Tooltip("time:T", title="Time", format="%d %b %H:%M"),
                 alt.Tooltip(f"{column}:Q", title=title, format=".1f")],
    )


def bars(df: pd.DataFrame, name: str, amount: str, title: str, fmt: str) -> alt.LayerChart:
    base = alt.Chart(df, height=alt.Step(30)).encode(
        x=alt.X(f"{amount}:Q", title=title, axis=alt.Axis(tickCount=5, format="~g")),
        y=alt.Y(f"{name}:N", title=None, sort="-x", axis=alt.Axis(grid=False)),
        tooltip=[alt.Tooltip(f"{name}:N", title="Name"),
                 alt.Tooltip(f"{amount}:Q", title=title, format=fmt)],
    )
    return (base.mark_bar(color=BLUE, size=18, cornerRadiusEnd=4)
            + base.mark_text(align="left", dx=5, color=INK_SOFT).encode(
                text=alt.Text(f"{amount}:Q", format=fmt)))


def draw(title: str, df: pd.DataFrame, make):
    with st.container(border=True):
        st.markdown(f"#### {title}")
        if df.empty:
            st.info("No data yet.")
        else:
            st.altair_chart(soft(make(df)), width="stretch")


@st.fragment(run_every=REFRESH_S)
def analytics_tab():
    # one point a minute, from the last day of readings (one row a second)
    room = query("""SELECT substr(ts, 1, 16) AS time, avg(temp) AS temp, avg(hum) AS hum
                    FROM sensor_readings
                    WHERE id > (SELECT max(id) FROM sensor_readings) - 86400
                    GROUP BY 1 ORDER BY 1""")
    if not room.empty:
        room["time"] = pd.to_datetime(room["time"])
    draw("Room over time", room, lambda df: alt.vconcat(
        line(df, "temp", "Temperature (°C)", BLUE), line(df, "hum", "Humidity (%)", PEACH)))

    left, right = st.columns(2, gap="medium")
    with left:
        draw("Commands by type",
             query("""SELECT command, count(*) AS n FROM interactions
                      WHERE command IS NOT NULL GROUP BY command"""),
             lambda df: bars(df, "command", "n", "Commands", "d"))
    with right:
        draw("Faces shown",
             query("""SELECT face, count(*) AS n FROM interactions
                      WHERE face IS NOT NULL GROUP BY face"""),
             lambda df: bars(df, "face", "n", "Times shown", "d"))
    draw("Average response time by type",
         query("""SELECT command, avg(response_ms) / 1000 AS seconds FROM interactions
                  WHERE response_ms IS NOT NULL AND command IS NOT NULL GROUP BY command"""),
         lambda df: bars(df, "command", "seconds", "Seconds", ".2f"))


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def settings_tab():
    cfg = api_get("/spotify/settings")
    if cfg is None:
        st.info("Start the Dost program (python app/main.py) to change settings.")
        return

    st.markdown("#### Spotify")
    status, steps = st.columns([1, 1.4], gap="medium")
    with status, st.container(border=True):
        if cfg["connected"]:
            st.markdown('<span class="pill ok">Connected</span>', unsafe_allow_html=True)
            st.write(f"Account: **{cfg['account'] or 'unknown'}**")
            if cfg["product"] and cfg["product"] != "premium":
                st.warning("This account isn't Premium. Spotify only lets Premium accounts "
                           "be controlled, so Dost can't play songs.")
        elif cfg["configured"]:
            st.markdown('<span class="pill bad">Not connected</span>', unsafe_allow_html=True)
        else:
            st.markdown('<span class="pill wait">Not set up</span>', unsafe_allow_html=True)

        with st.form("spotify_id", border=False):
            client_id = st.text_input("Client ID", value=cfg["client_id"] or "",
                                      placeholder="32 letters and numbers", max_chars=40)
            saved = st.form_submit_button("Save", type="primary")
        if saved:
            reply, error = api_post("/spotify/settings", {"client_id": client_id})
            if error:
                st.error(error)
            else:
                st.success("Saved. Now press Connect Spotify.")
                cfg = reply

        connect, disconnect = st.columns(2)
        if cfg["configured"]:
            connect.link_button("Reconnect" if cfg["connected"] else "Connect Spotify",
                                f"{API}/spotify/login", width="stretch",
                                type="secondary" if cfg["connected"] else "primary")
        if cfg["connected"] and disconnect.button("Disconnect", width="stretch"):
            _, error = api_post("/spotify/disconnect")
            if error:
                st.error(error)
            else:
                st.rerun()

    with steps, st.container(border=True):
        st.markdown("**How to connect your account** (once)")
        st.markdown(
            "1. Open **developer.spotify.com/dashboard** and log in with your Spotify account.\n"
            "2. Click **Create app**. Any name and description will do.\n"
            "3. Under **Redirect URIs**, add exactly this address:")
        st.code(cfg["redirect_uri"], language=None)
        st.markdown(
            "4. Under **Which API/SDKs are you planning to use?** tick **Web API**, "
            "agree and **Save**.\n"
            "5. Open the app's **Settings**, copy the **Client ID** into the box on the left "
            "and press **Save**. The Client secret is not needed.\n"
            "6. Press **Connect Spotify**, log in and press **Agree**.")
        st.caption("Playing songs needs Spotify Premium, and the Spotify app open on this "
                   "laptop or your phone. If Spotify says your account isn't allowed, add your "
                   "email under the app's User Management.")


# ---------------------------------------------------------------------------

st.set_page_config(page_title="Dost", page_icon="🙂", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)
sidebar()
st.title("Dost")
st.markdown('<div class="dost-sub">Your desk buddy</div>', unsafe_allow_html=True)
live, controls, analytics, settings = st.tabs(["Live", "Controls", "Analytics", "Settings"])
with live:
    live_tab()
with controls:
    controls_tab()
with analytics:
    analytics_tab()
with settings:
    settings_tab()
