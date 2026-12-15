"""Dost main laptop program: joins the USB link, the AI, the decision rules and
the database.

    python app/main.py            # real Dost on USB (port found automatically)
    python app/main.py --sim      # fake Dost
    python app/main.py --port COM5

The API (api/server.py) runs inside this program, on http://127.0.0.1:8000.
Commands are typed here or spoken: touch the pad -> Dost records -> the clip comes
over USB -> transcribe -> understand -> decision rules -> React message -> speak.
"""

from __future__ import annotations

import argparse
import logging
import sys
import threading
import time
from pathlib import Path

if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent    # the .exe folder
else:
    ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from app import db, fusion, intent, link, simulator, speak, stt, weather  # noqa: E402

APP_DIR = ROOT / "app"
log = logging.getLogger("dost")


def load_config(path: str | Path = APP_DIR / "config.yaml") -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def model_path(name: str) -> str:
    """A copy in the models folder (next to the .exe) wins over a download."""
    local = ROOT / "models" / name
    return str(local) if local.exists() else name


class Core:
    """Everything the program does. The API wraps this same object."""

    def __init__(self, cfg: dict, sim: bool = False, port: str | None = None,
                 db_path: str | Path | None = None):
        self.cfg = cfg
        self.db = db.Database(db_path or ROOT / cfg["db"]["path"])
        weather.saved_path = self.db.path.parent / "weather.json"

        self.sim = simulator.FakeSerial() if sim else None
        lc = cfg["link"]
        self.link = link.DostLink(
            port=port,
            baud=lc["baud"],
            opener=self.sim.opener if self.sim else None,
            limits=lc,
            reconnect_s=lc["reconnect_s"],
            ping_s=lc["ping_s"],
            on_reading=self._on_reading,
            on_touch=self._on_touch,
            on_audio=self._on_audio,
            on_boot=self._on_boot,
        )

        log.info("loading the intent model...")
        t = time.monotonic()
        intent.load(APP_DIR / "intents.yaml", model_path(cfg["intent"]["model"]))
        log.info("intent model ready in %.1f s", time.monotonic() - t)

        log.info("loading the speech model...")
        t = time.monotonic()
        try:
            stt.load(model_path(cfg["stt"]["model"]), cfg["stt"]["silence_rms"])
            log.info("speech model ready in %.1f s", time.monotonic() - t)
        except Exception as e:  # noqa: BLE001 - typed commands still work
            log.error("speech model not loaded, voice is off: %s", e)

        self._cmd_lock = threading.Lock()   # one command at a time
        self._mic_lock = threading.Lock()   # one laptop mic recording at a time
        self._stop = threading.Event()
        self._idle_thread: threading.Thread | None = None
        self.last_command_at = time.monotonic()
        self.asleep = False
        self.last_decision: fusion.Decision | None = None
        self.last_result: dict | None = None

    # ----- start / stop -----

    def start(self):
        self.link.start()
        self._stop.clear()
        self._idle_thread = threading.Thread(target=self._idle_loop, name="dost-idle", daemon=True)
        self._idle_thread.start()

    def stop(self):
        self._stop.set()
        self.link.stop()
        if self.sim:
            self.sim.shutdown()
        self.db.close()

    # ----- link callbacks -----

    def _on_reading(self, r: dict):
        if r["temp"] is None and r["hum"] is None and r["light"] is None:
            return  # nothing good yet
        self.db.insert_reading(r["temp"], r["hum"], r["light"])

    def _on_boot(self):
        log.info("Dost started")

    def _on_touch(self):
        voice = self.cfg["voice"]
        log.info("pad touched, listening on the %s mic", voice["mic"])
        if voice["mic"] == "laptop":
            self.listen_laptop(voice["listen_s"])
        else:
            self.listen(voice["listen_s"])

    def _on_audio(self, pcm: bytes, rate: int):
        t0 = time.monotonic()   # Dost sends while it records, so this is the end of speech
        log.info("sound clip received: %d bytes at %d Hz", len(pcm), rate)
        # on its own thread: the reader must stay free to receive the ack
        threading.Thread(target=self.handle_audio, args=(pcm, "dost_mic", t0),
                         name="dost-voice", daemon=True).start()

    # ----- voice and weather, called safely -----

    def get_weather(self) -> dict | None:
        try:
            return weather.get_weather()
        except Exception as e:  # noqa: BLE001
            log.warning("weather failed: %s", e)
        return None

    def say(self, text: str):
        if not text:
            return

        def run():
            try:
                speak.speak(text)
            except Exception as e:  # noqa: BLE001
                log.warning("speak failed: %s", e)

        threading.Thread(target=run, name="dost-speak", daemon=True).start()

    def transcribe(self, audio) -> str | None:
        try:
            return stt.transcribe(audio)
        except Exception as e:  # noqa: BLE001
            log.warning("transcribe failed: %s", e)
        return None

    def listen(self, sec: int = 3) -> int | None:
        """Asks Dost to record. The clip arrives in _on_audio."""
        return self.link.send({"cmd": "listen", "sec": sec})

    def listen_laptop(self, sec: int = 3) -> bool:
        """Records from the laptop mic in the background. False if it is already
        recording."""
        if not self._mic_lock.acquire(blocking=False):
            return False

        def run():
            try:
                self.link.send({"face": "listening"})
                pcm = stt.record_laptop_mic(sec)
            except Exception as e:  # noqa: BLE001 - no mic, mic in use, ...
                log.warning("laptop mic failed: %s", e)
                pcm = None
            finally:
                self._mic_lock.release()
            t0 = time.monotonic()
            if pcm is None:
                self._no_words("laptop_mic", t0, "laptop mic failed")
            else:
                self.handle_audio(pcm, "laptop_mic", t0)

        threading.Thread(target=run, name="dost-laptop-mic", daemon=True).start()
        return True

    # ----- commands -----

    def handle_text(self, text: str, source: str = "typed", t0: float | None = None) -> dict:
        """Words -> command -> decision -> Dost. t0 is time.monotonic() at the end
        of speech (or now, for typed commands)."""
        t0 = t0 if t0 is not None else time.monotonic()
        with self._cmd_lock:
            command, confidence, answer = intent.understand(text)
            wx = self.get_weather() if command == "weather" else None
            reading = self.link.last_reading
            decision = fusion.decide(command, confidence, answer, reading, self.cfg, weather=wx)
            result = self._react(decision, text, source, t0, command, confidence, answer)
        self.say(decision.say)
        return result

    def handle_audio(self, audio, source: str, t0: float | None = None) -> dict:
        """Sound clip -> words -> handle_text(). t0 is the end of speech."""
        t0 = t0 if t0 is not None else time.monotonic()
        words = self.transcribe(audio)
        if words is None:
            return self._no_words(source, t0, "speech-to-text failed")
        if not words:
            return self._no_words(source, t0)
        log.info("heard: %s", words)
        return self.handle_text(words, source=source, t0=t0)

    def _no_words(self, source: str, t0: float, error: str | None = None) -> dict:
        """A clip without words: says so, or asks to repeat if something failed."""
        with self._cmd_lock:
            if error:
                decision = fusion.decide("unknown", 0.0, None, self.link.last_reading, self.cfg)
                decision.reason = error
            else:
                decision = fusion.nothing_heard(self.cfg)
            result = self._react(decision, "", source, t0, "unknown", 0.0, None, error)
        self.say(decision.say)
        return result

    def _react(self, decision: fusion.Decision, text: str, source: str, t0: float,
               command: str, confidence: float, answer, error: str | None = None) -> dict:
        """Sends the decision to Dost, waits for the ack and logs it. Needs _cmd_lock."""
        response_ms = None
        if self.link.connected:
            cmd_id = self.link.send(decision.to_message())
            acked = self.link.wait_ack(cmd_id, self.cfg["link"]["ack_timeout_s"])
            if acked is None:
                error = error or "no ack from Dost"
            else:
                response_ms = round((acked - t0) * 1000, 1)
        else:
            error = error or "Dost not connected"

        self.last_decision = decision
        self.last_command_at = time.monotonic()
        self.asleep = False

        self.db.insert_interaction(
            source=source, heard=text, command=command, confidence=round(confidence, 3),
            answer=decision.say or decision.text, rule=decision.rule, face=decision.face,
            response_ms=response_ms, error=error,
        )
        result = {
            "heard": text,
            "command": command,
            "confidence": confidence,
            "answer": answer,
            "face": decision.face,
            "text": decision.text,
            "say": decision.say,
            "rule": decision.rule,
            "reason": decision.reason,
            "led": decision.led,
            "servo": decision.servo,
            "buzz": decision.buzz,
            "response_ms": response_ms,
            "error": error,
        }
        self.last_result = result
        return result

    def _idle_loop(self):
        while not self._stop.wait(1.0):
            if self.asleep or not self.link.connected:
                continue
            idle_s = time.monotonic() - self.last_command_at
            decision = fusion.idle_decision(idle_s, self.link.last_reading, self.cfg)
            if decision is None:
                continue
            with self._cmd_lock:
                self.link.send(decision.to_message())
                self.last_decision = decision
                self.asleep = True
                self.db.insert_interaction(source="idle", rule=decision.rule, face=decision.face)
            log.info("fell asleep: %s", decision.reason)

    # ----- state (for /state) -----

    def state(self) -> dict:
        d = self.last_decision
        return {
            "connected": self.link.connected,
            "reading": self.link.last_reading,
            "face": d.face if d else None,
            "text": d.text if d else None,
            "led": d.led if d else None,
            "servo": d.servo if d else None,
            "buzz": d.buzz if d else None,
            "rule": d.rule if d else None,
            "reason": d.reason if d else None,
            "asleep": self.asleep,
        }


