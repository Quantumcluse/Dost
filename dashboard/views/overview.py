"""Overview: Dost's screen, the room, the last thing it heard and recent activity."""

from __future__ import annotations

import streamlit as st

import ui
from source import CFG, api_get
from ui import chip, esc

REFRESH_S = 1
RULE_NAMES = {
    "light_asleep": "Fell asleep: the room went dark",
    "light_awake": "Woke up: the light came back",
    "idle_asleep": "Fell asleep: quiet in a dark room",
    "awake": "Awake",
    "music_playing": "Showing the music face",
    "music_stopped": "Music stopped",
}


def _num(v, digits: int = 1) -> str:
    return "–" if v is None else f"{v:.{digits}f}"


def _meter(value, lo, hi, color: str, mark=None) -> str:
    if value is None:
        pct = 0
    else:
        pct = max(0, min(100, (value - lo) / (hi - lo) * 100))
    m = "" if mark is None else f'<i style="left:{(mark - lo) / (hi - lo) * 100:.1f}%"></i>'
    return f'<div class="meter"><span style="width:{pct:.1f}%;background:{color}"></span>{m}</div>'


def _tiles(reading: dict) -> str:
    room = CFG["room"]
    temp, hum, light = reading.get("temp"), reading.get("hum"), reading.get("light")
    t_word = "–" if temp is None else "Hot" if temp > room["hot_c"] else "Cool" if temp < 18 else "Comfortable"
    h_word = "–" if hum is None else "Humid" if hum > room["humid_pct"] else "Dry" if hum < 30 else "Normal"
    l_word = "–" if light is None else "Dark" if light < room["dark_light"] else "Bright"
    if temp == 0 and hum == 0:      # what the temperature sensor sends when it isn't working
        t_word = h_word = "Check sensor"
    tiles = [
        ("thermo", "peach", "Temperature", _num(temp), "°C",
         chip(t_word, "rose" if t_word == "Check sensor" else "peach"),
         _meter(temp, 0, 40, "#e3a487", room["hot_c"])),
        ("drop", "sky", "Humidity", _num(hum, 0), "%", chip(h_word, "rose" if h_word == "Check sensor" else "sky"),
         _meter(hum, 0, 100, "#8db7d8", room["humid_pct"])),
        ("sun", "sand", "Light", _num(light, 0), "/ 4095",
         chip(l_word, "sand" if l_word != "Dark" else "lavender"),
         _meter(light, 0, 4095, "#d9bf7c", room["dark_light"])),
    ]
    out = []
    for ic, tone, label, value, unit, word, meter in tiles:
        out.append(f'''
          <div class="tile">
            <div class="tile-top">{ui.badge(ic, tone)}{word}</div>
            <div><div class="d-label">{label}</div>
              <div class="tile-value" style="margin-top:6px">{value}<small>{unit}</small></div></div>
            {meter}
          </div>''')
    return f'<div class="tiles">{"".join(out)}</div>'


def _led(led) -> str:
    if led is None:
        return "–"
    r, g, b = (int(v) for v in led)
    if r == g == b == 0:
        return '<span class="led" style="background:#d9d7d0"></span>Off'
    return f'<span class="led" style="background:rgb({r},{g},{b})"></span>On'


def _screen_card(state: dict) -> str:
    face = state["face"] or "neutral"
    text = state["text"] or ""
    note = "Waiting for “what?” or “why?”" if state["joke_waiting"] else ""
    buzz = {"none": "Quiet", None: "–"}.get(state["buzz"], str(state["buzz"]).capitalize())
    return f'''
      <div class="d-card screen-card">
        <div style="display:flex;justify-content:space-between;align-items:center">
          {ui.card_title("face", "indigo", "Dost's screen", "Live, as shown on the device")}
          {chip(face.capitalize(), "indigo")}
        </div>
        {ui.screen(face, text)}
        <div class="outputs">
          <div class="out"><span class="d-label">Light</span><b>{_led(state["led"])}</b></div>
          <div class="out"><span class="d-label">Buzzer</span><b>{esc(buzz)}</b></div>
          <div class="out"><span class="d-label">Status</span><b>{"Asleep" if state["asleep"] else "Awake"}</b></div>
        </div>
        {f'<div class="d-card-sub" style="text-align:center">{esc(note)}</div>' if note else ""}
      </div>'''


