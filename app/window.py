"""Dost's own window (Microsoft Edge WebView2, part of Windows 11). Without it the same page
works in any browser."""

from __future__ import annotations

import logging
import socket
import threading
from pathlib import Path
from urllib.parse import urlsplit

import requests

log = logging.getLogger("dost.window")

WAKING = """<!doctype html><meta charset="utf-8"><title>Dost</title><style>
body{margin:0;height:100vh;display:grid;place-content:center;justify-items:center;background:#e6efe9;
color:#22313a;font:600 22px "Segoe UI",sans-serif;gap:22px}
i{width:104px;height:72px;border-radius:30px;background:#1b2830;box-shadow:0 0 0 14px #fbfcf7;
display:flex;justify-content:center;gap:24px;align-items:center}
b{width:18px;height:4px;border-radius:3px;background:#dff5e8;animation:w 2.6s infinite}
@keyframes w{0%,55%{height:4px}65%,72%{height:20px}82%{height:4px}}
@media (prefers-reduced-motion:reduce){b{animation:none}}
</style><i><b></b><b></b></i><span>MESSAGE</span>"""


def running(url: str) -> bool:
    """Is a Dost program already there?"""
    where = urlsplit(url)
    try:
        # Windows needs two seconds to refuse a connection to a port nobody uses
        socket.create_connection((where.hostname, where.port or 80), timeout=0.3).close()
        return "device" in requests.get(url + "state", timeout=2).json()
    except (OSError, ValueError):
        return False


def show(url: str, start, data: Path) -> None:
    """Opens the window at once and runs start() behind it; the page follows when start() is
    through. start is None when Dost is running already. Returns when the window is closed."""
    import webview

    webview.settings["ALLOW_DOWNLOADS"] = True
    window = webview.create_window("Dost", html=WAKING.replace("MESSAGE", "Dost is waking up"),
                                   width=1280, height=840, min_size=(420, 560),
                                   background_color="#E6EFE9")

    def work():
        try:
            if start:
                start()
            window.load_url(url)
        except Exception:  # noqa: BLE001 - the window has to say it; nobody sees the log
            log.exception("Dost could not start")
            window.load_html(WAKING.replace(
                "MESSAGE", "Dost couldn't start. The reason is in data/error.log."))

    threading.Thread(target=work, name="dost-start", daemon=True).start()
    webview.start(private_mode=False, storage_path=str(data / "window"))
