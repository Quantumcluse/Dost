"""Look and building blocks of the dashboard: colours, styles, icons and Dost's faces.

Pages build their cards from these as plain HTML, so sizes and spacing stay the same
everywhere.
"""

from __future__ import annotations

import base64
import html as _html
import textwrap

import streamlit as st

# ---------------------------------------------------------------------------
# Colours
# ---------------------------------------------------------------------------

INK, MUTED, LINE = "#23263a", "#7a7e92", "#e9e6df"
INDIGO, PEACH = "#5b63c7", "#c8714a"          # chart lines (checked for contrast and colour blindness)

# soft background + matching text colour, one pair per kind of thing
TONES = {
    "indigo": ("#ecedfb", "#4a51a8"),
    "sage": ("#e4efe7", "#3f6b4e"),
    "peach": ("#fbeadf", "#a55a33"),
    "sky": ("#e2eef7", "#35648a"),
    "lavender": ("#efe9f9", "#6a4fa3"),
    "rose": ("#f9e6e9", "#9c4456"),
    "teal": ("#e0f1ee", "#2f6e66"),
    "sand": ("#f5eedd", "#846425"),
    "gray": ("#efeee9", "#5f6377"),
}

COMMAND_TONE = {
    "greeting": "indigo", "weather": "sky", "room_status": "sage", "math": "lavender",
    "emotion": "rose", "joke": "peach", "music": "teal", "unknown": "gray",
}
COMMAND_NAME = {
    "greeting": "Greeting", "weather": "Weather", "room_status": "Room", "math": "Maths",
    "emotion": "Face", "joke": "Joke", "music": "Music", "unknown": "Not understood",
}


def esc(v) -> str:
    return _html.escape("" if v is None else str(v))


# ---------------------------------------------------------------------------
# Page style
# ---------------------------------------------------------------------------

