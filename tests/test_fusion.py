"""Every decision rule in plan section 9.2."""

import pytest

from app.fusion import (Decision, decide, idle_decision, joke_answer, music_decision,
                        music_playing, music_stopped, weather_face)
from app.math_solver import ERROR_TEXT

COMFY = {"temp": 24.0, "hum": 45.0, "light": 2300, "ok": True}
HOT = {"temp": 30.5, "hum": 45.0, "light": 2300, "ok": True}
DARK = {"temp": 24.0, "hum": 45.0, "light": 300, "ok": True}
HOT_DARK = {"temp": 30.5, "hum": 45.0, "light": 300, "ok": True}
HUMID = {"temp": 24.0, "hum": 78.0, "light": 2300, "ok": True}

CLEAR = {"temp": 16.0, "code": 0, "desc": "Clear", "time": "2026-12-15T12:00", "cached": False, "age_min": 0}
CLOUDY = {"temp": 22.0, "code": 3, "desc": "Cloudy", "time": "2026-12-15T12:00", "cached": False, "age_min": 0}
RAIN = {"temp": 21.0, "code": 63, "desc": "Rain", "time": "2026-12-15T12:00", "cached": False, "age_min": 0}


# ----- 1. Confidence too low -----

def test_low_confidence(cfg):
    d = decide("weather", 0.30, None, COMFY, cfg)
    assert (d.face, d.buzz, d.rule) == ("confused", "double", "low_confidence")
    assert d.say == "Can you say that again?"


def test_threshold_is_from_config(cfg):
    t = cfg["intent"]["confidence_min"]
    assert decide("greeting", t - 0.01, None, COMFY, cfg).rule == "low_confidence"
    assert decide("greeting", t, None, COMFY, cfg).rule == "greeting"


def test_unknown_command_asks_again(cfg):
    d = decide("unknown", 0.9, None, COMFY, cfg)
    assert (d.face, d.buzz, d.rule) == ("confused", "double", "low_confidence")


def test_low_confidence_wins_over_everything(cfg):
    assert decide("math", 0.1, "12 x 7 = 84", COMFY, cfg).rule == "low_confidence"


# ----- 2 and 3. Math -----

def test_math_right_answer(cfg):
    d = decide("math", 1.0, "12 x 7 = 84", COMFY, cfg)
    assert (d.face, d.buzz, d.servo, d.rule) == ("happy", "short", "nod", "math_ok")
    assert d.text == "12 x 7 = 84"
    assert d.say == "12 times 7 is 84"


def test_math_error(cfg):
    d = decide("math", 1.0, ERROR_TEXT, COMFY, cfg)
    assert (d.face, d.buzz, d.rule) == ("confused", "double", "math_error")


def test_math_no_answer_is_error(cfg):
    assert decide("math", 1.0, None, COMFY, cfg).rule == "math_error"


# ----- 4. Weather -----

@pytest.mark.parametrize("wx, face", [(CLEAR, "happy"), (CLOUDY, "neutral"), (RAIN, "sad")])
def test_weather_face_matches_outside(cfg, wx, face):
    d = decide("weather", 0.9, None, COMFY, cfg, weather=wx)
    assert d.face == face
    assert d.rule == "weather"


def test_weather_hot_outside(cfg):
    assert weather_face({"temp": 35.0, "code": 0}, cfg) == "hot"


def test_weather_inside_warmer_note(cfg):
    d = decide("weather", 0.9, None, COMFY, cfg, weather=CLEAR)  # 24 inside vs 16 outside
    assert "8° warmer inside" in d.say


def test_weather_inside_colder_note(cfg):
    wx = {**CLOUDY, "temp": 12.0, "code": 3}
    d = decide("weather", 0.9, None, {**COMFY, "temp": 18.0}, cfg, weather=wx)
    assert "6° warmer inside" in d.say
    wx = {**CLOUDY, "temp": 27.0}
    d = decide("weather", 0.9, None, {**COMFY, "temp": 20.0}, cfg, weather=wx)
    assert "7° colder inside" in d.say


def test_weather_no_note_within_5_degrees(cfg):
    d = decide("weather", 0.9, None, COMFY, cfg, weather=CLOUDY)  # 24 vs 22
    assert "inside" not in d.say


def test_weather_cached_says_how_old(cfg):
    wx = {**CLEAR, "cached": True, "age_min": 42}
    assert "42 minutes ago" in decide("weather", 0.9, None, COMFY, cfg, weather=wx).say


def test_weather_room_above_28_is_hot_red(cfg):
    d = decide("weather", 0.9, None, HOT, cfg, weather=CLEAR)
    assert (d.face, d.led, d.rule) == ("hot", cfg["led"]["red"], "weather_room_hot")


def test_weather_unavailable(cfg):
    d = decide("weather", 0.9, None, COMFY, cfg, weather=None)
    assert (d.face, d.rule) == ("confused", "weather_unavailable")


# ----- 5. Emotion -----

