"""Dost main laptop program: joins the USB link, the AI, the decision rules and
the database.

    python app/main.py            # real Dost on USB (port found automatically)
    python app/main.py --sim      # fake Dost
    python app/main.py --port COM5

For now commands are typed. Voice (touch -> listen -> transcribe) is wired in
Part 2; see docs/HANDOFF.md.
"""

from __future__ import annotations

import argparse
import logging
import sys
import threading
import time
from pathlib import Path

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


class Core:
    """Everything the program does. The API (Part 2) wraps this same object."""

    def __init__(self, cfg: dict, sim: bool = False, port: str | None = None,
                 db_path: str | Path | None = None):
        self.cfg = cfg
        self.db = db.Database(db_path or ROOT / cfg["db"]["path"])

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
        intent.load(APP_DIR / "intents.yaml", cfg["intent"]["model"])
        log.info("intent model ready in %.1f s", time.monotonic() - t)

        self._cmd_lock = threading.Lock()   # one command at a time
        self._stop = threading.Event()
        self._idle_thread: threading.Thread | None = None
        self.last_command_at = time.monotonic()
        self.asleep = False
        self.last_decision: fusion.Decision | None = None
        self.last_result: dict | None = None
        self._warned: set[str] = set()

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
        # PART 2: send {"cmd":"listen","sec":3} here (self.listen()).
        log.info("pad touched (voice is wired in Part 2)")

    def _on_audio(self, pcm: bytes, rate: int):
        # PART 2: transcribe and call self.handle_text(words, source="dost_mic", t0=...).
        log.info("sound clip received: %d bytes at %d Hz (voice is wired in Part 2)", len(pcm), rate)

    # ----- Part 2 pieces, called safely -----

    def _warn_once(self, key: str, msg: str):
        if key not in self._warned:
            self._warned.add(key)
            log.warning(msg)

    def get_weather(self) -> dict | None:
        try:
            return weather.get_weather()
        except NotImplementedError:
            self._warn_once("weather", "weather.get_weather() not built yet (Part 2)")
        except Exception as e:  # noqa: BLE001
            log.warning("weather failed: %s", e)
        return None

    def say(self, text: str):
        if not text:
            return

        def run():
            try:
                speak.speak(text)
            except NotImplementedError:
                self._warn_once("speak", "speak.speak() not built yet (Part 2)")
            except Exception as e:  # noqa: BLE001
                log.warning("speak failed: %s", e)

        threading.Thread(target=run, name="dost-speak", daemon=True).start()

    def transcribe(self, audio) -> str | None:
        try:
            return stt.transcribe(audio)
        except NotImplementedError:
            self._warn_once("stt", "stt.transcribe() not built yet (Part 2)")
        except Exception as e:  # noqa: BLE001
            log.warning("transcribe failed: %s", e)
        return None

    def listen(self, sec: int = 3) -> int | None:
        """Asks Dost to record. The clip arrives in _on_audio."""
        return self.link.send({"cmd": "listen", "sec": sec})

    # ----- commands -----

    def handle_text(self, text: str, source: str = "typed", t0: float | None = None) -> dict:
        """Words -> command -> decision -> Dost. t0 is time.monotonic() at the end
        of speech (or now, for typed commands)."""
        t0 = t0 if t0 is not None else time.monotonic()
        with self._cmd_lock:
            error = None
            command, confidence, answer = intent.understand(text)
            wx = self.get_weather() if command == "weather" else None
            reading = self.link.last_reading
            decision = fusion.decide(command, confidence, answer, reading, self.cfg, weather=wx)

            response_ms = None
            if self.link.connected:
                cmd_id = self.link.send(decision.to_message())
                acked = self.link.wait_ack(cmd_id, self.cfg["link"]["ack_timeout_s"])
                if acked is None:
                    error = "no ack from Dost"
                else:
                    response_ms = round((acked - t0) * 1000, 1)
            else:
                error = "Dost not connected"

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
        self.say(decision.say)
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

    # ----- state (for /state in Part 2) -----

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

    core = Core(load_config(), sim=args.sim, port=args.port, db_path=args.db)
    core.start()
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
        core.stop()


if __name__ == "__main__":
    main()
