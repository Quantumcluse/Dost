"""Dost main laptop program: joins the USB link, the AI, the decision rules and
the database.

    python app/main.py            # real Dost on USB (port found automatically)
    python app/main.py --sim      # fake Dost
    python app/main.py --port COM5
    python app/main.py --window   # in Dost's own window (the .exe always does this)

The API (api/server.py) and the interface (web/) are served by this program, on
http://127.0.0.1:8000. Commands are typed there or here, or spoken: touch the pad -> Dost
records -> the clip comes over USB -> transcribe -> understand -> decision rules -> React
message -> speak.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
from collections import deque
from pathlib import Path

if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent    # the .exe folder
else:
    ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core import APP_DIR, Core, load_config, model_path  # noqa: E402, F401

log = logging.getLogger("dost")


class LogTail(logging.Handler):
    """The last log lines, for the interface's Settings page."""

    def __init__(self, size: int = 300):
        super().__init__(logging.INFO)
        self.lines: deque = deque(maxlen=size)

    def emit(self, record):
        try:
            self.lines.append({"at": record.created, "level": record.levelname.lower(),
                               "name": record.name, "message": record.getMessage()[:500]})
        except Exception:  # noqa: BLE001 - logging must never break the program
            pass


def read_commands(core: Core):
    """The "type a command" prompt. Returns at "quit" or when there is no keyboard."""
    print("Type a command for Dost (or 'quit').")
    while True:
        try:
            text = input("> ").strip()
        except EOFError:
            return
        if text.lower() in ("quit", "exit"):
            return
        if not text:
            continue
        r = core.handle_text(text)
        ms = f"{r['response_ms']:.0f} ms" if r["response_ms"] is not None else r["error"]
        print(f"  {r['command']} ({r['confidence']:.2f}) -> rule {r['rule']}: "
              f"face={r['face']} text={r['text']!r} [{ms}]")
        if r["say"]:
            print(f"  says: {r['say']}")
        print(f"  why: {r['reason']}")


def main(argv=None):
    p = argparse.ArgumentParser(description="Dost laptop program")
    p.add_argument("--sim", action="store_true", help="use the fake Dost")
    p.add_argument("--port", help="COM port (default: find Dost automatically)")
    p.add_argument("--db", help="database file (default from config.yaml)")
    p.add_argument("--api-port", type=int, help="port of the interface (default from config.yaml)")
    p.add_argument("--mute", action="store_true", help="never play a sound")
    p.add_argument("--no-prompt", action="store_true", help="no command prompt; run until stopped")
    p.add_argument("--open", action="store_true", help="open the interface in the browser")
    p.add_argument("--window", action="store_true", help="show the interface in its own window")
    p.add_argument("-v", "--verbose", action="store_true")
    if sys.stdout is None:          # the .exe has no console, and libraries write to it
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")
    args = p.parse_args(argv)
    in_window = args.window or (getattr(sys, "frozen", False) and not (args.no_prompt or args.open))

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    tail = LogTail()
    logging.getLogger().addHandler(tail)
    # downloading a model the first time logs every request
    for name in ("httpx", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)

    (ROOT / "data").mkdir(exist_ok=True)
    errors = logging.FileHandler(ROOT / "data" / "error.log", encoding="utf-8")
    errors.setLevel(logging.WARNING)
    errors.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(errors)

    cfg = load_config()
    if args.api_port:
        cfg["api"]["port"] = args.api_port
    voice = None
    if args.mute:
        from app.voice import silent_voice
        voice = silent_voice(cfg["speak"])
    url = f"http://{cfg['api']['host']}:{cfg['api']['port']}/"
    parts: list = []        # what has to be stopped at the end

    def start():
        core = Core(cfg, sim=args.sim, port=args.port, db_path=args.db, voice=voice)
        core.log_tail = tail.lines
        parts.append(core)
        core.start()
        from api import server

        api = server.start(core, cfg["api"]["host"], cfg["api"]["port"])
        parts.append(api)
        for _ in range(100):
            if api.started:
                break
            threading.Event().wait(0.1)
        if api.started:
            print(f"Dost is ready: {url}")
        elif in_window:             # nothing to show without it
            raise RuntimeError(f"port {cfg['api']['port']} is used by another program")
        return core

    from app import window
    there = window.running(url)     # a second one would fight over the USB port
    try:
        if in_window:
            window.show(url, None if there else start, ROOT / "data")
            return
        if there:
            print(f"Dost is running already: {url}")
            return
        core = start()
        if args.open:
            import webbrowser
            webbrowser.open(url)
        if args.no_prompt:
            while True:
                threading.Event().wait(1)       # in steps, so Ctrl+C works on Windows
        else:
            read_commands(core)
    except KeyboardInterrupt:
        pass
    finally:
        if parts:
            parts[0].hub.close()    # ends the open pages' streams, or the server waits for them
        if len(parts) > 1:
            parts[1].should_exit = True
        if parts:
            parts[0].stop()


if __name__ == "__main__":
    main()
    if getattr(sys, "frozen", False):
        # All is saved and closed. Unloading the AI libraries would take another 15 s.
        logging.shutdown()
        os._exit(0)