CSS = """
<style>
:root {
  --ink: #23263a; --ink-2: #474b62; --muted: #7a7e92; --line: #e9e6df;
  --surface: #ffffff; --bg: #f4f3ef; --indigo: #5b63c7;
  --shadow: 0 1px 2px rgba(35, 38, 58, .04), 0 8px 24px -12px rgba(35, 38, 58, .10);
}
.stApp {background: radial-gradient(1200px 500px at 85% -10%, #eceefb 0%, rgba(236,238,251,0) 60%), var(--bg);}
.block-container {padding-top: 4.2rem !important; padding-bottom: 3rem; max-width: 1240px;}
header[data-testid="stHeader"] {background: rgba(244, 243, 239, .82); backdrop-filter: blur(10px);
  border-bottom: 1px solid rgba(233, 230, 223, .8);}
[data-testid="stTopNav"] a, [data-testid="stTopNav"] button {font-weight: 600; letter-spacing: .01em;}
h1, h2, h3, h4 {color: var(--ink); letter-spacing: -0.02em;}
p, li {color: var(--ink-2);}

/* cards made from Streamlit containers: st.container(key="card_...") */
div[data-testid="stColumn"] > div > div[class*="st-key-card"] {height: 100%;}
div[class*="st-key-card"] {
  background: var(--surface); border: 1px solid var(--line); border-radius: 18px;
  padding: 22px 24px 20px 24px; box-shadow: var(--shadow); gap: 0.85rem;
}

/* sidebar */
section[data-testid="stSidebar"] {background: linear-gradient(180deg, #1f2235 0%, #23273d 100%);}
section[data-testid="stSidebar"] .block-container, section[data-testid="stSidebarUserContent"] {padding-top: 1.4rem;}
div[class*="st-key-spotify"] {
  background: rgba(255,255,255,.04); border: 1px solid #343952; border-radius: 16px;
  padding: 16px 16px 14px 16px; gap: .7rem;
}

/* buttons */
.stButton button, .stDownloadButton button, .stLinkButton a, .stFormSubmitButton button {
  font-weight: 600; min-height: 2.6rem; transition: transform .08s ease, box-shadow .15s ease;
}
.stButton button:hover, .stFormSubmitButton button:hover {box-shadow: 0 4px 14px -6px rgba(91,99,199,.45);}
button[kind="primary"], button[kind="primaryFormSubmit"], a[kind="primary"] {
  background: linear-gradient(180deg, #6870d4 0%, #5b63c7 100%) !important; border: none !important;}
button[kind="primary"] p, button[kind="primaryFormSubmit"] p, a[kind="primary"] p,
button[kind="primary"] span, button[kind="primaryFormSubmit"] span, a[kind="primary"] span {color: #ffffff !important;}
button[kind="secondary"] p, button[kind="secondaryFormSubmit"] p, a[kind="secondary"] p {color: var(--ink);}
.stTextInput input {font-size: .95rem; padding: .62rem .8rem;}

/* ---------- shared pieces ---------- */
.d-head {display: flex; align-items: flex-end; justify-content: space-between; gap: 16px;
  margin: 0 0 22px 0;}
.d-head h1 {font-size: 1.95rem; font-weight: 800; margin: 0; padding: 0; line-height: 1.15;}
.d-head p {margin: 6px 0 0 0; color: var(--muted); font-size: .98rem;}
.d-eyebrow {font-size: .72rem; font-weight: 700; letter-spacing: .12em; text-transform: uppercase;
  color: var(--indigo); margin-bottom: 6px;}

.d-card {background: var(--surface); border: 1px solid var(--line); border-radius: 18px;
  padding: 22px 24px; box-shadow: var(--shadow);}
.d-card-title {display: flex; align-items: center; gap: 10px; font-weight: 700; color: var(--ink);
  font-size: 1rem; margin: 0 0 4px 0;}
.d-card-sub {color: var(--muted); font-size: .86rem; margin: 0;}
.d-label {font-size: .74rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase;
  color: var(--muted);}

.d-chip {display: inline-flex; align-items: center; gap: 6px; padding: 4px 11px; border-radius: 999px;
  font-size: .8rem; font-weight: 600; white-space: nowrap; line-height: 1.4;}
.d-dot {width: 7px; height: 7px; border-radius: 50%; display: inline-block; background: currentColor;}
.d-dot.live {box-shadow: 0 0 0 0 currentColor; animation: d-pulse 2s infinite;}
@keyframes d-pulse {0% {box-shadow: 0 0 0 0 rgba(63,107,78,.45);} 70% {box-shadow: 0 0 0 7px rgba(63,107,78,0);}
  100% {box-shadow: 0 0 0 0 rgba(63,107,78,0);}}
.d-badge {width: 36px; height: 36px; border-radius: 11px; display: inline-flex; align-items: center;
  justify-content: center; flex: none;}
.d-badge img {width: 19px; height: 19px; display: block;}

/* ---------- overview ---------- */
.ov-grid {display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 7fr); gap: 20px;}
.ov-right {display: grid; grid-template-rows: auto 1fr; gap: 20px;}
.tiles {display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px;}
.tile {background: var(--surface); border: 1px solid var(--line); border-radius: 18px; padding: 18px 18px 16px;
  box-shadow: var(--shadow); display: flex; flex-direction: column; justify-content: space-between; gap: 10px;
  height: 152px; box-sizing: border-box; min-width: 0; overflow: hidden;}
.tile .d-chip {min-width: 64px; justify-content: center;}
.tile-top {display: flex; align-items: center; justify-content: space-between;}
.tile-value {font-size: 2rem; font-weight: 800; color: var(--ink); letter-spacing: -0.03em; line-height: 1;
  white-space: nowrap; font-variant-numeric: tabular-nums;}
.tile-value small {font-size: .95rem; font-weight: 600; color: var(--muted); margin-left: 3px; letter-spacing: 0;}
.meter {position: relative; height: 6px; border-radius: 999px; background: #f0eee8; overflow: visible;}
.meter span {position: absolute; left: 0; top: 0; bottom: 0; border-radius: 999px;}
.meter i {position: absolute; top: -4px; width: 2px; height: 14px; background: var(--ink-2); border-radius: 2px; opacity: .55;}

.screen-card {display: flex; flex-direction: column; gap: 16px;}
.screen-card .screen {flex: 1;}
.screen {background: radial-gradient(120% 140% at 50% 0%, #20243a 0%, #12141f 70%); border-radius: 16px;
  padding: 22px 18px 18px; box-shadow: inset 0 0 0 1px rgba(255,255,255,.05), inset 0 -20px 40px rgba(0,0,0,.25);
  display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 236px;}
.screen img.face {width: 100%; max-width: 300px; height: auto; display: block; filter: drop-shadow(0 0 10px rgba(170,190,255,.35));}
.screen .line {font-family: "JetBrains Mono", Consolas, monospace; color: #dfe6ff; font-size: .92rem;
  margin-top: 10px; min-height: 1.3em; text-align: center; letter-spacing: .02em;}
.screen .joke {font-family: "JetBrains Mono", Consolas, monospace; color: #e8edff; font-size: 1.05rem;
  line-height: 1.55; text-align: center; max-width: 92%;}
.outputs {display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px;}
.out {background: #faf9f6; border: 1px solid var(--line); border-radius: 12px; padding: 10px 12px;}
.out b {display: block; color: var(--ink); font-size: .95rem; margin-top: 3px; font-weight: 700;}
.led {display: inline-block; width: 11px; height: 11px; border-radius: 50%; margin-right: 6px; vertical-align: -1px;
  box-shadow: 0 0 0 3px rgba(35,38,58,.06);}

.heard {font-size: 1.32rem; font-weight: 700; color: var(--ink); line-height: 1.35; margin: 10px 0 14px;
  letter-spacing: -0.01em;}
.heard.none {color: var(--muted); font-weight: 600;}
.facts {display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin-top: 4px;}
.fact b {display: block; margin-top: 5px; color: var(--ink); font-size: .98rem;}
.conf {height: 6px; border-radius: 999px; background: #f0eee8; margin-top: 9px;}
.conf span {display: block; height: 100%; border-radius: 999px; background: var(--indigo);}
.why {margin-top: 16px; padding-top: 14px; border-top: 1px dashed var(--line); color: var(--muted); font-size: .86rem;}

.feed {display: flex; flex-direction: column; margin-top: 8px;}
.feed-row {display: grid; grid-template-columns: 64px minmax(0, 1fr) auto; gap: 14px; align-items: center;
  padding: 11px 0; border-bottom: 1px solid #f1efe9;}
.feed-row:last-child {border-bottom: none;}
.feed-time {font-size: .8rem; color: var(--muted); font-variant-numeric: tabular-nums;}
.feed-text {color: var(--ink); font-size: .92rem; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;}
.feed-text span {display: block; color: var(--muted); font-weight: 500; font-size: .8rem; margin-top: 2px;
  overflow: hidden; text-overflow: ellipsis;}
.empty {color: var(--muted); font-size: .9rem; padding: 18px 0;}

/* ---------- KPI strip ---------- */
.kpis {display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; margin-bottom: 20px;}
.kpi {background: var(--surface); border: 1px solid var(--line); border-radius: 18px; padding: 18px 20px; box-shadow: var(--shadow);}
.kpi-value {font-size: 1.75rem; font-weight: 800; color: var(--ink); letter-spacing: -0.03em; margin-top: 8px; line-height: 1.1;}
.kpi-sub {color: var(--muted); font-size: .82rem; margin-top: 4px;}

/* ---------- guide ---------- */
.ways {display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; margin-bottom: 28px;}
.way {background: var(--surface); border: 1px solid var(--line); border-radius: 18px; padding: 18px 20px;
  box-shadow: var(--shadow); display: flex; gap: 14px; align-items: flex-start;}
.way b {color: var(--ink); display: block; font-size: .98rem;}
.way span {color: var(--muted); font-size: .86rem; line-height: 1.5;}
.section-title {font-size: 1.15rem; font-weight: 800; color: var(--ink); margin: 6px 0 14px; letter-spacing: -0.01em;}
.guide {display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px;}
.g-card {background: var(--surface); border: 1px solid var(--line); border-radius: 20px; padding: 22px 24px;
  box-shadow: var(--shadow); display: grid; grid-template-columns: minmax(0, 1fr) 132px; gap: 18px;}
.g-card h3 {font-size: 1.08rem; font-weight: 800; margin: 12px 0 4px; padding: 0;}
.g-card p.desc {color: var(--muted); font-size: .88rem; line-height: 1.55; margin: 0 0 14px;}
.g-ex {display: flex; flex-wrap: wrap; gap: 8px;}
.g-ex div {background: #faf9f6; border: 1px solid #efece5; border-radius: 999px; padding: 6px 13px;
  font-size: .86rem; color: var(--ink); font-weight: 600; line-height: 1.35;}
.guide .g-card:last-child:nth-child(odd) {grid-column: 1 / -1; grid-template-columns: minmax(0, 1fr) 200px;}
.g-side {display: flex; flex-direction: column; gap: 10px; align-items: stretch;}
.g-thumb {background: radial-gradient(120% 140% at 50% 0%, #20243a 0%, #12141f 75%); border-radius: 14px;
  padding: 12px 8px; display: flex; align-items: center; justify-content: center; min-height: 82px;}
.g-thumb img {width: 100%; height: auto; display: block; filter: drop-shadow(0 0 6px rgba(170,190,255,.3));}
.g-does {font-size: .8rem; color: var(--muted); line-height: 1.5;}
.g-does b {color: var(--ink-2); display: block; font-size: .72rem; letter-spacing: .08em; text-transform: uppercase; margin-bottom: 2px;}
.auto {display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; margin-top: 6px;}
.auto-item {background: var(--surface); border: 1px solid var(--line); border-radius: 16px; padding: 16px 18px; box-shadow: var(--shadow);}
.auto-item b {color: var(--ink); font-size: .93rem; display: block; margin: 10px 0 4px;}
.auto-item span {color: var(--muted); font-size: .84rem; line-height: 1.5;}

/* ---------- settings ---------- */
.steps {counter-reset: step; display: flex; flex-direction: column; gap: 12px; margin: 14px 0 0; padding: 0; list-style: none;}
.steps li {counter-increment: step; display: grid; grid-template-columns: 28px minmax(0, 1fr); gap: 12px;
  color: var(--ink-2); font-size: .9rem; line-height: 1.55;}
.steps li::before {content: counter(step); width: 26px; height: 26px; border-radius: 50%; background: #ecedfb;
  color: #4a51a8; font-weight: 800; font-size: .8rem; display: flex; align-items: center; justify-content: center;}
.steps code, .code {background: #f4f3ef; border: 1px solid var(--line); border-radius: 8px; padding: 2px 7px;
  font-size: .82rem; color: var(--ink);}
.params {display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-top: 12px;}
.param {background: #faf9f6; border: 1px solid var(--line); border-radius: 12px; padding: 12px 14px;}
.param b {display: block; color: var(--ink); margin-top: 4px; font-size: .95rem; overflow-wrap: anywhere;}

/* ---------- sidebar pieces ---------- */
.brand {display: flex; align-items: center; gap: 12px; margin: 0 0 18px 0;}
.brand-mark {width: 42px; height: 42px; border-radius: 13px; background: linear-gradient(145deg, #6f78dd, #4a51a8);
  display: flex; align-items: center; justify-content: center; box-shadow: 0 8px 18px -8px rgba(111,120,221,.8);}
.brand b {color: #f4f5fb; font-size: 1.15rem; font-weight: 800; letter-spacing: -0.01em; display: block;}
.brand span {color: #9ea2b8; font-size: .8rem;}
.side-status {display: flex; align-items: center; gap: 8px; color: #c9ccdb; font-size: .84rem; font-weight: 600;
  background: rgba(255,255,255,.04); border: 1px solid #343952; border-radius: 12px; padding: 10px 12px;}
.sp-head {display: flex; align-items: center; justify-content: space-between;}
.sp-head b {color: #f4f5fb; font-size: .92rem; display: flex; align-items: center; gap: 8px;}
.sp-state {font-size: .74rem; font-weight: 700; padding: 3px 9px; border-radius: 999px;}
.sp-now {display: grid; grid-template-columns: 58px minmax(0, 1fr); gap: 12px; align-items: center;}
.sp-art {width: 58px; height: 58px; border-radius: 10px; object-fit: cover; background: #2a2e45; display: block;}
.sp-art.blank {display: flex; align-items: center; justify-content: center; color: #6f748e;}
.sp-song {color: #f4f5fb; font-weight: 700; font-size: .9rem; line-height: 1.3; overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap;}
.sp-artist {color: #9ea2b8; font-size: .8rem; margin-top: 2px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;}
.sp-note {color: #9ea2b8; font-size: .82rem; line-height: 1.5;}
.eq {display: inline-flex; gap: 2px; align-items: flex-end; height: 11px; margin-top: 6px;}
.eq i {width: 3px; background: #8f96ec; border-radius: 2px; animation: d-eq .9s infinite ease-in-out;}
.eq i:nth-child(2) {animation-delay: .2s;} .eq i:nth-child(3) {animation-delay: .4s;} .eq i:nth-child(4) {animation-delay: .1s;}
@keyframes d-eq {0%, 100% {height: 3px;} 50% {height: 11px;}}
.side-foot {color: #6f748e; font-size: .76rem; line-height: 1.55; margin-top: 10px;}
section[data-testid="stSidebar"] .stButton button, section[data-testid="stSidebar"] .stLinkButton a {
  background: #2a2e45; border-color: #3a3f59; color: #e8e9f1; min-height: 2.3rem;}
section[data-testid="stSidebar"] .stButton button p, section[data-testid="stSidebar"] .stButton button span,
section[data-testid="stSidebar"] .stLinkButton a p {color: #e8e9f1 !important;}
section[data-testid="stSidebar"] .stButton button:hover {border-color: #8f96ec; color: #ffffff;}


@media (max-width: 1100px) {
  .ov-grid, .guide {grid-template-columns: minmax(0, 1fr);}
  .kpis, .auto {grid-template-columns: repeat(2, minmax(0, 1fr));}
}
</style>
"""