@pytest.mark.parametrize("asked", ["happy", "sad", "sleepy", "confused", "neutral"])
def test_emotion_shows_that_face(cfg, asked):
    d = decide("emotion", 0.9, asked, COMFY, cfg)
    assert (d.face, d.rule) == (asked, "emotion")


def test_emotion_hot_room_makes_it_hot(cfg):
    d = decide("emotion", 0.9, "sad", HOT, cfg)
    assert (d.face, d.rule) == ("hot", "emotion_hot")


def test_emotion_dark_room_makes_it_sleepy(cfg):
    d = decide("emotion", 0.9, "happy", DARK, cfg)
    assert (d.face, d.rule) == ("sleepy", "emotion_dark")
    assert "dark" in d.reason and "happy" in d.reason


def test_emotion_hot_checked_before_dark(cfg):
    assert decide("emotion", 0.9, "happy", HOT_DARK, cfg).face == "hot"


def test_emotion_without_a_face_word(cfg):
    assert decide("emotion", 0.9, None, COMFY, cfg).face == "neutral"


# ----- 6. Room status -----

def test_room_comfy_green(cfg):
    d = decide("room_status", 0.9, None, COMFY, cfg)
    assert (d.led, d.rule) == (cfg["led"]["green"], "room_comfy")
    assert "24.0 degrees" in d.say and "45 percent" in d.say and "bright" in d.say


def test_room_humid_orange(cfg):
    d = decide("room_status", 0.9, None, HUMID, cfg)
    assert (d.led, d.rule) == (cfg["led"]["orange"], "room_humid")


def test_room_hot_red(cfg):
    d = decide("room_status", 0.9, None, {**HOT, "hum": 80.0}, cfg)
    assert (d.face, d.led, d.rule) == ("hot", cfg["led"]["red"], "room_hot")


def test_room_dark_is_reported(cfg):
    assert "dark" in decide("room_status", 0.9, None, DARK, cfg).say


def test_room_no_readings(cfg):
    assert decide("room_status", 0.9, None, None, cfg).rule == "room_no_data"


# ----- 7 and 8. Greeting -----

def test_greeting_dark_room(cfg):
    d = decide("greeting", 0.9, None, DARK, cfg)
    assert (d.face, d.led, d.buzz, d.rule) == ("sleepy", cfg["led"]["dim"], "none", "greeting_dark")


def test_greeting_normal_room(cfg):
    d = decide("greeting", 0.9, None, COMFY, cfg)
    assert (d.face, d.servo, d.buzz, d.rule) == ("happy", "nod", "short", "greeting")


def test_greeting_no_readings_is_normal(cfg):
    assert decide("greeting", 0.9, None, None, cfg).rule == "greeting"


# ----- 9. Idle -----

def test_idle_dark_falls_asleep(cfg):
    d = idle_decision(cfg["idle"]["sleep_after_s"], DARK, cfg)
    assert (d.face, d.led, d.rule) == ("sleepy", cfg["led"]["off"], "idle_asleep")


def test_idle_not_long_enough(cfg):
    assert idle_decision(cfg["idle"]["sleep_after_s"] - 1, DARK, cfg) is None


def test_idle_bright_room_stays_awake(cfg):
    assert idle_decision(10_000, COMFY, cfg) is None


# ----- message shape -----

ALLOWED_FACES = {"happy", "sad", "sleepy", "confused", "hot", "neutral", "listening", "offline",
                 "angry", "music", "joke", "laugh"}
ALLOWED_BUZZ = {"short", "double", "alert", "none"}


@pytest.mark.parametrize("command, answer, reading, wx", [
    ("math", "1 + 1 = 2", COMFY, None),
    ("math", ERROR_TEXT, COMFY, None),
    ("weather", None, HOT, CLEAR),
    ("weather", None, COMFY, RAIN),
    ("emotion", "sad", DARK, None),
    ("room_status", None, HUMID, None),
    ("greeting", None, DARK, None),
    ("unknown", None, COMFY, None),
])
def test_react_message_uses_allowed_values(cfg, command, answer, reading, wx):
    msg = decide(command, 0.9, answer, reading, cfg, weather=wx).to_message()
    assert "id" not in msg
    assert msg["face"] in ALLOWED_FACES
    assert msg["buzz"] in ALLOWED_BUZZ
    assert len(msg["led"]) == 3 and all(0 <= v <= 255 for v in msg["led"])
    assert len(msg["text"]) <= 21
    if "servo" in msg:
        assert msg["servo"] in {"nod", "shake", "tilt", "rest"}


def test_decision_without_servo_leaves_it_out():
    assert "servo" not in Decision(face="happy").to_message()


# ----- angry -----

def test_emotion_angry(cfg):
    d = decide("emotion", 0.9, "angry", COMFY, cfg)
    assert (d.face, d.rule) == ("angry", "emotion")


def test_angry_still_hot_in_a_hot_room(cfg):
    assert decide("emotion", 0.9, "angry", HOT, cfg).face == "hot"


# ----- jokes -----

JOKE = {"q": "Why was the Wi-Fi single?", "a": "No connection"}