def _last_card(state: dict, last: dict | None) -> str:
    if last is None:
        body = '<div class="heard none">Nothing yet. Say hello to Dost.</div>'
        facts = ""
    else:
        heard = last["heard"] or "(nothing heard)"
        command = last["command"] or "unknown"
        conf = last["confidence"] or 0
        ms = last["response_ms"]
        body = f'<div class="heard">“{esc(heard)}”</div>'
        facts = f'''
          <div class="facts">
            <div class="fact"><span class="d-label">Understood as</span>
              <b>{chip(ui.COMMAND_NAME.get(command, command), ui.COMMAND_TONE.get(command, "gray"))}</b></div>
            <div class="fact"><span class="d-label">Confidence</span><b>{conf * 100:.0f}%</b>
              <div class="conf"><span style="width:{conf * 100:.0f}%"></span></div></div>
            <div class="fact"><span class="d-label">Response</span>
              <b>{"–" if ms is None else f"{ms:.0f} ms"}</b></div>
          </div>'''
        if last["answer"]:
            facts += (f'<div style="margin-top:16px"><span class="d-label">Dost said</span>'
                      f'<div style="color:var(--ink);font-weight:600;margin-top:5px">{esc(last["answer"])}</div></div>')
    why = state["reason"]
    why_html = f'<div class="why">Latest reaction: {esc(why)}</div>' if why else ""
    return f'''
      <div class="d-card">
        {ui.card_title("chat", "lavender", "Last thing Dost heard")}
        {body}{facts}{why_html}
      </div>'''


def _feed(history: list[dict]) -> str:
    rows = []
    for h in history[:7]:
        time = (h["ts"] or "")[11:19]
        if h["source"] == "idle":
            title = RULE_NAMES.get(h["rule"], "Dost on its own")
            sub = f'face: {h["face"]}'
            tag = chip("Automatic", "gray")
        else:
            title = f'“{h["heard"]}”' if h["heard"] else "(nothing heard)"
            sub = h["answer"] or h["error"] or ""
            c = h["command"] or "unknown"
            tag = chip(ui.COMMAND_NAME.get(c, c), ui.COMMAND_TONE.get(c, "gray"))
        rows.append(f'<div class="feed-row"><div class="feed-time">{esc(time)}</div>'
                    f'<div class="feed-text">{esc(title)}<span>{esc(sub)}</span></div>{tag}</div>')
    inner = "".join(rows) or '<div class="empty">No activity yet.</div>'
    return f'''
      <div class="d-card">
        {ui.card_title("list", "sage", "Recent activity")}
        <div class="feed">{inner}</div>
      </div>'''


@st.fragment(run_every=REFRESH_S)
def _live():
    state = api_get("/state")
    ui.page_head("Overview", "What Dost sees, hears and shows, live.", "Dost",
                 right=ui.connection_chip(state))
    if state is None:
        ui.html('''<div class="d-card"><div class="d-card-title">The Dost program isn't running</div>
                   <p class="d-card-sub" style="margin-top:6px">Start it with
                   <span class="code">python app/main.py</span>, then this page fills in by itself.</p></div>''')
        return
    reading = state["reading"] or {}
    history = api_get("/history?limit=30") or []
    last = next((h for h in history if h["source"] != "idle"), None)
    note = ""
    if not state["connected"]:
        note = '<p class="d-card-sub" style="margin:-8px 0 14px">Dost is unplugged: the last known values are shown.</p>'
    ui.html(f'''
      {note}
      <div class="ov-grid">
        {_screen_card(state)}
        <div class="ov-right">{_tiles(reading)}{_last_card(state, last)}</div>
      </div>
      <div style="height:20px"></div>
      {_feed(history)}
    ''')


def page():
    _live()