def html(markup: str):
    """Shows a block of HTML (the styles above apply to it)."""
    st.html(textwrap.dedent(markup).strip())


def page_head(title: str, sub: str, eyebrow: str = "", right: str = ""):
    eb = f'<div class="d-eyebrow">{esc(eyebrow)}</div>' if eyebrow else ""
    html(f'<div class="d-head"><div>{eb}<h1>{esc(title)}</h1><p>{esc(sub)}</p></div>'
         f'<div>{right}</div></div>')


def chip(text: str, tone: str = "gray", dot: bool = False, live: bool = False) -> str:
    bg, fg = TONES[tone]
    d = f'<span class="d-dot{" live" if live else ""}"></span>' if dot else ""
    return f'<span class="d-chip" style="background:{bg};color:{fg}">{d}{esc(text)}</span>'


def badge(icon_name: str, tone: str) -> str:
    bg, fg = TONES[tone]
    return f'<span class="d-badge" style="background:{bg}">{icon(icon_name, 19, fg)}</span>'


def card_title(icon_name: str, tone: str, title: str, sub: str = "") -> str:
    s = f'<p class="d-card-sub">{esc(sub)}</p>' if sub else ""
    return (f'<div style="display:flex;gap:12px;align-items:center">{badge(icon_name, tone)}'
            f'<div><div class="d-card-title">{esc(title)}</div>{s}</div></div>')


