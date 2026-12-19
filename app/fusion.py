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
    """The program keeps its own idea of dark or bright, which doesn't flicker at the
    border, and adds it to the reading. Without it, the plain threshold decides."""
    known = _get(reading, "dark")
    if known is not None:
        return known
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
        if light is not None and temp is None and hum is None:
            bright = "dark" if is_dark(reading, cfg) else "bright"
            return Decision(face="confused", buzz="double", led=off,
                            text=f"Only light: {bright}",
                            say=f"My thermometer isn't working, so I can't feel the temperature. "
                                f"But I can see that the room is {bright}.",
                            rule="room_no_temp", reason="the temperature sensor gives no valid reading")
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


def rest_look(cfg: dict, text: str = "") -> Decision:
    """When nothing is going on (config: idle.rest_face)."""
    return face_light(Decision(face=cfg["idle"].get("rest_face", "neutral"),
                               led=_led(cfg, "off"), text=text, buzz="none",
                               rule="rest_awake", reason="nothing is going on"), cfg)


MUSIC_PROBLEMS = {    # Spotify error code -> short text for the screen
    "not_setup": "Spotify not set up",
    "not_connected": "Spotify not set up",
    "no_device": "Open Spotify first",
    "premium": "Needs Premium",
    "not_found": "Song not found",
    "network": "No internet",
    "rate_limited": "Spotify needs a break",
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
    if action == "previous":
        return Decision(face="music", text="Previous song", led=_led(cfg, "music"),
                        say="Going back.", rule="music_previous",
                        reason="went back to the previous song")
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


def listening_look(mic: str) -> Decision:
    return Decision(face="listening", text="", buzz="none", rule="listening",
                    reason=f"recording from {'Dost' if mic == 'dost' else 'the laptop'}'s mic")


def thinking_look(why: str) -> Decision:
    return Decision(face="thinking", text="", buzz="none", rule="thinking", reason=why)


def petted(cfg: dict) -> Decision:
    return Decision(face="love", text="", buzz="none", led=[200, 40, 90], rule="pet",
                    reason="someone petted Dost")


def weather_turned(weather: dict, cfg: dict) -> Decision:
    """Rain, snow or a storm has just started outside."""
    code, temp = weather["code"], weather.get("temp")
    if code >= 95:
        text, say, face, kind = "Thunderstorm!", "There's a thunderstorm outside now.", "curious", "storm"
    elif 71 <= code <= 77 or code in (85, 86):
        text, say, face, kind = "Snow outside!", "It's snowing outside!", "happy", "snow"
    else:
        text, say, face, kind = "Rain outside", "It just started raining outside.", "curious", "rain"
    return Decision(face=face, text=text, say=say, buzz="short", led=_led(cfg, "off"), rule=f"{kind}_started",
                    reason=f"outside is now {weather.get('desc', '').lower()}"
                           + (f", {temp:.0f}°C" if temp is not None else ""))


def nudge(kind: str, clock, cfg: dict) -> Decision:
    """Looking after you: "move" (stretch), "water" or "sleep" (app/wellbeing.py)."""
    if kind == "sleep":
        hour = clock.strftime("%I").lstrip("0") + (" AM" if clock.hour < 12 else " PM")
        return Decision(face="sleepy", text=f"It's {hour}. Bed?", buzz="none", led=_led(cfg, "dim"),
                        say="It's very late. Sleep would do you good. Bed?", rule="sleep_nudge",
                        reason="deep in the night, the light on and you still at the laptop")
    if kind == "water":
        return Decision(face="happy", text="Water break?", buzz="short", led=_led(cfg, "off"),
                        say="How about a glass of water?", rule="water_nudge", reason="time for water")
    return Decision(face="curious", text="Stretch time!", buzz="short", led=_led(cfg, "off"),
                    say="Time to stand up and stretch. With me?", rule="move_nudge", reason="time to move")


def welcome_back(away_min: float, cfg: dict) -> Decision:
    return Decision(face="happy", text="You're back!", buzz="none", led=_led(cfg, "green"),
                    say="Oh, you're back!", rule="welcome_back",
                    reason=f"you were away for {away_min:.0f} minutes")


def timer_decision(action: str, kind: str, time_words: str, time_short: str, cfg: dict) -> Decision:
    """action: set, done, cancelled, none (nothing running), left or how_long."""
    off, name = _led(cfg, "off"), "focus session" if kind == "focus" else "timer"
    if action == "set":
        say = f"Focus time. {time_words}. I'll keep quiet." if kind == "focus" else \
            f"Okay, {time_words}. I'm counting."
        return Decision(face="happy", text=f"{'Focus' if kind == 'focus' else 'Timer'} {time_short}",
                        say=say, buzz="short", led=off, rule=f"{kind}_start",
                        reason=f"{name} for {time_words}")
    if action == "done":
        return Decision(face="happy", text="Time's up!" if kind == "timer" else "Well done!",
                        say="Time's up!" if kind == "timer" else "You did it! Focus session finished.",
                        buzz="alert", led=_led(cfg, "orange"), rule=f"{kind}_done",
                        reason=f"the {name} is over")
    if action == "cancelled":
        return Decision(face="neutral", text="Timer off", say=f"Okay, {name} cancelled.", led=off,
                        rule="timer_cancelled", reason=f"{name} cancelled")
    if action == "left":
        return Decision(face="happy", text=f"{time_short} left", say=f"{time_words} left.", led=off,
                        rule="timer_left", reason=f"{time_words} left on the {name}")
    if action == "how_long":
        return Decision(face="confused", text="How long?", say="For how long? Say, set a timer "
                        "for ten minutes.", led=off, rule="timer_how_long", reason="no time was given")
    return Decision(face="confused", text="No timer", say="No timer is running.", led=off,
                    rule="timer_none", reason="no timer is running")


# ---------------------------------------------------------------------------
# Saathi, the study personality (app/saathi.py)
# ---------------------------------------------------------------------------

MODES = ("dost", "saathi")
SAATHI_FACES = ("saathi", "saathi_read", "saathi_think", "saathi_write", "saathi_smug", "saathi_shock")
TRANSFORM_FACE = "transform"

# In Saathi mode every face is drawn with his glasses on; these have no meaning of their own
# there and become the nearest Saathi face. Faces not listed (asleep, listening...) stay.
AS_SAATHI = {"neutral": "saathi", "happy": "saathi", "confused": "saathi_think",
             "thinking": "saathi_think", "curious": "saathi_think", "smug": "saathi_smug",
             "love": "saathi_smug", "sad": "saathi_shock", "angry": "saathi_shock",
             "hot": "saathi_shock", "laugh": "saathi_smug", "joke": "saathi"}

# What Saathi won't do, as it is named in "I do deadlines, not ..."
DOST_THINGS = {"weather": "the weather", "emotion": "pulling faces", "room_status": "room readings",
               "music": "music", "joke": "jokes", "game": "games", "memory": "remembering your stuff"}
SAATHI_TOPICS = ("deadlines", "attendance", "grades", "study")
SAATHI_TOPIC_SAID = {"deadlines": "deadlines", "attendance": "attendance", "grades": "grades",
                     "study": "study plans"}


def in_mode(face: str, mode: str) -> str:
    """The face as the current personality shows it."""
    return AS_SAATHI.get(face, face) if mode == "saathi" else face


def saathi_rest(cfg: dict, text: str = "") -> Decision:
    return Decision(face="saathi", led=_led(cfg, "saathi"), text=text, buzz="none",
                    rule="rest_saathi", reason="Saathi is studying")


def saathi_answer(reply, cfg: dict) -> Decision:
    """A reply from app/saathi.py; the screen shows its first page."""
    return Decision(face=reply.face, text=reply.pages[0] if reply.pages else "", say=reply.say,
                    buzz="short", led=_led(cfg, "saathi"), rule=reply.rule, reason=reply.reason)


def saathi_page(text: str, face: str, rule: str, cfg: dict) -> Decision:
    return Decision(face=face, text=text, buzz="none", led=_led(cfg, "saathi"), rule=rule,
                    reason="the next page")


def transform_look(to: str, cfg: dict) -> Decision:
    """The transformation itself: the firmware and the interface animate it."""
    return Decision(face=TRANSFORM_FACE, text="", buzz="alert" if to == "saathi" else "double",
                    led=_led(cfg, "saathi" if to == "saathi" else "fun"), rule=f"transform_{to}",
                    reason=f"transforming into {'Saathi' if to == 'saathi' else 'Dost'}")


def transformed(to: str, cfg: dict) -> Decision:
    """Right after the transformation: the new personality says hello."""
    if to == "saathi":
        return Decision(face="saathi_smug", text="Saathi mode", led=_led(cfg, "saathi"),
                        say="Saathi online. Let's see how far behind you are.",
                        rule="saathi_online", reason="Saathi mode on")
    return face_light(Decision(face="happy", text="Dost is back!", led=_led(cfg, "off"),
                               say="Phew, Dost is back. The fun one.", rule="dost_online",
                               reason="Dost mode on"), cfg)


def already(mode: str, cfg: dict) -> Decision:
    if mode == "saathi":
        return Decision(face="saathi_smug", text="Still Saathi", led=_led(cfg, "saathi"),
                        say="I'm already Saathi. Try to keep up.", rule="saathi_already",
                        reason="already in Saathi mode")
    return Decision(face="smug", text="Still Dost", led=_led(cfg, "off"),
                    say="I'm already Dost. Did you miss me that much?", rule="dost_already",
                    reason="already in Dost mode")


def saathi_only(topic: str, say: str, cfg: dict) -> Decision:
    """Dost is asked something only Saathi knows."""
    return Decision(face="confused", text="Ask Saathi", buzz="double", led=_led(cfg, "off"),
                    say=say, rule="saathi_only",
                    reason=f"{topic} is Saathi's job; say \"study mode on\"")


def dost_only(command: str, say: str, cfg: dict) -> Decision:
    """Saathi is asked something only Dost does."""
    return Decision(face="saathi_smug", text="Ask Dost", buzz="double", led=_led(cfg, "saathi"),
                    say=say, rule="dost_only",
                    reason=f"{command} is Dost's job; say \"transform to Dost\"")


def saathi_greeting(cfg: dict) -> Decision:
    return Decision(face="saathi_smug", text="Hi. Study time.", buzz="short", led=_led(cfg, "saathi"),
                    say="Oh, it's you. Hello. Shouldn't you be studying?", rule="saathi_greeting",
                    reason="a greeting in Saathi mode")


def saathi_unsure(cfg: dict) -> Decision:
    return Decision(face="saathi_think", text="Say that again?", buzz="double",
                    led=_led(cfg, "saathi"), say="Say that again, slowly. I'm a nerd, not a mind reader.",
                    rule="saathi_low_confidence", reason="not something Saathi understood")


def time_decision(now, cfg: dict) -> Decision:
    h = now.hour % 12 or 12
    text = f"{h}:{now.minute:02d} {'AM' if now.hour < 12 else 'PM'}"
    return Decision(face="happy", text=text, buzz="short", led=_led(cfg, "off"),
                    say=f"It's {h}:{now.minute:02d} {'a m' if now.hour < 12 else 'p m'}.",
                    rule="time", reason="the laptop's clock")