def test_joke_question_fills_the_screen(cfg):
    d = decide("joke", 0.9, None, COMFY, cfg, joke=JOKE)
    assert (d.face, d.text, d.say, d.rule) == ("joke", JOKE["q"], JOKE["q"], "joke")
    assert d.led == cfg["led"]["fun"]


def test_joke_ignores_a_dark_or_hot_room(cfg):
    assert decide("joke", 0.9, None, HOT_DARK, cfg, joke=JOKE).face == "joke"


def test_joke_low_confidence_asks_again(cfg):
    assert decide("joke", 0.1, None, COMFY, cfg, joke=JOKE).rule == "low_confidence"


def test_joke_none(cfg):
    assert decide("joke", 0.9, None, COMFY, cfg).rule == "joke_none"


def test_joke_answer_laughs(cfg):
    d = joke_answer(JOKE, cfg)
    assert (d.face, d.text, d.rule) == ("laugh", "No connection", "joke_answer")
    assert d.say.startswith("No connection")


# ----- music -----

def test_music_play_a_song(cfg):
    m = {"ok": True, "action": "play", "track": "Blinding Lights", "artist": "The Weeknd",
         "code": None, "message": None}
    d = decide("music", 1.0, "play:blinding lights", COMFY, cfg, music=m)
    assert (d.face, d.text, d.rule) == ("music", "Blinding Lights", "music_play")
    assert d.say == "Playing Blinding Lights by The Weeknd."


def test_music_resume_pause_next(cfg):
    base = {"ok": True, "track": None, "artist": None, "code": None, "message": None}
    assert music_decision({**base, "action": "resume"}, cfg).rule == "music_resume"
    assert music_decision({**base, "action": "pause"}, cfg).face == "neutral"
    assert music_decision({**base, "action": "next"}, cfg).face == "music"


@pytest.mark.parametrize("code, text", [
    ("not_connected", "Spotify not set up"), ("no_device", "Open Spotify first"),
    ("premium", "Needs Premium"), ("not_found", "Song not found"), ("network", "No internet"),
])
def test_music_problems(cfg, code, text):
    m = {"ok": False, "action": "play", "track": None, "artist": None, "code": code,
         "message": "why"}
    d = music_decision(m, cfg)
    assert (d.face, d.buzz, d.text, d.say, d.rule) == ("confused", "double", text, "why", f"music_{code}")


def test_music_without_spotify(cfg):
    assert decide("music", 1.0, "play", COMFY, cfg).rule == "music_not_connected"


def test_music_face_comes_and_goes(cfg):
    assert music_playing("Song", cfg).face == "music"
    assert music_stopped(cfg).face == "neutral"


def test_light_sleep_and_wake(cfg):
    from app.fusion import awake_done, light_sleep, light_wake
    d = light_sleep(DARK, cfg)
    assert (d.face, d.text, d.led, d.rule) == ("sleepy", "gonna take a nap...", cfg["led"]["off"],
                                               "light_asleep")
    d = light_wake(COMFY, cfg)
    assert (d.face, d.text, d.rule) == ("happy", "I AM AWAKE!", "light_awake")
    assert awake_done(cfg).text == ""
    for d in (light_sleep(DARK, cfg), light_wake(COMFY, cfg)):
        assert len(d.text) <= 21


def test_idle_sleep_says_nap(cfg):
    assert idle_decision(cfg["idle"]["sleep_after_s"], DARK, cfg).text == "gonna take a nap..."


def test_joke_answer_says_only_the_answer(cfg):
    d = joke_answer(JOKE, cfg)
    assert d.say == "No connection"


def test_resting_faces(cfg):
    from app.fusion import rest
    d = rest(False, None, False, cfg)
    assert (d.face, d.text, d.led, d.rule) == ("happy", "", cfg["led"]["green"], "rest_awake")
    d = rest(True, None, False, cfg)
    assert (d.face, d.text, d.rule) == ("sleepy", "gonna take a nap...", "rest_asleep")
    d = rest(True, "Robbers", True, cfg)
    assert d.face == "music"


def test_happy_is_green_and_angry_is_red(cfg):
    green, red = cfg["led"]["green"], cfg["led"]["red"]
    assert decide("emotion", 0.9, "happy", COMFY, cfg).led == green
    assert decide("emotion", 0.9, "angry", COMFY, cfg).led == red
    assert decide("greeting", 0.9, None, COMFY, cfg).led == green     # any happy face
    assert decide("emotion", 0.9, "sad", COMFY, cfg).led == cfg["led"]["off"]


def test_waking_up_happy_is_green(cfg):
    from app.fusion import awake_done, light_wake
    assert light_wake(COMFY, cfg).led == cfg["led"]["green"]
    assert awake_done(cfg).led == cfg["led"]["green"]


def test_face_colours_can_be_turned_off(cfg):
    cfg = {**cfg, "face_led": {}}
    assert decide("emotion", 0.9, "happy", COMFY, cfg).led == cfg["led"]["off"]