def connection_chip(state: dict | None) -> str:
    if state is None:
        return chip("Program not running", "rose", dot=True)
    if not state["connected"]:
        return chip("Dost unplugged", "rose", dot=True)
    if state["asleep"]:
        return chip("Asleep", "lavender", dot=True)
    return chip("Connected", "sage", dot=True, live=True)


# ---------------------------------------------------------------------------
# Line icons (24 x 24, drawn with the current text colour)
# ---------------------------------------------------------------------------

_ICONS = {
    "chat": '<path d="M5 5.5h14a1.5 1.5 0 0 1 1.5 1.5v8a1.5 1.5 0 0 1-1.5 1.5H10l-4.5 3.5V16.5H5A1.5 1.5 0 0 1 3.5 15V7A1.5 1.5 0 0 1 5 5.5z"/>',
    "cloud": '<path d="M7.5 18.5h9.5a4 4 0 0 0 .4-7.98A5.5 5.5 0 0 0 6.9 11.2 3.65 3.65 0 0 0 7.5 18.5z"/>',
    "home": '<path d="M4 10.5 12 4l8 6.5V19a1 1 0 0 1-1 1h-4.5v-5.5h-5V20H5a1 1 0 0 1-1-1z"/>',
    "math": '<path d="M6 8h5M8.5 5.5v5M13.5 8h5M6.2 14.2l4.6 4.6M10.8 14.2l-4.6 4.6M13.5 15h5M13.5 18h5"/>',
    "face": '<circle cx="12" cy="12" r="8.5"/><path d="M8.5 14.5c1.9 2 5.1 2 7 0M9.2 9.5v.6M14.8 9.5v.6"/>',
    "laugh": '<circle cx="12" cy="12" r="8.5"/><path d="M8 13h8a4 4 0 0 1-8 0zM8.5 9.8l1.6-1 1.1 1M12.8 9.8l1.1-1 1.6 1"/>',
    "music": '<path d="M9 17.5V6.5l10-2v11"/><circle cx="7" cy="17.5" r="2.2"/><circle cx="17" cy="15.5" r="2.2"/>',
    "mic": '<rect x="9" y="3.5" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v2.5M9 20.5h6"/>',
    "laptop": '<rect x="5" y="5" width="14" height="10" rx="1.5"/><path d="M3 18.5h18"/>',
    "touch": '<path d="M9.5 11V6.2a1.7 1.7 0 0 1 3.4 0V11m0-1.2a1.7 1.7 0 0 1 3.4 0V12m0-.8a1.6 1.6 0 0 1 3.2 0V15a6 6 0 0 1-6 6h-1.3a5 5 0 0 1-4-2l-3-4a1.6 1.6 0 0 1 2.5-2l1.8 2V11"/>',
    "keyboard": '<rect x="3" y="6.5" width="18" height="11" rx="2"/><path d="M7 10.5h.01M10.3 10.5h.01M13.7 10.5h.01M17 10.5h.01M8 14h8"/>',
    "thermo": '<path d="M10 14.8V5.5a2 2 0 0 1 4 0v9.3a3.8 3.8 0 1 1-4 0z"/><path d="M12 9v7"/>',
    "drop": '<path d="M12 3.8c3 3.6 5.6 6.8 5.6 10a5.6 5.6 0 0 1-11.2 0c0-3.2 2.6-6.4 5.6-10z"/>',
    "sun": '<circle cx="12" cy="12" r="3.8"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M5.6 18.4 7 17M17 7l1.4-1.4"/>',
    "moon": '<path d="M19 14.5A7.5 7.5 0 0 1 9.5 5a7.5 7.5 0 1 0 9.5 9.5z"/>',
    "bolt": '<path d="M13 3 5 13.5h6L10.5 21 19 10.5h-6z"/>',
    "plug": '<path d="M9 3.5v4M15 3.5v4M6.5 7.5h11v3a5.5 5.5 0 0 1-11 0zM12 16v4.5"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "chart": '<path d="M4 19.5h16M7 16V11M11.5 16V6.5M16 16v-7"/>',
    "list": '<path d="M8.5 7h11M8.5 12h11M8.5 17h11M4.5 7h.01M4.5 12h.01M4.5 17h.01"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "gear": '<circle cx="12" cy="12" r="3"/><path d="M12 3.5v2.2M12 18.3v2.2M20.5 12h-2.2M5.7 12H3.5M18 6l-1.6 1.6M7.6 16.4 6 18M18 18l-1.6-1.6M7.6 7.6 6 6"/>',
    "download": '<path d="M12 4v11M7.5 10.5 12 15l4.5-4.5M5 19.5h14"/>',
    "spark": '<path d="M12 4.5 13.6 10.4 19.5 12l-5.9 1.6L12 19.5l-1.6-5.9L4.5 12l5.9-1.6z"/>',
}


