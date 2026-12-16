"""Decision rules (plan section 9.2).

Combine what the AI understood with the room readings. Rules are checked from top
to bottom and the first match wins. All numbers come from config.yaml.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from app.math_solver import ERROR_TEXT as MATH_ERROR


@dataclass
class Decision:
    face: str
    text: str = ""
    servo: str | None = None
    buzz: str = "none"
    led: list[int] | None = None
    rule: str = ""
    reason: str = ""     # why, for the dashboard
    say: str = ""        # what the laptop reads aloud

    def to_message(self) -> dict:
        """React message for Dost (without id; the link adds it)."""
        msg = {"face": self.face, "text": self.text, "buzz": self.buzz}
        if self.servo is not None:
            msg["servo"] = self.servo
        if self.led is not None:
            msg["led"] = list(self.led)
        return msg

    def as_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Room helpers
# ---------------------------------------------------------------------------

def _get(reading: dict | None, key: str):
    return None if not reading else reading.get(key)


def is_hot(reading, cfg) -> bool:
    t = _get(reading, "temp")
    return t is not None and t > cfg["room"]["hot_c"]


def is_humid(reading, cfg) -> bool:
    h = _get(reading, "hum")
    return h is not None and h > cfg["room"]["humid_pct"]


def is_dark(reading, cfg) -> bool:
    light = _get(reading, "light")
    return light is not None and light < cfg["room"]["dark_light"]


def _led(cfg, name: str) -> list[int]:
    return list(cfg["led"][name])


# ---------------------------------------------------------------------------
# Weather helpers
# ---------------------------------------------------------------------------

def weather_face(weather: dict, cfg) -> str:
    """Face that matches the weather outside (WMO weather codes)."""
    temp = weather.get("temp")
    if temp is not None and temp > cfg["room"]["hot_c"]:
        return "hot"
    code = weather.get("code")
    if code is None:
        return "neutral"
    if code <= 1:
        return "happy"       # clear, mainly clear
    if code <= 48:
        return "neutral"     # cloudy, fog
    return "sad"             # drizzle, rain, snow, storms


def _weather_words(weather: dict, reading, cfg) -> tuple[str, str]:
    """-> (screen text, spoken sentence)"""
    desc = weather.get("desc") or "Weather"
    out = weather.get("temp")
    text = f"{desc} {out:.0f}°C" if out is not None else desc
    say = f"It's {desc.lower()}"
    if out is not None:
        say += f" and {out:.0f} degrees outside"
    say += "."

    inside = _get(reading, "temp")
    if inside is not None and out is not None:
        diff = inside - out
        if abs(diff) > cfg["weather"]["inside_outside_diff_c"]:
            which = "warmer" if diff > 0 else "colder"
            say += f" It's {abs(diff):.0f}° {which} inside."
    if weather.get("cached"):
        say += f" This is from {weather.get('age_min', 0):.0f} minutes ago."
    return text, say


def _spoken_math(answer: str) -> str:
    for sym, word in ((" x ", " times "), (" / ", " divided by "),
                      (" + ", " plus "), (" - ", " minus "), (" = ", " is ")):
        answer = answer.replace(sym, word)
    return answer


# ---------------------------------------------------------------------------
# The rules
# ---------------------------------------------------------------------------

def face_light(d: Decision, cfg: dict) -> Decision:
    """Some faces always come with their own light (config: face_led), e.g. happy is
    green and angry is red."""
    colour = (cfg.get("face_led") or {}).get(d.face)
    if colour:
        d.led = _led(cfg, colour)
    return d


def decide(command: str, confidence: float, answer, reading: dict | None,
           cfg: dict, weather: dict | None = None, joke: dict | None = None,
           music: dict | None = None) -> Decision:
    """command/confidence/answer from intent.understand(), reading from Dost,
    weather from weather.get_weather() (only needed for "weather"), joke from the
    joke book (only for "joke"), music from Spotify.handle() (only for "music")."""
    return face_light(_rules(command, confidence, answer, reading, cfg, weather, joke, music), cfg)


def _rules(command, confidence, answer, reading, cfg, weather, joke, music) -> Decision:
    off = _led(cfg, "off")

    # 1. Confidence too low (or not a command Dost knows)
    if confidence < cfg["intent"]["confidence_min"] or command == "unknown":
        return Decision(
            face="confused", buzz="double", led=off,
            text="Say that again?", say="Can you say that again?",
            rule="low_confidence",
            reason="not a command Dost knows" if command == "unknown" else
                   f"{command} at confidence {confidence:.2f} "
                   f"(need {cfg['intent']['confidence_min']})",
        )

    # 2. Math, right answer / 3. Math, error
    if command == "math":
        if answer and answer != MATH_ERROR:
            return Decision(face="happy", buzz="short", servo="nod", led=off,
                            text=answer, say=_spoken_math(answer),
                            rule="math_ok", reason="math solved")
        return Decision(face="confused", buzz="double", led=off,
                        text=MATH_ERROR, say="Sorry, I can't do that.",
                        rule="math_error", reason="the sum could not be worked out")

    # Jokes: the question fills the screen until you answer
    if command == "joke":
        if not joke:
            return Decision(face="confused", buzz="double", led=off, text="No jokes",
                            say="I don't know any jokes yet.", rule="joke_none",
                            reason="the joke list is empty")
        return joke_question(joke, cfg)

    # Music on Spotify
    if command == "music":
        return music_decision(music, cfg)

    # 4. Weather (the room-above-28 case is more specific, so it is checked first)
    if command == "weather":
        if not weather:
            return Decision(face="confused", buzz="double", led=off,
                            text="No weather", say="Sorry, I can't get the weather.",
                            rule="weather_unavailable", reason="no weather data")
        text, say = _weather_words(weather, reading, cfg)
        if is_hot(reading, cfg):
            return Decision(face="hot", led=_led(cfg, "red"), text=text, say=say,
                            rule="weather_room_hot",
                            reason=f"room is {reading['temp']}°C, above {cfg['room']['hot_c']}°C")
        face = weather_face(weather, cfg)
        return Decision(face=face, led=off, text=text, say=say, rule="weather",
                        reason=f"outside is {weather.get('desc')} (code {weather.get('code')}) -> {face}")

    # 5. Emotion ("be sad"): hot room makes it hot, dark room makes it sleepy
    if command == "emotion":
        asked = answer or "neutral"
        if is_hot(reading, cfg):
            return Decision(face="hot", led=off, text="Too hot!",
                            say=f"It's too hot in here to be {asked}.",
                            rule="emotion_hot",
                            reason=f"room is {reading['temp']}°C, above {cfg['room']['hot_c']}°C, "
                                   f"so hot instead of {asked}")
        if is_dark(reading, cfg):
            return Decision(face="sleepy", led=off, text="So dark...",
                            say=f"It's too dark to be {asked}. I'm sleepy.",
                            rule="emotion_dark",
                            reason=f"room is dark (light {reading['light']} < "
                                   f"{cfg['room']['dark_light']}), so sleepy instead of {asked}")
        return Decision(face=asked, led=off, text="", say=f"Okay, I'm {asked}.",
                        rule="emotion", reason=f"asked to be {asked}")

    # 6. Room status
    if command == "room_status":
        temp, hum, light = (_get(reading, k) for k in ("temp", "hum", "light"))
        if temp is None or hum is None:
            return Decision(face="confused", buzz="double", led=off,
                            text="No readings yet", say="I don't have any room readings yet.",
                            rule="room_no_data", reason="no sensor readings")
        bright = "dark" if is_dark(reading, cfg) else "bright"
        text = f"{temp:.1f}°C {hum:.0f}% {bright}"
        say = f"It's {temp:.1f} degrees with {hum:.0f} percent humidity, and the room is {bright}."
        if is_hot(reading, cfg):
            return Decision(face="hot", led=_led(cfg, "red"), text=text, say=say,
                            rule="room_hot", reason=f"{temp}°C is above {cfg['room']['hot_c']}°C")
        if is_humid(reading, cfg):
            return Decision(face="neutral", led=_led(cfg, "orange"), text=text, say=say,
                            rule="room_humid", reason=f"{hum}% is above {cfg['room']['humid_pct']}%")
        return Decision(face="happy", led=_led(cfg, "green"), text=text, say=say,
                        rule="room_comfy", reason="temperature and humidity are comfy")

    # 7. Greeting, dark room / 8. Greeting, normal room
    if command == "greeting":
        if is_dark(reading, cfg):
            return Decision(face="sleepy", led=_led(cfg, "dim"), buzz="none",
                            text="Hi :)", say="Hi. It's a bit dark in here.",
                            rule="greeting_dark",
                            reason=f"room is dark (light {reading['light']} < {cfg['room']['dark_light']})")
        return Decision(face="happy", servo="nod", buzz="short", led=off,
                        text="Hi!", say="Hi! Nice to see you.",
                        rule="greeting", reason="normal room")

    return Decision(face="neutral", led=off, rule="default", reason=f"no rule for {command}")


# ---------------------------------------------------------------------------
# Jokes and music
# ---------------------------------------------------------------------------

def joke_question(joke: dict, cfg: dict) -> Decision:
    """The question on its own, full screen. Dost waits for "what?" or "why?"."""
    return Decision(face="joke", text=joke["q"], buzz="short", led=_led(cfg, "fun"),
                    say=joke["q"], rule="joke",
                    reason="telling a joke: say \"what?\", \"why?\" or \"I don't know\" for the answer")


def joke_answer(joke: dict, cfg: dict) -> Decision:
    """The punchline under a laughing face."""
    return Decision(face="laugh", text=joke["a"], buzz="double", led=_led(cfg, "fun"),
                    say=joke["a"], rule="joke_answer",
                    reason=f"the answer to: {joke['q']}")


def rest(dark: bool, music_track: str | None, music_on: bool, cfg: dict) -> Decision:
    """Dost's resting face, shown a few seconds after an answer: the music face while a
    song plays, sleepy in a dark room, otherwise a smile."""
    if music_on:
        return music_playing(music_track, cfg)
    if dark:
        return Decision(face="sleepy", led=_led(cfg, "off"), text=NAP_TEXT, buzz="none",
                        rule="rest_asleep", reason="answer shown; the room is dark")
    return face_light(Decision(face="happy", led=_led(cfg, "off"), text="", buzz="none",
                               rule="rest_awake", reason="answer shown; back to normal"), cfg)


MUSIC_PROBLEMS = {    # Spotify error code -> short text for the screen
    "not_setup": "Spotify not set up",
    "not_connected": "Spotify not set up",
    "no_device": "Open Spotify first",
    "premium": "Needs Premium",
    "not_found": "Song not found",
    "network": "No internet",
}


def music_decision(music: dict | None, cfg: dict) -> Decision:
    """What Dost shows after a music command was sent to Spotify."""
    if not music or not music.get("ok"):
        code = (music or {}).get("code") or "not_connected"
        message = (music or {}).get("message") or \
            "Spotify isn't connected. Connect it in the dashboard's Settings."
        return Decision(face="confused", buzz="double", led=_led(cfg, "off"),
                        text=MUSIC_PROBLEMS.get(code, "Spotify error"), say=message,
                        rule=f"music_{code}", reason=message)
    action = music["action"]
    if action == "pause":
        return Decision(face="neutral", text="Paused", led=_led(cfg, "off"), say="Paused.",
                        rule="music_pause", reason="music paused on Spotify")
    if action == "next":
        return Decision(face="music", text="Next song", led=_led(cfg, "music"),
                        say="Next song.", rule="music_next", reason="skipped to the next song")
    if music.get("track"):
        by = f" by {music['artist']}" if music.get("artist") else ""
        return Decision(face="music", text=music["track"], led=_led(cfg, "music"),
                        say=f"Playing {music['track']}{by}.", rule="music_play",
                        reason=f"playing {music['track']}{by} on Spotify")
    return Decision(face="music", text="Playing", led=_led(cfg, "music"), say="Okay, playing.",
                    rule="music_resume", reason="music resumed on Spotify")


def music_playing(track: str | None, cfg: dict) -> Decision:
    """Spotify is playing: the music face comes back after other answers."""
    return Decision(face="music", text=track or "", led=_led(cfg, "music"),
                    rule="music_playing", reason=f"Spotify is playing {track or 'music'}")


def music_stopped(cfg: dict) -> Decision:
    return Decision(face="neutral", text="", led=_led(cfg, "off"), rule="music_stopped",
                    reason="the music stopped")


def nothing_heard(cfg: dict) -> Decision:
    """The voice clip was almost silent."""
    return Decision(face="confused", buzz="double", led=_led(cfg, "off"),
                    text="Didn't hear anything", say="I didn't hear anything",
                    rule="nothing_heard", reason="the voice clip was almost silent")


NAP_TEXT = "gonna take a nap..."
AWAKE_TEXT = "I AM AWAKE!"


def light_sleep(reading: dict | None, cfg: dict) -> Decision:
    """The room went dark and stayed dark: falls asleep."""
    return Decision(face="sleepy", led=_led(cfg, "off"), text=NAP_TEXT, buzz="none",
                    rule="light_asleep",
                    reason=f"room dark for {cfg['idle']['light_change_s']} s "
                           f"(light {_get(reading, 'light')} < {cfg['room']['dark_light']})")


def light_wake(reading: dict | None, cfg: dict) -> Decision:
    """Asleep and the light came back: wakes up."""
    return face_light(Decision(face="happy", led=_led(cfg, "off"), text=AWAKE_TEXT, buzz="none",
                    rule="light_awake",
                    reason=f"room bright for {cfg['idle']['light_change_s']} s "
                           f"(light {_get(reading, 'light')} >= {cfg['room']['dark_light']})"), cfg)


def awake_done(cfg: dict) -> Decision:
    """A few seconds after waking up: the text goes away."""
    return face_light(Decision(face="happy", led=_led(cfg, "off"), text="", buzz="none",
                    rule="awake", reason="awake"), cfg)


def idle_decision(seconds_since_command: float, reading: dict | None, cfg: dict) -> Decision | None:
    """No command for 2 min in a dark room: falls asleep (sleepy face, light off)."""
    if seconds_since_command >= cfg["idle"]["sleep_after_s"] and is_dark(reading, cfg):
        return Decision(face="sleepy", led=_led(cfg, "off"), text=NAP_TEXT, buzz="none",
                        rule="idle_asleep",
                        reason=f"no command for {cfg['idle']['sleep_after_s']} s and the room is dark")
    return None
