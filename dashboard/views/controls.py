"""Controls: talk to Dost, start listening, play a song, export the data."""

from __future__ import annotations

import streamlit as st

import ui
from source import CFG, api_post, csv, db_path
from ui import chip, esc

EXAMPLES = ["Hello Dost", "What is 12 times 7?", "How is my room?", "Tell me a joke",
            "Be angry", "What's the weather like?"]


def _send(text: str):
    reply, error = api_post("/infer/text", {"text": text})
    st.session_state["reply"] = (text, reply, error)


def _example_picked():
    text = st.session_state.get("example")
    if text:
        _send(text)
    st.session_state["example"] = None


def _reply_card():
    if "reply" not in st.session_state:
        return
    text, reply, error = st.session_state["reply"]
    if error:
        ui.html(f'<div class="out" style="background:#f9e6e9;border-color:#f1d3d8;color:#9c4456">{esc(error)}</div>')
        return
    command = reply["command"]
    said = reply["say"] or reply["text"] or "(no words, just a face)"
    extra = f'<div class="d-card-sub" style="margin-top:8px;color:#9c4456">{esc(reply["error"])}</div>' \
        if reply["error"] else ""
    ui.html(f'''
      <div class="out" style="padding:14px 16px">
        <div style="display:flex;justify-content:space-between;gap:10px;align-items:center">
          <span class="d-label">You said “{esc(text)}”</span>
          <span>{chip(ui.COMMAND_NAME.get(command, command), ui.COMMAND_TONE.get(command, "gray"))}
                {chip(reply["face"].capitalize(), "indigo")}</span>
        </div>
        <div style="color:var(--ink);font-weight:700;font-size:1.02rem;margin-top:8px">{esc(said)}</div>
        {extra}
      </div>''')


def _talk():
    with st.container(key="card_talk"):
        ui.html(ui.card_title("keyboard", "indigo", "Talk to Dost",
                              "Type anything you would say out loud."))
        with st.form("command", clear_on_submit=True, border=False):
            box, send = st.columns([5, 1], gap="small", vertical_alignment="bottom")
            text = box.text_input("Command", placeholder="Ask Dost something…", max_chars=500,
                                  label_visibility="collapsed")
            sent = send.form_submit_button("Send", type="primary", width="stretch")
        if sent and text.strip():
            _send(text)
        elif sent:
            st.session_state["reply"] = ("", None, "Type something first.")
        st.pills("Try one", EXAMPLES, key="example", on_change=_example_picked,
                 label_visibility="collapsed")
        _reply_card()


def _listen():
    with st.container(key="card_listen"):
        ui.html(ui.card_title("mic", "sage", "Listen",
                              f"Records {CFG['voice']['listen_s']} seconds, then Dost answers."))
        if st.button("Use Dost's microphone", icon=":material/settings_voice:", width="stretch"):
            _listen_on("dost", "Dost's microphone")
        if st.button("Use the laptop microphone", icon=":material/laptop_chromebook:", width="stretch"):
            _listen_on("laptop", "the laptop microphone")
        ui.html('<p class="d-card-sub">You can also touch the pad on Dost.</p>')


def _listen_on(mic: str, name: str):
    _, error = api_post("/listen", {"mic": mic, "sec": CFG["voice"]["listen_s"]})
    if error:
        st.error(error)
    else:
        st.toast(f"Listening on {name}. Speak now.")


def _music():
    with st.container(key="card_music"):
        ui.html(ui.card_title("music", "teal", "Play a song", "Plays on your Spotify account."))
        with st.form("song", clear_on_submit=True, border=False):
            box, go = st.columns([5, 1], gap="small", vertical_alignment="bottom")
            song = box.text_input("Song", placeholder="Song name, or song by artist",
                                  label_visibility="collapsed")
            play = go.form_submit_button("Play", width="stretch")
        if play and song.strip():
            reply, error = api_post("/spotify/play", {"action": "play", "song": song})
            if error:
                st.error(error)
            elif reply["face"] == "confused":
                st.warning(reply["say"] or reply["text"])
            else:
                st.toast(reply["say"] or "Playing")


def _export():
    with st.container(key="card_export"):
        ui.html(ui.card_title("download", "sand", "Export data", "Spreadsheet files (CSV)."))
        if not db_path().is_file():
            ui.html('<p class="d-card-sub">No data yet. It is saved once the Dost program runs.</p>')
            return
        a, b = st.columns(2, gap="small")
        a.download_button("Commands", lambda: csv("interactions"), "interactions.csv", "text/csv",
                          icon=":material/download:", width="stretch")
        b.download_button("Sensor readings", lambda: csv("sensor_readings"), "sensor_readings.csv",
                          "text/csv", icon=":material/download:", width="stretch")


def page():
    ui.page_head("Controls", "Talk to Dost, start listening, or play a song.", "Dost")
    left, right = st.columns([7, 5], gap="medium")
    with left:
        _talk()
    with right:
        _listen()
    left, right = st.columns([7, 5], gap="medium")
    with left:
        _music()
    with right:
        _export()