def _img(svg: str, cls: str = "", size: int | None = None) -> str:
    """Streamlit removes inline SVG from HTML, so drawings go in as images."""
    data = base64.b64encode(svg.encode()).decode()
    wh = f' width="{size}" height="{size}"' if size else ""
    return f'<img class="{cls}" alt=""{wh} src="data:image/svg+xml;base64,{data}">'


def icon(name: str, size: int = 20, color: str = "#5f6377", stroke: float = 1.8) -> str:
    return _img(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
                f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">{_ICONS[name]}</svg>',
                size=size)


# ---------------------------------------------------------------------------
# Dost's faces, drawn like its little screen (128 x 64)
# ---------------------------------------------------------------------------

_C = "#e6ecff"


def _eyes_box(h: int = 22, y: int = 15) -> str:
    return (f'<rect x="34" y="{y}" width="18" height="{h}" rx="7" fill="{_C}"/>'
            f'<rect x="76" y="{y}" width="18" height="{h}" rx="7" fill="{_C}"/>')


def _stroke(d: str, w: float = 4) -> str:
    return (f'<path d="{d}" fill="none" stroke="{_C}" stroke-width="{w}" '
            f'stroke-linecap="round" stroke-linejoin="round"/>')


_FACES = {
    "neutral": _eyes_box() + _stroke("M56 49 H72"),
    "happy": _stroke("M34 31 Q43 17 52 31") + _stroke("M76 31 Q85 17 94 31") + _stroke("M50 44 Q64 56 78 44"),
    "laugh": _stroke("M35 29 L43 22 L51 29") + _stroke("M77 29 L85 22 L93 29")
             + f'<path d="M48 39 H80 A16 15 0 0 1 48 39 Z" fill="{_C}"/>',
    "sad": _eyes_box(16, 21) + _stroke("M34 17 L52 12") + _stroke("M76 12 L94 17") + _stroke("M52 53 Q64 43 76 53"),
    "angry": f'<path d="M34 21 L52 27 V36 Q52 39 49 39 H37 Q34 39 34 36 Z" fill="{_C}"/>'
             f'<path d="M94 21 L76 27 V36 Q76 39 79 39 H91 Q94 39 94 36 Z" fill="{_C}"/>'
             + _stroke("M33 12 L53 19", 4.5) + _stroke("M95 12 L75 19", 4.5) + _stroke("M52 53 Q64 45 76 53"),
    "sleepy": _stroke("M34 28 Q43 34 52 28") + _stroke("M76 28 Q85 34 94 28") + _stroke("M59 48 H69")
              + f'<text x="101" y="21" fill="{_C}" font-size="11" font-family="Manrope, sans-serif" font-weight="700">z</text>'
              + f'<text x="109" y="12" fill="{_C}" font-size="8" font-family="Manrope, sans-serif" font-weight="700">z</text>',
    "confused": f'<rect x="34" y="15" width="18" height="22" rx="7" fill="{_C}"/>'
                f'<rect x="77" y="20" width="15" height="14" rx="6" fill="{_C}"/>'
                + _stroke("M50 49 Q57 44 64 49 T78 49")
                + f'<text x="103" y="24" fill="{_C}" font-size="17" font-family="Manrope, sans-serif" font-weight="800">?</text>',
    "hot": _eyes_box(13, 24) + f'<ellipse cx="64" cy="49" rx="6" ry="5" fill="none" stroke="{_C}" stroke-width="3.5"/>'
           + f'<path d="M104 9 Q98 18 104 22 Q110 18 104 9 Z" fill="{_C}"/>',
    "listening": _eyes_box() + f'<circle cx="64" cy="49" r="4" fill="none" stroke="{_C}" stroke-width="3.5"/>'
                 + _stroke("M103 20 Q108 26 103 32", 3) + _stroke("M109 15 Q117 26 109 37", 3),
    "offline": _stroke("M36 18 L50 32 M50 18 L36 32") + _stroke("M78 18 L92 32 M92 18 L78 32") + _stroke("M56 49 H72"),
    "music": f'<rect x="33" y="13" width="20" height="24" rx="8" fill="none" stroke="{_C}" stroke-width="3.5"/>'
             f'<rect x="75" y="13" width="20" height="24" rx="8" fill="none" stroke="{_C}" stroke-width="3.5"/>'
             f'<g class="roll"><circle cx="43" cy="25" r="4.5" fill="{_C}"/><circle cx="85" cy="25" r="4.5" fill="{_C}"/></g>'
             + _stroke("M54 42 Q64 49 74 42", 3.5)
             + "".join(f'<rect class="eqbar" x="{20 + i * 10}" y="{63 - h}" width="6" height="{h}" rx="2" '
                       f'fill="{_C}" style="animation-delay:{(i * 0.13) % 0.9:.2f}s"/>'
                       for i, h in enumerate([7, 11, 8, 12, 9, 12, 8, 11, 7])),
}


