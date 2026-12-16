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

from app import db, fusion, intent, jokes, link, simulator, speak, spotify, stt, weather  # noqa: E402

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

        speak.configure(cfg.get("speak"))
        self.jokes = jokes.JokeBook(jokes.load())
        self.pending_joke: dict | None = None      # told, waiting for "what?" or "why?"
        self.pending_joke_at = 0.0

        api_cfg = cfg["api"]
        self.spotify = spotify.Spotify(
            self.db.path.parent / "spotify.json",
            redirect_uri=f"http://{api_cfg['host']}:{api_cfg['port']}/spotify/callback",
            opener=spotify.open_player if cfg["spotify"]["open_player"] else None,
            open_wait_s=cfg["spotify"]["open_wait_s"])
        self.music_playing = False
        self.music_track: str | None = None
        self._music_checked = 0.0

        self._cmd_lock = threading.Lock()   # one command at a time
        self._mic_lock = threading.Lock()   # one laptop mic recording at a time
        self._stop = threading.Event()
        self._idle_thread: threading.Thread | None = None
        self.last_command_at = time.monotonic()
        self.asleep = False
        self._dark: bool | None = None        # the room's light now, from the readings
        self._dark_since = time.monotonic()   # when it last changed
        self._dark_seen: bool | None = None   # the light Dost last reacted to
        self._awake_until: float | None = None
        self._settle_at: float | None = None   # when an answer goes back to the resting face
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
        if r["light"] is not None:
            dark = fusion.is_dark(r, self.cfg)
            if dark != self._dark:
                self._dark, self._dark_since = dark, time.monotonic()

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
            if self._joke_waiting() and jokes.is_reveal(text) and \
                    (command in ("unknown", "joke") or confidence < 0.6):
                # "what?" / "why?" / "I don't know" after a joke: the punchline
                decision = fusion.joke_answer(self.pending_joke, self.cfg)
                command, confidence, answer = "joke", 1.0, self.pending_joke["a"]
                self.pending_joke = None
            else:
                self.pending_joke = None
                sure = confidence >= self.cfg["intent"]["confidence_min"]
                wx = self.get_weather() if command == "weather" else None
                joke = self.jokes.next() if command == "joke" and sure else None
                music = self.spotify.handle(answer or "play") if command == "music" and sure else None
                decision = fusion.decide(command, confidence, answer, self.link.last_reading,
                                         self.cfg, weather=wx, joke=joke, music=music)
                if decision.rule == "joke":
                    self.pending_joke, self.pending_joke_at = joke, time.monotonic()
                if music and music["ok"]:
                    self.music_playing = music["action"] != "pause"
                    self.music_track = music["track"] or self.music_track
            result = self._react(decision, text, source, t0, command, confidence, answer)
        self.say(decision.say)
        return result

    def music(self, action: str, source: str = "dashboard") -> dict:
        """A music action from a button ("play", "pause", "next", "play:<song>"):
        Spotify, then Dost's face, like a spoken music command."""
        t0 = time.monotonic()
        with self._cmd_lock:
            self.pending_joke = None
            music = self.spotify.handle(action)
            decision = fusion.music_decision(music, self.cfg)
            if music["ok"]:
                self.music_playing = music["action"] != "pause"
                self.music_track = music["track"] or self.music_track
            result = self._react(decision, action, source, t0, "music", 1.0, action)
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
        if decision.rule == "joke":           # the question waits for "what?" or "why?"
            show_s = self.cfg["jokes"]["answer_within_s"]
        elif decision.rule == "joke_answer":
            show_s = self.cfg["jokes"]["laugh_s"]
        else:
            show_s = self.cfg["idle"]["answer_s"]
        self._settle_at = self.last_command_at + show_s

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

    def _joke_waiting(self) -> bool:
        return self.pending_joke is not None and \
            time.monotonic() - self.pending_joke_at <= self.cfg["jokes"]["answer_within_s"]

    def _check_music(self):
        """Asks Spotify what's playing every few seconds. While a song plays, the music
        face comes back a little after any other answer; when it stops, Dost goes neutral."""
        sp = self.cfg["spotify"]
        now = time.monotonic()
        if not self.spotify.connected or now - self._music_checked < sp["check_s"]:
            return
        self._music_checked = now
        st = self.spotify.status(max_age=sp["check_s"] - 0.5)
        if st["error"]:
            return
        with self._cmd_lock:
            self.music_playing, self.music_track = st["playing"], st["track"]
            face = self.last_decision.face if self.last_decision else None
            quiet = time.monotonic() - self.last_command_at >= sp["music_face_after_s"]
            decision = None
            if st["playing"] and face != "music" and quiet and not self._joke_waiting():
                decision = fusion.music_playing(st["track"], self.cfg)
            elif not st["playing"] and face == "music":
                decision = fusion.music_stopped(self.cfg)
            if decision and self.link.connected:
                self.link.send(decision.to_message())
                self.last_decision = decision
                self.asleep = False

    def _idle_send(self, decision: fusion.Decision, asleep: bool):
        """A change Dost makes on its own (no command). Needs _cmd_lock."""
        self.link.send(decision.to_message())
        self.last_decision = decision
        self.asleep = asleep
        self._settle_at = None
        self.db.insert_interaction(source="idle", rule=decision.rule, face=decision.face)
        log.info("%s: %s", decision.rule, decision.reason)

    def _check_settle(self):
        """A few seconds after an answer, back to the resting face: sleepy with the nap
        line in a dark room, the music face while a song plays, otherwise a smile."""
        if self._settle_at is None or time.monotonic() < self._settle_at:
            return
        with self._cmd_lock:
            if self._settle_at is None or time.monotonic() < self._settle_at:
                return      # a new answer came in meanwhile
            self.pending_joke = None
            dark = bool(self._dark)
            decision = fusion.rest(dark, self.music_track, self.music_playing, self.cfg)
            self._idle_send(decision, asleep=dark and not self.music_playing)
            if dark:
                self._dark_seen = True      # already asleep: no second nap for this darkness

    def _dark_for_a_while(self) -> bool:
        return bool(self._dark) and \
            time.monotonic() - self._dark_since >= self.cfg["idle"]["light_change_s"]

    def _check_light(self):
        """Dark for a few seconds: fall asleep. Bright again for a few seconds while
        asleep: wake up and show "I AM AWAKE!" for a few seconds."""
        idle = self.cfg["idle"]
        now = time.monotonic()
        with self._cmd_lock:
            if self._awake_until is not None and now >= self._awake_until:
                self._awake_until = None
                if self.last_decision and self.last_decision.rule == "light_awake":
                    self._idle_send(fusion.awake_done(self.cfg), asleep=False)
            dark = self._dark
            if dark is None or dark == self._dark_seen or now - self._dark_since < idle["light_change_s"]:
                return
            self._dark_seen = dark
            reading = self.link.last_reading
            if dark and not self.asleep and not self.music_playing and not self._joke_waiting():
                self._idle_send(fusion.light_sleep(reading, self.cfg), asleep=True)
            elif not dark and self.asleep:
                self._idle_send(fusion.light_wake(reading, self.cfg), asleep=False)
                self._awake_until = now + idle["awake_text_s"]

    def _idle_loop(self):
        while not self._stop.wait(0.25):
            try:
                self._check_music()
            except Exception:  # noqa: BLE001 - never stop the idle loop
                log.exception("music check failed")
            if not self.link.connected:
                continue
            self._check_settle()
            self._check_light()
            if self.asleep or self.music_playing:
                continue
            if not self._dark_for_a_while():
                continue    # a flicker of shade isn't a dark room
            idle_s = time.monotonic() - self.last_command_at
            decision = fusion.idle_decision(idle_s, self.link.last_reading, self.cfg)
            if decision is not None:
                with self._cmd_lock:
                    self._idle_send(decision, asleep=True)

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
            "joke_waiting": self._joke_waiting(),
            "music_playing": self.music_playing,
            "music_track": self.music_track,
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
