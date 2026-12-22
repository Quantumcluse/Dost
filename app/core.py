"""Everything Dost's laptop program does, in one object. app/main.py starts it and the API
(api/server.py) wraps it.

Nothing here decides a face directly. Each part makes a claim on the Companion
(app/companion.py); _show() sends the winner to the desk and _publish() to the screen, so
the two bodies cannot disagree.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import logging
import re
import sys
import threading
import time
from pathlib import Path

import yaml

from app import (beat, db, events, fusion, games, idle, intent, jokes, lines, link, memory, mood, presence, saathi,
                 settings, simulator, spotify, stt, timers, weather, wellbeing)
from app.companion import Companion, Layer
from app.voice import Voice, talk_spans

if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent    # the .exe folder
else:
    ROOT = Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "app"
log = logging.getLogger("dost")

# faces the first firmware doesn't know -> the closest one it has
OLD_FIRMWARE_FACE = {"thinking": "neutral", "curious": "neutral", "smug": "happy", "love": "happy"}
# Firmware before protocol 3 has no Saathi faces: the nearest of its own
NO_SAATHI_FACE = {"saathi": "neutral", "saathi_read": "thinking", "saathi_think": "thinking",
                  "saathi_write": "curious", "saathi_smug": "smug", "saathi_shock": "confused",
                  "transform": "thinking"}
# What Dost keeps doing for himself when he hears a word that sounds like Saathi's topics
DOST_KEEPS = ("memory", "game", "timer", "math", "music", "time")
AUDIO_LATE_S = 4        # a recording may arrive this long after it should have ended
QUICK_S = 0.25          # work faster than this shows no thinking face
FIRST_WEATHER_S = 45    # the first look at the weather, after the start
MIN_FOCUS_S = 60        # shorter focus isn't kept
BEST_REACTION = "_best_reaction_ms"     # kept with the facts, not shown with them
DOZE_AFTER_S = 40 * 60  # in focus sessions this long he nods off once,
DOZE_AT = 0.6           # this far into it,
DOZE_S = 4.0            # for this long
TALK_EARLY_S = 0.05     # a stretch of voice is sent this much early, for the trip to the desk
TALK_PAD_MS = 60        # and its mouth moves this much longer, so the end isn't clipped

# how a line is spoken (app/voice): by rule, else by face
STYLES = {
    "greeting": "greeting", "greeting_dark": "sleepy", "welcome_back": "greeting",
    "joke": "joke", "joke_answer": "punchline",
    "timer_done": "notice", "focus_done": "notice",
    "confused": "sorry", "sad": "sorry", "music": "music", "sleepy": "sleepy",
    "happy_birthday": "greeting",
}
NAMED = ("greeting", "welcome_back", "happy_birthday", "remember_name")   # lines that can use your name
_FAVOURITE_SONG = re.compile(r"\bmy fav(?:ou?rite|e) (?:song|track)\b", re.I)


def focus_words(minutes: int) -> str:
    """45 -> "45 minutes", 60 -> "an hour", 150 -> "2 hours and 30 minutes"."""
    h, m = divmod(minutes, 60)
    hours = "" if not h else "an hour" if h == 1 else f"{h} hours"
    mins = "" if not m else "a minute" if m == 1 else f"{m} minutes"
    return " and ".join(p for p in (hours, mins) if p) or "no time"


def wet(code: int) -> bool:
    """Drizzle, rain, snow, showers or a storm (WMO codes)."""
    return code >= 51


def load_config(path: str | Path = APP_DIR / "config.yaml") -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def model_path(name: str) -> str:
    """A copy in the models folder (next to the .exe) wins over a download."""
    local = ROOT / "models" / name
    return str(local) if local.exists() else name


class Core:
    def __init__(self, cfg: dict, sim: bool = False, port: str | None = None,
                 db_path: str | Path | None = None, voice: Voice | None = None):
        self.cfg = cfg
        self.db = db.Database(db_path or ROOT / cfg["db"]["path"])
        data = self.db.path.parent
        self.settings = settings.Settings(cfg, data / "settings.json")
        weather.saved_path = data / "weather.json"
        weather.configure(cfg["weather"])

        self._lock = threading.RLock()      # the claims and everything shown
        self._ai_lock = threading.Lock()    # one sentence at a time through the model
        self._mic_lock = threading.Lock()   # one laptop mic recording at a time
        self._stop = threading.Event()
        self._tick_thread: threading.Thread | None = None

        self.hub = events.Hub()
        self.companion = Companion(fusion.rest_look(cfg))
        self.idle = idle.IdleDirector(cfg["idle"]["liveliness"])
        self.mood = mood.Mood(cfg.get("mood"))
        self.presence = presence.Presence(cfg["presence"]["away_min"])
        self.lines = lines.Lines(APP_DIR / "lines.yaml")
        self.problems: dict[str, str] = {}

        self._shown: tuple | None = None    # what the desk shows; None: unknown, send again
        self._sync_at: float | None = None  # when to bring the desk up to date
        self._dost_records = False          # the firmware draws its own listening face
        self._listen_until = 0.0
        self._thinking = 0
        self._hearing = 0                   # clips still being turned into words and an answer
        self._published: dict | None = None
        self.speech: dict | None = None     # what is being said now
        self._talk: list[tuple[float, float]] = []    # the stretches of voice still to come, for the desk's mouth
        self._talk_t0 = 0.0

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
            on_link=self._on_link,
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
            self.problems["hearing"] = ("The speech model didn't load, so I can't understand "
                                        "voices. Typing still works.")

        self.voice = voice or Voice(cfg["speak"], ROOT / "models", data / "voice_cache")
        self.voice.on_start = self._on_speech_start
        self.voice.on_end = self._on_speech_end
        self.voice.on_problem = lambda why: self._problem("voice", why)

        self.memory = memory.Memory(self.db)
        self.wellbeing = wellbeing.Wellbeing()
        self.game: games.Game | None = None
        self.beat = beat.Listener(lambda b: self._publish(), self._wants_beat)
        self._days_checked = 0.0
        self.outside: dict | None = None    # the weather, looked at every few minutes
        self._outside_at = time.monotonic() - cfg["weather"]["watch_min"] * 60 + FIRST_WEATHER_S

        self.jokes = jokes.JokeBook(jokes.load(APP_DIR / "jokes.yaml"))
        self.pending_joke: dict | None = None      # told, waiting for "what?" or "why?"
        self.pending_joke_at = 0.0

        api_cfg = cfg["api"]
        self.spotify = spotify.Spotify(
            data / "spotify.json",
            redirect_uri=f"http://{api_cfg['host']}:{api_cfg['port']}/spotify/callback",
            opener=self._open_player,
            open_wait_s=cfg["spotify"]["open_wait_s"])
        self.saathi = saathi.Saathi(data / "saathi.json")
        self.mode = "dost"                  # or "saathi", the study personality
        self._pages: list[str] = []         # a long Saathi answer, one screen at a time
        self._page_i = 0
        self._page_face = ""
        self._page_rule = ""
        self._page_at = 0.0
        self._after_transform: tuple[float, str] | None = None
        self.music_playing = False
        self.music_track: str | None = None
        self.music_info: dict = {}
        self._music_checked = -1e9

        saved = self.db.load_timer()
        self.timer: timers.Timer | None = timers.Timer(**saved) if saved else None
        self._dozed = False

        self.last_command_at = time.monotonic()
        self.last_touch: float | None = None
        self._dark: bool | None = None        # the room's light now, from the readings
        self._dark_since = time.monotonic()   # when it last changed
        self._dark_seen: bool | None = None   # the light Dost last reacted to
        self.last_result: dict | None = None
        self.log_tail: list = []

    # ----- start / stop -----

    def start(self):
        self.link.start()
        self._stop.clear()
        self._tick_thread = threading.Thread(target=self._tick_loop, name="dost-tick", daemon=True)
        self._tick_thread.start()
        threading.Thread(target=self._music_loop, name="dost-music", daemon=True).start()
        self.beat.start()
        self.voice.prepare([(line, STYLES.get(rule, "answer")) for rule, line in self.lines.fixed()]
                           + [(j["q"], "joke") for j in self.jokes.jokes]
                           + [(j["a"], "punchline") for j in self.jokes.jokes])

    def stop(self):
        self._stop.set()
        self.beat.stop()
        self.hub.close()
        self.voice.close()
        if self._tick_thread:
            self._tick_thread.join(timeout=2)
        self.link.stop()
        if self.sim:
            self.sim.shutdown()
        self.db.close()

    # ----- showing the winner -----

    @property
    def last_decision(self) -> fusion.Decision:
        """The look that is showing now."""
        return self.companion.current().look

    @property
    def asleep(self) -> bool:
        c = self.companion.current()
        return c.look.face == "sleepy" and c.layer in (Layer.SLEEP, Layer.MANUAL)

    def _show(self, force: bool = False) -> int | None:
        """Sends the winning look to the desk if it isn't showing yet. force: always, with
        its sound. Needs _lock. Returns the message id, or None if nothing was sent."""
        if not self.link.connected:
            self._shown = None
            return None
        c = self.companion.current()
        if c.layer == Layer.LISTENING and self._dost_records:
            self._shown = None              # the firmware shows it, then puts the old face back
            return None
        msg = c.look.to_message()
        msg["face"] = fusion.in_mode(msg["face"], self.mode)
        if c.look.face == "music":
            msg["text"] = ""                # the music face has no room for a title
        if self.link.proto < 3:
            msg["face"] = NO_SAATHI_FACE.get(msg["face"], msg["face"])
        if self.link.proto < 2:
            msg["face"] = OLD_FIRMWARE_FACE.get(msg["face"], msg["face"])
        key = (msg["face"], msg["text"], tuple(msg.get("led") or ()))
        if not force:
            if key == self._shown:
                return None
            msg["buzz"] = "none"            # an old look coming back doesn't beep again
        self._shown = key
        return self.link.send(msg)

    def _update(self):
        """After any change of claims."""
        with self._lock:
            self._show()
            self._publish()

    def _publish(self):
        """Tells the interface, if anything but a sensor value changed."""
        with self._lock:
            state = self.state()
            steady = {k: v for k, v in state.items() if k not in ("reading", "sensors")}
            steady["device"] = {k: v for k, v in state["device"].items() if k != "last_ack_ms"}
            if steady != self._published:
                self._published = steady
                self.hub.publish("state", state)

    def _problem(self, code: str, message: str | None):
        """Something the user should know, or (None) that it works again."""
        with self._lock:
            if self.problems.get(code) == message:
                return
            if message:
                self.problems[code] = message
                self.idle.busy(problem=True)
                log.warning("%s: %s", code, message)
            else:
                self.problems.pop(code, None)
            self._publish()

    # ----- link callbacks (on the link's threads) -----

    def _on_link(self, connected: bool):
        with self._lock:
            self._shown = None
            # the board restarts when the port opens: wait for "boot", or a moment without it
            self._sync_at = time.monotonic() + link.SETTLE_S if connected else None
            if not connected and self._dost_records:
                self._dost_records = False
                self.companion.release(Layer.LISTENING)
            self._publish()

    def _on_boot(self):
        log.info("Dost started (firmware %s)", self.link.firmware or "before V3")
        with self._lock:
            self._shown = None
            self._sync_at = time.monotonic() + 1.0      # after his "DOST" splash

    def _on_reading(self, _reading: dict):
        sensors = self.link.sensors()
        good = {k: s["value"] if s["status"] == "valid" else None for k, s in sensors.items()}
        if good["light"] is not None:
            self._see_light(good["light"])
        self.hub.publish("sensors", {**sensors, "dark": self._dark})
        if any(v is not None for v in good.values()):
            self.db.insert_reading(good["temp"], good["hum"], good["light"])

    def _see_light(self, light: int):
        room = self.cfg["room"]
        if light < room["dark_light"]:
            dark = True
        elif light > room["bright_light"] or self._dark is None:
            dark = False
        else:
            return          # in between: whatever it was
        if dark != self._dark:
            self._dark, self._dark_since = dark, time.monotonic()

    def reading(self) -> dict | None:
        """The last reading for the rules, with Dost's own idea of dark or bright."""
        r = self.link.last_reading
        return {**r, "dark": self._dark} if r and self._dark is not None else r

    def _on_touch(self):
        self.last_touch = time.time()
        if self.game:                       # during a game the pad plays, it doesn't listen
            self.play("tap", source="pad")
            return
        if self._hearing:
            # the last clip isn't answered yet: recording now would catch his own answer
            log.info("pad touched while the last clip is still being answered: ignored")
            return
        voice = self.cfg["voice"]
        log.info("pad touched, listening on the %s mic", voice["mic"])
        if voice["mic"] == "laptop":
            self.listen_laptop(voice["listen_s"])
        elif voice.get("until_quiet") and self.link.proto >= 4:
            self.listen(voice["listen_max_s"], quiet_ms=voice["quiet_ms"], wait_ms=voice["wait_ms"])
        else:
            self.listen(voice["listen_s"])

    def _on_audio(self, pcm: bytes, rate: int):
        t0 = time.monotonic()   # Dost sends while it records, so this is the end of speech
        log.info("sound clip received: %d bytes at %d Hz", len(pcm), rate)
        with self._lock:
            self._dost_records = False
            self._shown = None
            self._problem("microphone", None)
            self._hearing += 1
        # on its own thread: the reader must stay free to receive the ack
        threading.Thread(target=self._hear_clip, args=(pcm, "dost_mic", t0),
                         name="dost-voice", daemon=True).start()

    def _hear_clip(self, audio, source: str, t0: float):
        """handle_audio() for a recorded clip; the caller has counted it in _hearing."""
        try:
            self.handle_audio(audio, source, t0)
        finally:
            with self._lock:
                self._hearing -= 1

    # ----- speaking -----

    def say(self, text: str, style: str = "answer"):
        if text and self.cfg["speak"]["enabled"]:
            self.voice.say(text, style)

    def hush(self):
        """Stops talking at once."""
        self.voice.stop()

    def _on_speech_start(self, text: str, duration_s: float, loudness: list[float], step_s: float,
                         heard_in_s: float = 0.0):
        self._problem("voice", None)
        with self._lock:
            self.speech = {"text": text, "duration_ms": round(duration_s * 1000),
                           "started_at": time.time()}
            # the mouth on the desk moves only while the voice sounds, and rests in its pauses
            self._talk = talk_spans(loudness, step_s) or [(0.0, duration_s)]
            self._talk_t0 = time.monotonic() + heard_in_s      # when you really hear it
            self._send_talk()
            self.hub.publish("speech", {**self.speech, "loudness": loudness,
                                        "step_ms": round(step_s * 1000), "heard_in_ms": round(heard_in_s * 1000)})
            self._publish()

    def _on_speech_end(self, finished: bool):
        with self._lock:
            self.speech = None
            self._talk = []
            if not finished and self.link.connected and self.link.proto >= 2:
                self.link.send({"talk": 0})
            self.companion.keep(Layer.ANSWER, self.cfg["idle"]["after_speech_s"])
            self.hub.publish("speech", None)
            self._publish()

    def _send_talk(self):
        """Opens the mouth on the desk for each stretch of voice as it starts. Called with the lock."""
        gone = time.monotonic() - self._talk_t0
        while self._talk and self._talk[0][0] <= gone + TALK_EARLY_S:
            start, seconds = self._talk.pop(0)
            if self.link.connected and self.link.proto >= 2:
                self.link.send({"talk": round((start + seconds - gone) * 1000) + TALK_PAD_MS})

    # ----- hearing -----

    def transcribe(self, audio) -> str | None:
        try:
            return stt.transcribe(audio)
        except Exception as e:  # noqa: BLE001
            log.warning("transcribe failed: %s", e)
        return None

    def listen(self, sec: int = 3, quiet_ms: int | None = None, wait_ms: int | None = None) -> int | None:
        """Asks Dost to record. The clip arrives in _on_audio. With quiet_ms (firmware with
        protocol 4) he stops by himself once you have been quiet that long, and sec is only
        the longest it may take."""
        self.hush()             # or he would hear himself
        cmd = {"cmd": "listen", "sec": sec}
        if quiet_ms is not None:
            cmd["quiet_ms"] = int(quiet_ms)
            if wait_ms is not None:
                cmd["wait_ms"] = int(wait_ms)
        with self._lock:
            self._dost_records = True
            # stopping when you do: no countdown to show, only the longest it may take
            self._listen_until = 0.0 if quiet_ms is not None else time.time() + sec
            self.companion.claim(Layer.LISTENING, fusion.listening_look("dost"), sec + AUDIO_LATE_S)
            cmd_id = self.link.send(cmd)
            self._update()
        return cmd_id

    def listen_laptop(self, sec: int = 3) -> bool:
        """Records from the laptop mic in the background. False if it is already
        recording."""
        if not self._mic_lock.acquire(blocking=False):
            return False
        self.hush()

        def run():
            pcm = None
            try:
                with self._lock:
                    self._dost_records = False
                    self._listen_until = time.time() + sec
                    self.companion.claim(Layer.LISTENING, fusion.listening_look("laptop"), sec + 10)
                    self._update()
                pcm = stt.record_laptop_mic(sec, self.cfg["voice"]["input"])
                self._problem("microphone", None)
            except Exception as e:  # noqa: BLE001 - no mic, mic in use, ...
                log.warning("laptop mic failed: %s", e)
                self._problem("microphone", "The laptop's microphone didn't work. Is another "
                                            "program using it, or is it switched off in Windows?")
            finally:
                self._mic_lock.release()
            t0 = time.monotonic()
            if pcm is None:
                with self._lock:
                    self.companion.release(Layer.LISTENING)
                self._no_words("laptop_mic", t0, "laptop mic failed")
            else:
                with self._lock:
                    self._hearing += 1
                self._hear_clip(pcm, "laptop_mic", t0)

        threading.Thread(target=run, name="dost-laptop-mic", daemon=True).start()
        return True

    @contextlib.contextmanager
    def _think(self, why: str, after_s: float = QUICK_S):
        """Shows the thinking face if the work inside takes longer than a moment."""
        done = threading.Event()

        def show():
            with self._lock:
                if not done.is_set():
                    self.companion.claim(Layer.THINKING, fusion.thinking_look(why), 60)
                    self._update()

        with self._lock:
            self._thinking += 1
            if after_s:
                threading.Thread(target=lambda: done.wait(after_s) or show(),
                                 name="dost-think", daemon=True).start()
            else:
                show()
            self._publish()
        try:
            yield
        except Exception:
            self.companion.release(Layer.THINKING)
            raise
        finally:
            with self._lock:
                done.set()
                self._thinking -= 1
                # the thinking face stays until the answer replaces it (_react), so the
                # old face doesn't flash up in between

    # ----- commands -----

    def get_weather(self) -> dict | None:
        try:
            w = weather.get_weather()
            self._problem("weather", "No fresh weather, so this is the last one I saw."
                          if w.get("cached") else None)
            return w
        except Exception as e:  # noqa: BLE001
            log.warning("weather failed: %s", e)
            self._problem("weather", "I can't reach the weather service. Is the internet on?")
        return None

    def handle_text(self, text: str, source: str = "typed", t0: float | None = None) -> dict:
        """Words -> command -> decision -> Dost. t0 is time.monotonic() at the end
        of speech (or now, for typed commands)."""
        t0 = t0 if t0 is not None else time.monotonic()
        self.hush()         # he stops talking when you do
        step = saathi.page_word(text) if self.mode == "saathi" and self._pages else 0
        if step:
            return self._turn_page(step, text, source, t0)
        to = saathi.transform_to(text)
        if to:
            return self.transform(to, source=source, text=text, t0=t0)
        with self._lock:
            self._pages = []                # a new question ends the old pages
        if self.mode == "saathi":
            asked = saathi.topic(text)
            if asked:
                return self._saathi_answer(asked, text, source, t0)
        joke = None
        move = games.parse(text, self.game.kind if self.game else None) if self.mode == "dost" else None
        if move:
            d = self.play(*move, source=None)
            return self._react(d, text, source, t0, "game", 1.0, None)
        with self._think("working out what you said"):
            with self._ai_lock:
                command, confidence, answer = intent.understand(text)
            if self.mode == "saathi":
                decision = None             # decided below, outside the thinking
            else:
                decision, joke, command, confidence, answer = \
                    self._dost_decision(text, command, confidence, answer)
        if decision is None:
            return self._saathi_text(text, command, confidence, answer, source, t0)
        if decision.rule == "joke":
            self.pending_joke, self.pending_joke_at = joke, time.monotonic()
        return self._react(decision, text, source, t0, command, confidence, answer)

    def _dost_decision(self, text: str, command: str, confidence: float, answer):
        """What Dost does with a command. -> (decision, the joke told or None, and the command,
        confidence and answer to log)"""
        joke = None
        with self._lock:
            told = self.pending_joke if self._joke_waiting() else None
            self.pending_joke = None
        sure = confidence >= self.cfg["intent"]["confidence_min"]
        # Saathi's topics: by meaning, or by their words unless Dost does it himself
        asked = command if command in fusion.SAATHI_TOPICS and sure else \
            saathi.topic(text) if command not in DOST_KEEPS else None
        if told and jokes.is_reveal(text) and (command in ("unknown", "joke") or confidence < 0.6):
            # "what?" / "why?" / "I don't know" after a joke: the punchline
            decision = fusion.joke_answer(told, self.cfg)
            command, confidence, answer = "joke", 1.0, told["a"]
        elif asked:
            decision = self._refuse("saathi_only", fusion.SAATHI_TOPIC_SAID[asked])
        elif command == "time":
            decision = fusion.time_decision(dt.datetime.now(), self.cfg)
        elif command == "timer":
            decision = self._timer_command(text)
        elif command == "memory":
            decision = self._memory_command(text)
        else:
            wx = self.get_weather() if command == "weather" else None
            joke = self.jokes.next() if command == "joke" and sure else None
            music = self._music(answer or "play") if command == "music" and sure else None
            decision = fusion.decide(command, confidence, answer, self.reading(),
                                     self.cfg, weather=wx, joke=joke, music=music)
        return decision, joke, command, confidence, answer

    # ----- Saathi, the study personality -----

    def _refuse(self, rule: str, thing: str) -> fusion.Decision:
        """Dost asked for Saathi's things, or Saathi for Dost's."""
        default = (f"I don't do {thing}. Say study mode on for Saathi." if rule == "saathi_only"
                   else f"I'm Saathi. I do deadlines, not {thing}. Say transform to Dost for that.")
        say = self.lines.pick(rule, default, thing=thing)
        say = say[:1].upper() + say[1:]
        return (fusion.saathi_only if rule == "saathi_only" else fusion.dost_only)(thing, say, self.cfg)

    def _saathi_text(self, text: str, command: str, confidence: float, answer, source: str,
                     t0: float) -> dict:
        """What Saathi does with a command: his topics, greetings, sums, the time and timers;
        Dost's things are refused."""
        sure = confidence >= self.cfg["intent"]["confidence_min"]
        if command in fusion.SAATHI_TOPICS and sure:
            return self._saathi_answer(command, text, source, t0, confidence)
        if command == "greeting" and sure:
            decision = fusion.saathi_greeting(self.cfg)
        elif command == "math":
            decision = fusion.decide(command, confidence, answer, self.reading(), self.cfg)
        elif command == "time":
            decision = fusion.time_decision(dt.datetime.now(), self.cfg)
        elif command == "timer":
            decision = self._timer_command(text)
        elif command in fusion.DOST_THINGS and (sure or command in DOST_KEEPS):
            decision = self._refuse("dost_only", fusion.DOST_THINGS[command])
        else:
            decision = fusion.saathi_unsure(self.cfg)
        return self._react(decision, text, source, t0, command, confidence, answer)

    def _saathi_answer(self, topic: str, text: str, source: str, t0: float,
                       confidence: float = 1.0) -> dict:
        """Asks the Saathi website and answers, one page of the small screen at a time."""
        with self._think("asking Saathi"):
            try:
                reply = saathi.reply_for(topic, self.saathi.fetch(), text)
                self._problem("saathi", None if not self.saathi.last_error else self.saathi.last_error)
            except saathi.SaathiError as e:
                reply = saathi.error_reply(e)
                self._problem("saathi", None if e.code == "not_setup" else e.message)
        result = self._react(fusion.saathi_answer(reply, self.cfg), text, source, t0, topic,
                             confidence, reply.pages[0] if reply.pages else None)
        if len(reply.pages) > 1:
            with self._lock:
                self._pages, self._page_i = list(reply.pages), 0
                self._page_face, self._page_rule = reply.face, reply.rule
                self._page_at = time.monotonic() + self.cfg["saathi"]["page_s"]
        return result

    def _page_look(self) -> fusion.Decision:
        return fusion.saathi_page(self._pages[self._page_i], self._page_face, self._page_rule, self.cfg)

    def _check_pages(self):
        """Turns the pages of a long answer by itself."""
        with self._lock:
            if not self._pages:
                return
            c = self.companion.get(Layer.ANSWER)
            if self.mode != "saathi" or c is None or c.look.rule != self._page_rule:
                self._pages = []            # something else is showing now
                return
            if time.monotonic() < self._page_at:
                return
            if self._page_i + 1 >= len(self._pages):
                self._page_at = float("inf")    # the last page stays like any answer
                return
            self._page_i += 1
            last = self._page_i + 1 == len(self._pages)
            page_s = self.cfg["saathi"]["page_s"]
            self.companion.claim(Layer.ANSWER, self._page_look(),
                                 self.cfg["idle"]["answer_s"] if last else page_s + 1)
            self._page_at = time.monotonic() + page_s
            self._update()

    def _turn_page(self, step: int, text: str, source: str, t0: float) -> dict:
        """"next" or "back" while a long answer is showing."""
        with self._lock:
            i = self._page_i + step
            end = not 0 <= i < len(self._pages)
            self._page_i = max(0, min(len(self._pages) - 1, i))
            d = self._page_look()
            page_s = self.cfg["saathi"]["page_s"]
            self._page_at = time.monotonic() + page_s + 2     # a little longer: you asked for it
        if end:
            d.say = "That's everything." if step > 0 else "That's the first one."
        result = self._react(d, text, source, t0, "page", 1.0, d.text)
        return result

    def transform(self, to: str, source: str = "window", text: str = "",
                  t0: float | None = None) -> dict:
        """Dost becomes Saathi (study mode), or Saathi becomes Dost again."""
        t0 = t0 if t0 is not None else time.monotonic()
        if to not in fusion.MODES:
            raise ValueError(f"no personality called {to}")
        heard = text or f"transform to {to}"
        if to == self.mode:
            return self._react(fusion.already(to, self.cfg), heard, source, t0, "transform", 1.0, to)
        with self._lock:
            self.mode = to
            self._pages = []
            self.pending_joke = None
            if self.game:
                self._end_game("transform")
            self.companion.release(Layer.GAME, Layer.IDLE, Layer.JOKE, Layer.MANUAL)
            if to == "saathi":
                self.companion.release(Layer.MUSIC)
            self.companion.claim(Layer.REST, self._rest_look())
            self.idle.busy()
        decision = fusion.transform_look(to, self.cfg)
        result = self._react(decision, heard, source, t0, "transform", 1.0, to)
        took = self.cfg["saathi"]["transform_s"]
        with self._lock:
            self.companion.claim(Layer.ANSWER, decision, took)
            self._after_transform = (time.monotonic() + took, to)
        log.info("now %s", "Saathi" if to == "saathi" else "Dost")
        return result

    def _check_transform(self):
        """After the transformation, the new personality says hello."""
        with self._lock:
            if not self._after_transform or time.monotonic() < self._after_transform[0]:
                return
            to = self._after_transform[1]
            self._after_transform = None
            c = self.companion.get(Layer.ANSWER)
            answered = c is not None and not c.look.rule.startswith("transform_")
        if to == self.mode and not answered:       # a question asked meanwhile goes first
            self._own_words(fusion.transformed(to, self.cfg), self.cfg["idle"]["answer_s"])

    def _open_player(self) -> str | None:
        return spotify.open_player() if self.cfg["spotify"]["open_player"] else None

    def _music(self, action: str) -> dict:
        if action.startswith("play:") and _FAVOURITE_SONG.search(action):
            song = self.memory.facts.get("favourite:song")
            if not song:
                return {"ok": False, "action": "play", "track": None, "code": "not_found",
                        "message": "You haven't told me your favourite song yet. Say: my favourite song is, "
                                   "and its name."}
            action = f"play:{song}"
        music = self.spotify.handle(action)
        if music["ok"]:
            self.music_playing = music["action"] != "pause"
            self.music_track = music["track"] or self.music_track
            # look again soon: "next" doesn't say which song it is
            self._music_checked = time.monotonic() - self.cfg["spotify"]["check_s"] + 1.5
            self._problem("spotify", None)
        elif music["code"] in ("network", "auth", "rate_limited", "premium"):
            self._problem("spotify", music["message"])
        return music

    def music(self, action: str, source: str = "dashboard") -> dict:
        """A music action from a button ("play", "pause", "next", "previous", "play:<song>"):
        Spotify, then Dost's face, like a spoken music command."""
        t0 = time.monotonic()
        self.pending_joke = None
        with self._think("asking Spotify"):
            music = self._music(action)
        return self._react(fusion.music_decision(music, self.cfg), action, source, t0,
                           "music", 1.0, action)

    def handle_audio(self, audio, source: str, t0: float | None = None) -> dict:
        """Sound clip -> words -> handle_text(). t0 is the end of speech."""
        t0 = t0 if t0 is not None else time.monotonic()
        with self._lock:
            self.companion.release(Layer.LISTENING)
            thinking = self._think("working out what I heard", after_s=0)
        with thinking:
            words = self.transcribe(audio)
        if words is None:
            return self._no_words(source, t0, "speech-to-text failed")
        if not words:
            return self._no_words(source, t0)
        log.info("heard: %s", words)
        return self.handle_text(words, source=source, t0=t0)

    def _no_words(self, source: str, t0: float, error: str | None = None) -> dict:
        """A clip without words: says so, or asks to repeat if something failed."""
        if error:
            decision = fusion.decide("unknown", 0.0, None, self.reading(), self.cfg)
            decision.reason = error
        else:
            decision = fusion.nothing_heard(self.cfg)
        return self._react(decision, "", source, t0, "unknown", 0.0, None, error)

    def _react(self, decision: fusion.Decision, text: str, source: str, t0: float,
               command: str, confidence: float, answer, error: str | None = None) -> dict:
        """Shows the decision, waits until the desk shows it too, logs it and says it."""
        self._line(decision)
        self.mood.feel(decision.rule, decision.face)     # after the line: said in the old mood
        with self._lock:
            self.last_command_at = time.monotonic()
            self.idle.busy(problem=bool(error) or decision.face == "confused")
            if self.companion.get(Layer.MANUAL):
                self.companion.release(Layer.MANUAL)        # a command ends what was set by hand
            self.companion.release(Layer.THINKING, Layer.JOKE)
            if decision.rule.startswith("game_"):     # shown by the game's own layer
                pass
            elif decision.rule == "joke":         # the question waits for "what?" or "why?"
                self.companion.release(Layer.ANSWER)
                self.companion.claim(Layer.JOKE, decision, self.cfg["jokes"]["answer_within_s"])
            else:
                self.companion.claim(Layer.ANSWER, decision,
                                     self.cfg["jokes"]["laugh_s"] if decision.rule == "joke_answer"
                                     else self.cfg["idle"]["answer_s"])
            self._claim_music()
            connected = self.link.connected
            cmd_id = self._show(force=self.companion.current().look is decision)
            self._publish()

        response_ms = None
        if not connected:
            error = error or "Dost not connected"
        elif cmd_id is not None:
            acked = self.link.wait_ack(cmd_id, self.cfg["link"]["ack_timeout_s"])
            if acked is None:
                error = error or "no ack from Dost"
                with self._lock:
                    self._shown = None      # not sure what he shows: send it again
            else:
                response_ms = round((acked - t0) * 1000, 1)

        shown_face = fusion.in_mode(decision.face, self.mode)
        row = {
            "source": source, "heard": text, "command": command, "confidence": round(confidence, 3),
            "answer": decision.say or decision.text, "rule": decision.rule, "face": shown_face,
            "response_ms": response_ms, "error": error,
        }
        ts = db.now_iso()
        row_id = self.db.insert_interaction(ts=ts, **row)
        result = {
            "heard": text,
            "command": command,
            "confidence": confidence,
            "answer": answer,
            "face": shown_face,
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
        self.hub.publish("interaction", {"id": row_id, "ts": ts, **row})
        self.say(decision.say, STYLES.get(decision.rule, STYLES.get(decision.face, "answer")))
        return result

    def _joke_waiting(self) -> bool:
        return self.pending_joke is not None and \
            time.monotonic() - self.pending_joke_at <= self.cfg["jokes"]["answer_within_s"]

    # ----- by hand, from the interface -----

    def react(self, face: str, text: str = "", led: list[int] | None = None,
              buzz: str = "none", seconds: float = 30):
        """Shows a chosen face, message or light for a while."""
        d = fusion.Decision(face=face, text=text, buzz=buzz, led=led or [0, 0, 0],
                            rule="manual", reason="chosen in Device controls")
        if led is None:
            fusion.face_light(d, self.cfg)
        with self._lock:
            self.companion.release(Layer.ANSWER)
            self.companion.claim(Layer.MANUAL, d, seconds)
            self.idle.busy()
            self._show(force=True)
            self._publish()

    def clear(self):
        """Ends what was chosen by hand."""
        with self._lock:
            self.companion.release(Layer.MANUAL)
            self._update()

    def sleep(self):
        with self._lock:
            d = fusion.light_sleep(None, self.cfg)
            d.rule, d.reason = "manual_asleep", "you sent Dost to sleep"
            self.companion.release(Layer.ANSWER, Layer.JOKE, Layer.WAKE)
            self.companion.claim(Layer.MANUAL, d)
            self._log_own(d)
            self._update()

    def wake(self):
        with self._lock:
            self.companion.release(Layer.MANUAL, Layer.SLEEP)
            self.last_command_at = time.monotonic()
            d = fusion.light_wake(self.reading(), self.cfg)
            d.reason = "you woke Dost up"
            self.companion.claim(Layer.WAKE, d, self.cfg["idle"]["awake_text_s"])
            self._log_own(d)
            self._update()

    def pet(self):
        with self._lock:
            self.companion.claim(Layer.ANSWER, fusion.petted(self.cfg), 3)
            self.idle.busy()
            self._update()
        if self.cfg["speak"]["enabled"] and self.cfg["speak"]["chirps"]:
            self.voice.chirp("giggle")

    # ----- games -----

    def play(self, action: str, value: str = "", source: str | None = "window") -> fusion.Decision:
        """action: start (value "reaction" or "rps"), tap, choose (value a hand) or stop.
        source None: the caller logs and says it (typed or spoken words)."""
        now = time.monotonic()
        with self._lock:
            g = self.game
            if action == "start":
                g = self.game = games.new(value)
                if isinstance(g, games.Reaction):
                    best = self.memory.facts.get(BEST_REACTION)
                    g.best_ms = int(best) if best else None
                look = g.start(now)
            elif g is None:
                look = games.Look("curious", "No game now", "We're not playing. Say: play rock paper scissors.")
            elif action == "stop":
                look = self._end_game("stopped")
            elif action == "choose" and isinstance(g, games.Rps):
                look = g.choose(value, now)
            elif action == "tap":
                look = g.tap(now)
            else:
                look = games.Look("curious", "Tap to play")
        d = self._game_look(look)
        if source is not None:
            self._log_own(d)
            if look.say:
                self.hush()
                self.say(look.say)
        return d

    def _game_look(self, look: games.Look) -> fusion.Decision:
        kind = self.game.kind if self.game else "over"
        d = fusion.Decision(face=look.face, text=look.text, buzz=look.buzz, led=fusion._led(self.cfg, "off"),
                            rule=f"game_{kind}", reason=f"playing {kind}" if self.game else "the game is over",
                            say=look.say)
        with self._lock:
            if self.game:
                self.companion.release(Layer.ANSWER)        # an old answer mustn't hide the game
                self.companion.claim(Layer.GAME, d, games.OVER_AFTER_S + 5)
                if isinstance(self.game, games.Reaction) and self.game.best_ms is not None \
                        and str(self.game.best_ms) != self.memory.facts.get(BEST_REACTION):
                    self.memory.remember(BEST_REACTION, str(self.game.best_ms))
            else:
                self.companion.release(Layer.GAME)
                self.companion.claim(Layer.ANSWER, d, 4)
            self._show(force=True)
            self._publish()
        return d

    def _end_game(self, why: str) -> games.Look:
        """Needs _lock."""
        g, self.game = self.game, None
        if isinstance(g, games.Rps) and g.rounds:
            verdict = "You won" if g.you > g.me else "I won" if g.me > g.you else "A draw"
            return games.Look("happy", f"{verdict} {g.you}-{g.me}", f"Good game! {verdict}, {g.you} to {g.me}.")
        if isinstance(g, games.Reaction) and g.best_ms is not None:
            return games.Look("happy", f"Best: {g.best_ms} ms", f"Good game! Your best is {g.best_ms} milliseconds.")
        return games.Look("neutral", "Game over", "Okay, no more games." if why == "stopped" else "")

    def _check_game(self):
        g = self.game
        if g is None:
            return
        now = time.monotonic()
        if now - g.played_at > games.OVER_AFTER_S:
            with self._lock:
                look = self._end_game("left")
            self._game_look(look)
            return
        look = g.tick(now)
        if look:
            self._game_look(look)
            if look.say:
                self.say(look.say)

    # ----- timers -----

    def _timer_command(self, text: str) -> fusion.Decision:
        action, seconds, kind = timers.parse(text) or ("how_long", 0, "timer")
        if action == "set":
            return self.set_timer(seconds, kind)
        t = self.timer
        if action == "how_long":
            return fusion.timer_decision("how_long", kind, "", "", self.cfg)
        if t is None:
            return fusion.timer_decision("none", kind, "", "", self.cfg)
        if action == "cancel":
            self.set_timer(0)
            return fusion.timer_decision("cancelled", t.kind, "", "", self.cfg)
        return fusion.timer_decision("left", t.kind, timers.spoken(t.left()),
                                     timers.short(t.left()), self.cfg)

    def set_timer(self, seconds: int, kind: str = "timer") -> fusion.Decision | None:
        """Starts a timer (replacing the old one); 0 seconds ends it."""
        with self._lock:
            self._keep_focus(self.timer)
            self.timer = timers.Timer(kind, seconds, time.time() + seconds) if seconds else None
            self._dozed = False
            self.db.save_timer(self.timer.as_dict() if self.timer else None)
            self._publish()
        if not seconds:
            return None
        d = fusion.timer_decision("set", kind, timers.spoken(seconds), timers.short(seconds), self.cfg)
        d.say = self.lines.pick(d.rule, d.say, time=timers.spoken(seconds))
        return d

    def _keep_focus(self, t: timers.Timer | None):
        """A focus session that ends, finished or not, goes into the focus record."""
        if t is None or t.kind != "focus":
            return
        now = time.time()
        started, ended = t.ends_at - t.total_s, min(now, t.ends_at)
        focused = round(ended - started)
        if focused >= MIN_FOCUS_S:
            self.db.add_focus(started, ended, t.total_s, focused, finished=now >= t.ends_at)

    def focus(self) -> dict:
        """Minutes of focus today, this week (the last 7 days) and on each of those days."""
        days = self.db.focus_days(7)
        return {"today_s": days[-1]["seconds"], "week_s": sum(d["seconds"] for d in days), "days": days}

    def _check_doze(self):
        """Deep into a long focus session he nods off for a moment, once, without a sound."""
        t = self.timer
        if t is None or t.kind != "focus" or self._dozed or t.total_s < DOZE_AFTER_S:
            return
        if t.left() > t.total_s * (1 - DOZE_AT):
            return
        with self._lock:
            if self.companion.current().layer > Layer.REST or self.speech or self._thinking:
                return
            self._dozed = True
            nod = fusion.Decision(face="sleepy", text=self._rest_look().text, buzz="none",
                                  rule="focus_doze", reason="a long focus session")
            self.companion.claim(Layer.IDLE, nod, DOZE_S)
            self._log_own(nod)

    def start_timer(self, seconds: int, kind: str, source: str) -> dict:
        t0 = time.monotonic()
        return self._react(self.set_timer(seconds, kind), f"{kind} for {timers.spoken(seconds)}",
                           source, t0, "timer", 1.0, None)

    def _check_timer(self):
        t = self.timer
        if t is None or t.left() > 0:
            return
        late = time.time() - t.ends_at
        self.set_timer(0)
        d = fusion.timer_decision("done", t.kind, "", "", self.cfg)
        if late > 60:       # Dost was closed when it ended
            d.reason += f", {timers.spoken(int(late))} ago"
        if t.kind == "focus":
            f = self.focus()
            today, week = round(f["today_s"] / 60), round(f["week_s"] / 60)
            d.say = self.lines.pick(d.rule, d.say, today=focus_words(today), week=focus_words(week))
            d.reason += f"; {today} minutes of focus today, {week} this week"
            self._own_words(d, 12, picked=True)
            return
        self._own_words(d, 12)

    # ----- what Dost does on his own -----

    def _log_own(self, d: fusion.Decision):
        self.db.insert_interaction(source="idle", rule=d.rule, face=fusion.in_mode(d.face, self.mode))
        log.info("%s: %s", d.rule, d.reason)

    def _own_words(self, d: fusion.Decision, seconds: float, aloud: bool = True, picked: bool = False):
        """Something Dost says without being asked. picked: d.say is already the line to say."""
        if not picked:
            self._line(d)
        with self._lock:
            self.companion.claim(Layer.ANSWER, d, seconds)
            self.idle.busy()
            self._show(force=True)
            self._log_own(d)
            self._publish()
        if aloud:
            self.say(d.say, STYLES.get(d.rule, "notice"))

    def mood_now(self) -> str:
        """The mood of the day (app/mood.py), or calm when it is switched off."""
        return self.mood.name if self.cfg.get("mood", {}).get("enabled", True) else "calm"

    def _line(self, d: fusion.Decision):
        """One of the ways to say it, with your name where there is a line for that, and in
        the mood of the day where there is a line for that."""
        name = self.memory.name
        if d.say:
            d.say = self.lines.pick(d.rule, d.say, mood=self.mood_now(),
                                    **({"name": name} if name and d.rule in NAMED else {}))
        if name and d.rule == "greeting" and d.text == "Hi!" and len(name) <= 12:
            d.text = f"Hi {name}!"

    # ----- what you told Dost about you -----

    def _memory_command(self, text: str) -> fusion.Decision:
        said = memory.parse(text)
        m = self.memory
        off = fusion._led(self.cfg, "off")

        def d(face, text_, say, rule, reason):
            return fusion.face_light(fusion.Decision(face=face, text=text_[:40], say=say, led=off,
                                                     rule=rule, reason=reason), self.cfg)

        def when(day: dt.date) -> str:
            words = day.strftime("%d %B").lstrip("0")
            return words if day.year == dt.date.today().year or (day - dt.date.today()).days < 300 \
                else f"{words} {day.year}"

        if said is None:
            return d("confused", "Say that again?", "Can you say that again?", "low_confidence", "not about you")
        if said.kind == "remember":
            key, value = said.key, said.value
            if key == "name":
                m.remember(key, value)
                return d("happy", f"Hi {value}!", f"Nice to meet you, {value}. I'll remember that.",
                         "remember_name", f"your name is {value}")
            if key == "birthday":
                m.remember(key, value)
                b = m.birthday()
                left = memory.days_until(b)
                extra = " That's today! Happy birthday!" if left == 0 else \
                    f" That's {memory.in_days(left)}!" if left <= memory.SHOW_BIRTHDAY_DAYS else ""
                return d("love" if left == 0 else "happy", f"Birthday {b.strftime('%d %b').lstrip('0')}",
                         f"Your birthday is on {when(b)}. I'll remember.{extra}", "remember", "your birthday")
            if key == "like":
                m.remember(key, value)
                return d("happy", f"You like {value}", f"Noted. You like {value}.", "remember", f"you like {value}")
            m.remember(key, value)
            what = memory.label(key)
            return d("happy", value, f"{what[0].upper()}{what[1:]} is {value}. Got it." if key not in ("city", "from")
                     else f"You {'live in' if key == 'city' else 'are from'} {value}. Got it.", "remember", what)
        if said.kind == "event":
            e = m.add_event(said.value, said.day, said.yearly)
            day = dt.date.fromisoformat(e["day"])
            left = memory.days_until(day)
            name = e["label"][0].upper() + e["label"][1:]
            return d("happy", f"{name} {memory.in_days(left)}",
                     f"Okay, your {e['label']} is on {when(day)}. That's {memory.in_days(left)}. I'll count down.",
                     "countdown_set", f"counting down to {e['label']} on {day}")
        if said.kind == "recall":
            if said.key == "likes":
                likes = m.likes
                return d("happy", ", ".join(likes[-3:]), f"You like {memory._and(likes[-6:])}.", "recall", "what you like") \
                    if likes else d("curious", "Not yet", "You haven't told me what you like yet. Say: I like, and what it is.",
                                    "recall_unknown", "nothing liked yet")
            if said.key == "birthday":
                b = m.birthday()
                if b:
                    left = memory.days_until(b)
                    return d("love" if left == 0 else "happy", f"Birthday {memory.in_days(left)}",
                             "It's today! Happy birthday!" if left == 0 else
                             f"Your birthday is on {when(b)}. That's {memory.in_days(left)}.", "recall", "your birthday")
            elif said.key in m.facts:
                v, what = m.facts[said.key], memory.label(said.key)
                say = f"Your name is {v}." if said.key == "name" else \
                    f"You {'live in' if said.key == 'city' else 'are from'} {v}." if said.key in ("city", "from") else \
                    f"{what[0].upper()}{what[1:]} is {v}."
                return d("happy", v, say, "recall", what)
            what = memory.label(said.key)
            return d("curious", "You haven't told me", f"You haven't told me {what} yet.", "recall_unknown",
                     f"{what} is not known")
        if said.kind == "recall_event":
            e = m.find_event(said.key)
            if e:
                day = m.next_day(e)
                left = memory.days_until(day)
                name = e["label"][0].upper() + e["label"][1:]
                if left < 0:
                    return d("neutral", f"{name} is over", f"Your {e['label']} was on {when(day)}.", "recall", "a past date")
                return d("happy", f"{name} {memory.in_days(left)}",
                         f"Your {e['label']} is {memory.in_days(left)}, on {when(day)}.", "recall", f"counting down to {e['label']}")
            return d("curious", "When is that?", f"I don't know when your {said.key} is. Say: my {said.key} is on, "
                     "and the date.", "recall_unknown", f"no date for {said.key}")
        if said.kind == "about_me":
            words = m.summary()
            if not words:
                return d("curious", "Tell me!", "You haven't told me anything about you yet. Try: my name is, "
                         "and your name.", "recall_unknown", "nothing known yet")
            return d("happy", "About you", words, "recall", "everything you told me")
        if said.kind == "forget_all":
            m.forget_all()
            return d("sad", "Forgotten", "Okay. I've forgotten everything you told me about you.", "forget",
                     "you asked me to forget everything")
        if said.kind == "forget":
            what = f"your {said.key[6:]}" if said.key.startswith("event:") else memory.label(said.key)
            found = m.forget(said.key)
            return d("neutral", "Forgotten" if found else "Didn't know",
                     f"Okay, I've forgotten {what}." if found else f"I didn't know {what} anyway.", "forget", f"forget {what}")
        return d("confused", "Say that again?", "Can you say that again?", "low_confidence", "not about you")

    def _check_days(self):
        """On your birthday, and on the day before and the day of a date you count down to,
        Dost says so once, when you are at the laptop and it isn't quiet hours."""
        now = time.monotonic()
        if now - self._days_checked < 30:
            return
        self._days_checked = now
        p = self.cfg["presence"]
        idle_s = self.presence.idle()
        if idle_s is None or idle_s > 60 or presence.in_quiet_hours(dt.datetime.now().hour, p["quiet_from"], p["quiet_to"]):
            return
        with self._lock:
            if self.companion.current().layer > Layer.MUSIC or self.speech:
                return
        today = dt.date.today().isoformat()
        said = json.loads(self.memory.facts.get("_said", "{}"))
        if said.get("day") != today:
            said = {"day": today, "done": []}
        for u in self.memory.upcoming():
            key = f"{u['kind']}:{u['id']}:{u['days']}"
            if u["days"] > 1 or key in said["done"] or (u["kind"] == "birthday" and u["days"] != 0):
                continue
            label_ = u["label"][0].upper() + u["label"][1:]
            if u["kind"] == "birthday":
                d = fusion.Decision(face="love", text="Happy birthday!", buzz="alert", led=[200, 40, 90],
                                    say="Happy birthday! I hope today is a great one.", rule="happy_birthday",
                                    reason="it's your birthday")
            elif u["days"] == 0:
                d = fusion.Decision(face="happy", text=f"{label_} today!", buzz="short",
                                    led=fusion._led(self.cfg, "green"), say=f"Today's the day: your {u['label']}. Good luck!",
                                    rule="countdown_today", reason=f"your {u['label']} is today")
            else:
                d = fusion.Decision(face="curious", text=f"{label_} tomorrow", buzz="short", led=fusion._led(self.cfg, "off"),
                                    say=f"Don't forget: your {u['label']} is tomorrow.", rule="countdown_tomorrow",
                                    reason=f"your {u['label']} is tomorrow")
            said["done"].append(key)
            self.memory.remember("_said", json.dumps(said))
            self._own_words(d, 8)
            return

    def _claim_music(self):
        """The music claim follows what Spotify plays. Needs _lock."""
        c = self.companion.get(Layer.MUSIC)
        if not self.music_playing or self.mode == "saathi":
            self.companion.release(Layer.MUSIC)
        elif c is None or c.look.text != (self.music_track or ""):
            self.companion.claim(Layer.MUSIC, fusion.music_playing(self.music_track, self.cfg))

    def _check_music(self):
        """Asks Spotify what's playing every few seconds."""
        sp = self.cfg["spotify"]
        now = time.monotonic()
        every = sp["check_s"] if self.music_playing else sp["check_idle_s"]
        if now - self._music_checked < every:
            return
        self._music_checked = now
        if not self.spotify.connected:
            if self.music_info:
                with self._lock:
                    self.music_info, self.music_playing, self.music_track = {}, False, None
            self._problem("spotify", None)
            return
        st = self.spotify.status(max_age=sp["check_s"] - 0.5)
        self._problem("spotify", st["error"])
        if st["error"]:
            return
        with self._lock:
            if self._music_checked != now:
                return          # a command changed the music while we asked
            self.music_playing, self.music_track = st["playing"], st["track"]
            self.music_info = {k: st.get(k) for k in ("artist", "image", "device", "uri",
                                                      "progress_ms", "duration_ms")}
            self.music_info["at"] = time.time()
            self._claim_music()
            self._update()

    def _check_light(self):
        """Dark for a few seconds: asleep. Bright again for a few seconds: "I AM AWAKE!"."""
        rest = self.cfg["idle"]
        now = time.monotonic()
        dark = self._dark
        if dark is None or now - self._dark_since < rest["light_change_s"]:
            return          # a flicker of shade isn't a dark room
        with self._lock:
            sleeping = self.companion.get(Layer.SLEEP) is not None
            if dark != self._dark_seen:
                first, self._dark_seen = self._dark_seen is None, dark
                if not first:
                    self.idle.light_changed()
                if dark and not sleeping:
                    self._fall_asleep()
                elif not dark and sleeping:
                    was_asleep = self.asleep
                    self.companion.release(Layer.SLEEP)
                    if was_asleep:
                        d = fusion.light_wake(self.link.last_reading, self.cfg)
                        self.companion.claim(Layer.WAKE, d, rest["awake_text_s"])
                        self._log_own(d)
            elif dark and not sleeping and now - self.last_command_at >= rest["sleep_after_s"]:
                self._fall_asleep()     # woken by hand in the dark, and nothing happened since

    def _fall_asleep(self):
        d = fusion.light_sleep(self.link.last_reading, self.cfg)
        self.companion.claim(Layer.SLEEP, d)
        self._log_own(d)

    def _check_idle(self):
        """Now and then, when nothing at all is going on, a small moment."""
        with self._lock:
            layer = self.companion.current().layer
            if layer > Layer.IDLE or self.speech or self._thinking:
                self.idle.busy()
                return
            if layer == Layer.IDLE or (self.timer and self.timer.kind == "focus"):
                return
            if self.mode == "saathi":         # always busy with something
                sc = self.cfg["saathi"]
                moment = self.idle.next_saathi((sc["moment_min_s"], sc["moment_max_s"]),
                                               self.cfg["led"]["saathi"])
                if moment:
                    self.companion.claim(Layer.IDLE, *moment)
                return
            if not self.cfg["idle"]["moments"]:
                return
            self.idle.liveliness = self.cfg["idle"]["liveliness"]
            self.idle.mood = self.mood_now()
            moment = self.idle.next()
            if moment:
                self.companion.claim(Layer.IDLE, *moment)

    def _check_presence(self):
        p = self.cfg["presence"]
        self.presence.away_min = p["away_min"]
        away = self.presence.came_back()
        if away is None or not p["welcome"] or self.sim or \
                self.companion.current().layer > Layer.SLEEP:
            return
        quiet = presence.in_quiet_hours(dt.datetime.now().hour, p["quiet_from"], p["quiet_to"])
        self._own_words(fusion.welcome_back(away, self.cfg), 5, aloud=not quiet)

    def _check_wellbeing(self):
        """A stretch, water, or bed, when it's time (app/wellbeing.py)."""
        with self._lock:
            if self.companion.current().layer > Layer.MUSIC or self.speech or self._thinking:
                return
            focusing = bool(self.timer and self.timer.kind == "focus")
        clock = dt.datetime.now()
        n = self.wellbeing.step(self.presence.idle(), time.monotonic(), clock, self.cfg["wellbeing"],
                                self._dark, focusing)
        if n is None:
            return
        p = self.cfg["presence"]
        quiet = presence.in_quiet_hours(clock.hour, p["quiet_from"], p["quiet_to"])
        d = fusion.nudge(n.kind, clock, self.cfg)
        if n.minutes:
            d.say = self.lines.pick(d.rule, d.say, time=wellbeing.spoken_minutes(n.minutes))
            d.reason += f" after {n.minutes} minutes at the laptop"
        else:
            d.say = self.lines.pick(d.rule, d.say)
        d.say = d.say[:1].upper() + d.say[1:]
        self._own_words(d, 12 if n.kind == "move" else 8, aloud=not quiet, picked=True)

    def _rest_look(self) -> fusion.Decision:
        text = ""
        if self.timer and self.timer.left():
            left = timers.short(self.timer.left())
            text = f"Focus {left}" if self.timer.kind == "focus" else left
        if self.mode == "saathi":
            return fusion.saathi_rest(self.cfg, text)
        return fusion.rest_look(self.cfg, text)

    def _tick(self):
        now = time.monotonic()
        with self._lock:
            if self._sync_at is not None and now >= self._sync_at:
                self._sync_at = self._shown = None
            if self.voice.busy:
                self.companion.keep(Layer.ANSWER, self.cfg["idle"]["after_speech_s"])
            if self._talk and self.speech:
                self._send_talk()
            for c in self.companion.tick():
                if c.layer == Layer.JOKE:
                    self.pending_joke = None
                elif c.layer == Layer.LISTENING and self._dost_records:
                    self._dost_records = False
                    self._problem("microphone", "I listened, but the recording never arrived.")
            self._claim_music()
            look = self._rest_look()
            if look != self.companion.get(Layer.REST).look:
                self.companion.claim(Layer.REST, look)
        self._check_light()
        self._check_transform()
        self._check_pages()
        self._check_idle()
        self._check_game()
        self._check_timer()
        self._check_doze()
        self._check_days()
        with self._lock:
            if self._sync_at is None:
                self._show()
            self._publish()

    def _tick_loop(self):
        last_presence = 0.0
        while not self._stop.wait(0.1):
            try:
                self._tick()
                if time.monotonic() - last_presence >= 1:
                    last_presence = time.monotonic()
                    self._check_presence()
                    self._check_wellbeing()
            except Exception:  # noqa: BLE001 - never stop the loop
                log.exception("tick failed")

    def _wants_beat(self) -> str:
        """Listening for the beat only while a song plays, and not while he talks."""
        if not (self.cfg["dance"]["to_the_beat"] and self.music_playing) or self._stop.is_set():
            return "off"
        return "pause" if self.voice.busy else "listen"

    def _music_loop(self):
        """On its own thread: Spotify and the weather can take seconds to answer."""
        while not self._stop.wait(0.25):
            try:
                self._check_music()
                self._watch_weather()
            except Exception:  # noqa: BLE001
                log.exception("music or weather check failed")

    def _watch_weather(self):
        """Every few minutes. When rain, snow or a storm starts, Dost says so."""
        now = time.monotonic()
        if now - self._outside_at < self.cfg["weather"]["watch_min"] * 60:
            return
        self._outside_at = now
        try:
            w = {**weather.get_weather(), "place": weather.PLACE}
        except Exception as e:  # noqa: BLE001 - no internet: try again next time
            log.info("weather not checked: %s", e)
            return
        was, self.outside = self.outside, w
        self._publish()
        if was is None or wet(was["code"]) or not wet(w["code"]) or w.get("cached"):
            return
        p = self.cfg["presence"]
        idle_s = self.presence.idle()
        quiet = presence.in_quiet_hours(dt.datetime.now().hour, p["quiet_from"], p["quiet_to"])
        with self._lock:
            busy = self.companion.current().layer > Layer.MUSIC or self.speech
        if not busy:
            self._own_words(fusion.weather_turned(w, self.cfg), 8,
                            aloud=not quiet and idle_s is not None and idle_s < 300)

    # ----- settings -----

    def change_settings(self, changes: dict) -> dict:
        """Raises ValueError with a sentence for the user."""
        with self._lock:
            self.settings.update(changes)
            weather.configure(self.cfg["weather"])
            self.voice.configure()
            if not self.cfg["speak"]["enabled"]:
                self.hush()
            if any(k.startswith("room.") for k in changes):
                self._dark = None       # look at the room with fresh eyes
            self._publish()
        self.hub.publish("settings", self.settings.all())
        return self.settings.all()

    # ----- state -----

    @property
    def activity(self) -> str:
        if self.companion.get(Layer.LISTENING):
            return "listening"
        if self._thinking:
            return "thinking"
        return "speaking" if self.speech else "idle"

    def state(self) -> dict:
        with self._lock:
            c = self.companion.current()
            d = c.look
            activity = self.activity
            return {
                # since the first version; the Streamlit dashboard reads these
                "connected": self.link.connected,
                "reading": self.link.last_reading,
                "face": fusion.in_mode(d.face, self.mode),
                "text": d.text,
                "led": d.led,
                "servo": d.servo,
                "buzz": d.buzz,
                "rule": d.rule,
                "reason": d.reason,
                "asleep": self.asleep,
                "joke_waiting": self._joke_waiting(),
                "music_playing": self.music_playing,
                "music_track": self.music_track,
                # since V3
                "activity": activity,
                "layer": c.layer.name.lower(),
                "listen_until": (self._listen_until or None) if activity == "listening" else None,
                "speech": self.speech,
                "music": {"playing": self.music_playing, "track": self.music_track,
                          "artist": None, "image": None, "device": None, "uri": None,
                          "progress_ms": None, "duration_ms": None, "at": None, **self.music_info,
                          "connected": self.spotify.connected, "configured": self.spotify.configured,
                          "account": self.spotify.data.get("account")},
                "timer": self.timer.as_dict() if self.timer else None,
                "device": {"connected": self.link.connected, "simulator": self.sim is not None,
                           "port": self.link.port_name, "firmware": self.link.firmware,
                           "proto": self.link.proto, "last_ack_ms": self.link.last_ack_ms,
                           "last_touch": self.last_touch},
                "sensors": {**self.link.sensors(), "dark": self._dark},
                "problems": [{"code": k, "message": v} for k, v in sorted(self.problems.items())],
                "voice_on": self.cfg["speak"]["enabled"],
                "soon": self.memory.soon(),
                "outside": self.outside,
                "game": self.game.as_dict() if self.game else None,
                "beat": self.beat.beat if self.music_playing and self.mode == "dost" else None,
                "mode": self.mode,
                "mood": self.mood_now(),
            }