_FACE_STYLE = (
    "<style>.eqbar{transform-box:fill-box;transform-origin:bottom;animation:b .9s infinite ease-in-out}"
    "@keyframes b{0%,100%{transform:scaleY(.35)}50%{transform:scaleY(1)}}"
    ".roll{animation:r 2.4s infinite linear}"
    "@keyframes r{0%{transform:translate(3px,0)}25%{transform:translate(0,3px)}"
    "50%{transform:translate(-3px,0)}75%{transform:translate(0,-3px)}100%{transform:translate(3px,0)}}</style>")


def face_svg(face: str | None) -> str:
    body = _FACES.get(face or "neutral", _FACES["neutral"])
    return _img(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 64">{_FACE_STYLE}{body}</svg>',
                cls="face")


def screen(face: str | None, text: str = "") -> str:
    """Dost's screen: the face with its text line, or a joke filling the screen."""
    if face == "joke":
        return f'<div class="screen"><div class="joke">{esc(text)}</div></div>'
    line = "" if face == "music" else esc(text)
    return f'<div class="screen">{face_svg(face)}<div class="line">{line}</div></div>'


def thumb(face: str) -> str:
    return f'<div class="g-thumb">{face_svg(face)}</div>'


BRAND_MARK = _img('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect x="6" y="8" width="4" '
                  'height="6" rx="1.6" fill="#fff"/><rect x="14" y="8" width="4" height="6" rx="1.6" fill="#fff"/>'
                  '<path d="M9 17 Q12 19 15 17" stroke="#fff" stroke-width="1.8" fill="none" '
                  'stroke-linecap="round"/></svg>', size=24)


def inject():
    st.html(CSS)