def main(argv=None):
    p = argparse.ArgumentParser(description="Dost laptop program")
    p.add_argument("--sim", action="store_true", help="use the fake Dost")
    p.add_argument("--port", help="COM port (default: find Dost automatically)")
    p.add_argument("--db", help="database file (default from config.yaml)")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    (ROOT / "data").mkdir(exist_ok=True)
    errors = logging.FileHandler(ROOT / "data" / "error.log", encoding="utf-8")
    errors.setLevel(logging.WARNING)
    errors.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(errors)

    core = Core(load_config(), sim=args.sim, port=args.port, db_path=args.db)
    core.start()
    from api import server

    api = server.start(core, core.cfg["api"]["host"], core.cfg["api"]["port"])
    print("Type a command for Dost (or 'quit').")
    try:
        while True:
            try:
                text = input("> ").strip()
            except EOFError:
                break
            if text.lower() in ("quit", "exit"):
                break
            if not text:
                continue
            r = core.handle_text(text)
            ms = f"{r['response_ms']:.0f} ms" if r["response_ms"] is not None else r["error"]
            print(f"  {r['command']} ({r['confidence']:.2f}) -> rule {r['rule']}: "
                  f"face={r['face']} text={r['text']!r} [{ms}]")
            if r["say"]:
                print(f"  says: {r['say']}")
            print(f"  why: {r['reason']}")
    except KeyboardInterrupt:
        pass
    finally:
        api.should_exit = True
        core.stop()


if __name__ == "__main__":
    main()
