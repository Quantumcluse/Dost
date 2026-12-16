"""The sidebar, on every page: Dost's status and the Spotify player."""

from __future__ import annotations

import streamlit as st

import ui
from source import API, api_get, api_post
from ui import esc

MUSIC_REFRESH_S = 3


@st.fragment(run_every=1)
def _status():
    state = api_get("/state")
    if state is None:
        color, text = "#e48a9a", "Program not running"
    elif not state["connected"]:
        color, text = "#e48a9a", "Dost unplugged"
    elif state["asleep"]:
        color, text = "#b6a6e6", "Dost is asleep"
    else:
        color, text = "#7fc79a", "Dost is connected"
    ui.html(f'<div class="side-status"><span class="d-dot" style="color:{color}"></span>{text}</div>')


def _music_button(col, label: str, icon: str, action: str):
    if col.button(label, icon=icon, width="stretch", key=f"music_{action}"):
        reply, error = api_post("/spotify/play", {"action": action})
        message = error or (reply or {}).get("error")
        if reply and reply.get("rule", "").startswith("music_") and reply.get("face") == "confused":
            message = reply.get("say") or reply.get("text")
        if message:
            st.toast(message)


def _state_tag(text: str, bg: str, fg: str) -> str:
    return f'<span class="sp-state" style="background:{bg};color:{fg}">{esc(text)}</span>'


@st.fragment(run_every=MUSIC_REFRESH_S)
def _spotify():
    with st.container(key="spotify"):
        sp = api_get("/spotify/status")
        head = '<div class="sp-head"><b>{icon} Spotify</b>{tag}</div>'
        note_icon = ui.icon("music", 16, "#8f96ec")
        if sp is None:
            ui.html(head.format(icon=note_icon, tag=_state_tag("Offline", "#343952", "#9ea2b8"))
                    + '<div class="sp-note">Start the Dost program to use music.</div>')
            return
        if not sp["configured"]:
            ui.html(head.format(icon=note_icon, tag=_state_tag("Not set up", "#343952", "#c9ccdb"))
                    + '<div class="sp-note">Add your Spotify Client ID on the Settings page.</div>')
            return
        if not sp["connected"]:
            ui.html(head.format(icon=note_icon, tag=_state_tag("Not connected", "#4a2f3a", "#f0b7c1"))
                    + '<div class="sp-note">Connect your account to play music.</div>')
            st.link_button("Connect Spotify", f"{API}/spotify/login", width="stretch")
            return

        tag = _state_tag("Playing", "#24453a", "#9fe0bb") if sp["playing"] else \
            _state_tag("Connected", "#2f3352", "#c3c8f5")
        if sp["track"]:
            art = f'<img class="sp-art" src="{esc(sp["image"])}" alt="">' if sp["image"] else \
                f'<div class="sp-art blank">{ui.icon("music", 22, "#6f748e")}</div>'
            eq = '<div class="eq"><i></i><i></i><i></i><i></i></div>' if sp["playing"] else \
                '<div class="sp-artist" style="margin-top:6px">Paused</div>'
            now = (f'<div class="sp-now">{art}<div style="min-width:0">'
                   f'<div class="sp-song">{esc(sp["track"])}</div>'
                   f'<div class="sp-artist">{esc(sp["artist"] or "")}</div>{eq}</div></div>')
        else:
            who = f' as {esc(sp["account"])}' if sp["account"] else ""
            now = f'<div class="sp-note">Connected{who}. Nothing playing.</div>'
        ui.html(head.format(icon=note_icon, tag=tag) + now)
        play, nxt = st.columns(2, gap="small")
        if sp["playing"]:
            _music_button(play, "Pause", ":material/pause:", "pause")
        else:
            _music_button(play, "Play", ":material/play_arrow:", "play")
        _music_button(nxt, "Next", ":material/skip_next:", "next")


def render():
    with st.sidebar:
        ui.html(f'<div class="brand"><div class="brand-mark">{ui.BRAND_MARK}</div>'
                f'<div><b>Dost</b><span>Your desk buddy</span></div></div>')
        _status()
        st.write("")
        _spotify()
        ui.html('<div class="side-foot">Try saying “play Robbers”, “pause” or “next song”.</div>')
