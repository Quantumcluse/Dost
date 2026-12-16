"""Settings: connect Spotify, and see Dost's main settings."""

from __future__ import annotations

import streamlit as st

import ui
from source import API, CFG, api_get, api_post, db_path
from ui import chip, esc


def _spotify(cfg: dict):
    with st.container(key="card_spotify_settings"):
        if cfg["connected"]:
            state = chip("Connected", "sage", dot=True)
        elif cfg["configured"]:
            state = chip("Not connected", "rose", dot=True)
        else:
            state = chip("Not set up", "gray", dot=True)
        ui.html(f'<div style="display:flex;justify-content:space-between;align-items:center">'
                f'{ui.card_title("music", "teal", "Spotify", "Lets Dost play songs on your account.")}'
                f'{state}</div>')
        if cfg["connected"]:
            ui.html(f'<div class="out"><span class="d-label">Account</span>'
                    f'<b>{esc(cfg["account"] or "Connected")}</b></div>')
            if cfg["product"] and cfg["product"] != "premium":
                st.warning("This account isn't Premium. Spotify only lets Premium accounts be "
                           "controlled, so Dost can't play songs.")

        with st.form("spotify_id", border=False):
            client_id = st.text_input("Client ID", value=cfg["client_id"] or "",
                                      placeholder="32 letters and numbers", max_chars=40)
            saved = st.form_submit_button("Save Client ID", type="primary")
        if saved:
            reply, error = api_post("/spotify/settings", {"client_id": client_id})
            if error:
                st.error(error)
            else:
                st.success("Saved. Now connect your account.")
                cfg = reply

        if cfg["configured"]:
            connect, disconnect = st.columns(2, gap="small")
            connect.link_button("Reconnect" if cfg["connected"] else "Connect Spotify",
                                f"{API}/spotify/login", icon=":material/link:", width="stretch",
                                type="secondary" if cfg["connected"] else "primary")
            if cfg["connected"] and disconnect.button("Disconnect", icon=":material/link_off:",
                                                      width="stretch"):
                _, error = api_post("/spotify/disconnect")
                if error:
                    st.error(error)
                else:
                    st.rerun()


def _steps(cfg: dict):
    ui.html(f'''
      <div class="d-card">
        {ui.card_title("spark", "indigo", "Connect your account", "Once, takes about two minutes.")}
        <ol class="steps">
          <li><span>Open <b>developer.spotify.com/dashboard</b>, log in with your Spotify account
              and click <b>Create app</b>. Any name and description will do.</span></li>
          <li><span>Under <b>Redirect URIs</b>, add exactly:<br>
              <span class="code">{esc(cfg["redirect_uri"])}</span></span></li>
          <li><span>Tick <b>Web API</b>, agree to the terms and save.</span></li>
          <li><span>Open the app's settings, copy the <b>Client ID</b> into the box here and press
              <b>Save Client ID</b>. The client secret is not needed.</span></li>
          <li><span>Press <b>Connect Spotify</b>, log in and press <b>Agree</b>.</span></li>
        </ol>
        <div class="why">Playing songs needs Spotify Premium. Dost opens Spotify on this laptop
          if it isn't open anywhere. If Spotify says your account isn't allowed, add your
          email under the app's User Management.</div>
      </div>''')


def _dost():
    room, idle = CFG["room"], CFG["idle"]
    params = [
        ("Dark below", f'{room["dark_light"]} light'),
        ("Hot above", f'{room["hot_c"]} °C'),
        ("Humid above", f'{room["humid_pct"]} %'),
        ("Nap / wake after", f'{idle["light_change_s"]} seconds'),
        ("Sleep when quiet", f'{idle["sleep_after_s"] // 60} minutes'),
        ("Recording length", f'{CFG["voice"]["listen_s"]} seconds'),
        ("Program address", API),
        ("Database", str(db_path())),
        ("Settings file", "app/config.yaml"),
    ]
    items = "".join(f'<div class="param"><span class="d-label">{esc(k)}</span><b>{esc(v)}</b></div>'
                    for k, v in params)
    ui.html(f'''
      <div class="d-card">
        {ui.card_title("gear", "sand", "Dost", "Change these in app/config.yaml, then restart the program.")}
        <div class="params">{items}</div>
      </div>''')


def page():
    ui.page_head("Settings", "Connect Spotify and check how Dost is set up.", "Dost")
    cfg = api_get("/spotify/settings")
    if cfg is None:
        ui.html('''<div class="d-card"><div class="d-card-title">The Dost program isn't running</div>
                   <p class="d-card-sub" style="margin-top:6px">Start it with
                   <span class="code">python app/main.py</span> to change settings.</p></div>''')
    else:
        left, right = st.columns([5, 6], gap="medium")
        with left:
            _spotify(cfg)
        with right:
            _steps(cfg)
    st.write("")
    _dost()
