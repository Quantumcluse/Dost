"""Spotify: understanding music commands, the PKCE login and playback, against a fake
Spotify. Nothing here touches the internet or a real account."""

import json
import time
import urllib.parse

import pytest

from app import spotify
from app.spotify import Spotify, parse_command

CLIENT_ID = "0123456789abcdef0123456789abcdef"
REDIRECT = "http://127.0.0.1:8000/spotify/callback"


# ---------------------------------------------------------------------------
# Words -> action
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, action", [
    ("play music", "play"),
    ("Play some songs", "play"),
    ("play a song", "play"),
    ("play something", "play"),
    ("put on some music", "play"),
    ("play", "play"),
    ("play shape of you", "play:shape of you"),
    ("Play Shape of You.", "play:shape of you"),
    ("can you play bohemian rhapsody please", "play:bohemian rhapsody"),
    ("Dost, play Blinding Lights by The Weeknd", "play:blinding lights by the weeknd"),
    ("play the song perfect on spotify", "play:perfect"),
    ("hey dost play believer", "play:believer"),
    ("pause", "pause"),
    ("pause the music", "pause"),
    ("stop the music please", "pause"),
    ("stop", "pause"),
    ("resume", "resume"),
    ("continue the music", "resume"),
    ("next song", "next"),
    ("skip this song", "next"),
    ("play the next song", "next"),
])
def test_parse_command(text, action):
    assert parse_command(text) == action


@pytest.mark.parametrize("text", ["", "hello", "what's the weather", "be happy",
                                  "tell me a joke", "what is 12 times 7", "stop being sad"])
def test_not_music(text):
    assert parse_command(text) is None


# ---------------------------------------------------------------------------
# A fake Spotify
# ---------------------------------------------------------------------------

class Resp:
    def __init__(self, status=200, body=None):
        self.status_code = status
        self._body = body
        self.ok = 200 <= status < 300
        self.content = b"" if body is None else json.dumps(body).encode()
        self.text = self.content.decode()

    def json(self):
        if self._body is None:
            raise ValueError("no body")
        return self._body


class FakeSpotify:
    """Answers the calls app/spotify.py makes, and records them."""

    def __init__(self):
        self.calls = []
        self.devices = [{"id": "laptop1", "type": "Computer", "is_active": False}]
        self.premium = True
        self.tracks = {"blinding lights": {"name": "Blinding Lights", "uri": "spotify:track:1",
                                           "artists": [{"name": "The Weeknd"}],
                                           "album": {"images": [{"url": "big"}, {"url": "mid"}]}}}
        self.playing = None
        self.expire_token = False
        self.refresh_ok = True

    def post(self, url, data=None, timeout=None):
        self.calls.append(("POST", url, data))
        if data["grant_type"] == "refresh_token" and not self.refresh_ok:
            return Resp(400, {"error": "invalid_grant", "error_description": "Refresh token revoked"})
        return Resp(200, {"access_token": f"tok{len(self.calls)}", "expires_in": 3600,
                          "refresh_token": "refresh1"})

    def request(self, method, url, headers=None, timeout=None, params=None, json=None):
        path = url.replace(spotify.API, "")
        self.calls.append((method, path, params, json))
        if self.expire_token:
            self.expire_token = False
            return Resp(401, {"error": {"status": 401, "message": "The access token expired"}})
        if path == "/me":
            return Resp(200, {"display_name": "Saad", "product": "premium" if self.premium else "free"})
        if path == "/search":
            q = params["q"].lower()
            hit = next((t for k, t in self.tracks.items() if k in q), None)
            return Resp(200, {"tracks": {"items": [hit] if hit else []}})
        if path == "/me/player/devices":
            return Resp(200, {"devices": self.devices})
        if not self.premium and path.startswith("/me/player/"):
            return Resp(403, {"error": {"status": 403, "message": "Player command failed: Premium required",
                                        "reason": "PREMIUM_REQUIRED"}})
        if path == "/me/player/play":
            self.playing = (json or {}).get("uris", ["resume"])[0]
            return Resp(204)
        if path in ("/me/player/pause", "/me/player/next"):
            return Resp(204)
        if path == "/me/player":
            if self.playing is None:
                return Resp(204)
            t = self.tracks["blinding lights"]
            return Resp(200, {"is_playing": True, "item": t, "device": {"name": "LAPTOP"}})
        return Resp(404, {"error": {"status": 404, "message": "not found"}})


@pytest.fixture
def fake():
    return FakeSpotify()


@pytest.fixture
def sp(tmp_path, fake):
    return Spotify(tmp_path / "spotify.json", REDIRECT, session=fake)


def login(sp):
    sp.set_client_id(CLIENT_ID)
    url = sp.login_url()
    state = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]
    sp.finish_login("code123", state)


# ---------------------------------------------------------------------------
# Settings and login
# ---------------------------------------------------------------------------

def test_starts_not_set_up(sp):
    assert not sp.configured and not sp.connected
    st = sp.status()
    assert (st["configured"], st["connected"], st["playing"]) == (False, False, False)


@pytest.mark.parametrize("bad", ["", "abc", "0123456789abcdef0123456789abcdeg", "x" * 32])
def test_client_id_is_checked(sp, bad):
    with pytest.raises(ValueError):
        sp.set_client_id(bad)


def test_login_url_uses_pkce(sp):
    sp.set_client_id(CLIENT_ID)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(sp.login_url()).query)
    assert q["client_id"] == [CLIENT_ID] and q["redirect_uri"] == [REDIRECT]
    assert q["response_type"] == ["code"] and q["code_challenge_method"] == ["S256"]
    assert "user-modify-playback-state" in q["scope"][0]
    assert len(q["code_challenge"][0]) == 43


def test_login_needs_a_client_id(sp):
    with pytest.raises(spotify.SpotifyError) as e:
        sp.login_url()
    assert e.value.code == "not_setup"


def test_login_saves_tokens_but_no_secret(sp, tmp_path, fake):
    login(sp)
    assert sp.connected
    saved = json.loads((tmp_path / "spotify.json").read_text())
    assert saved["client_id"] == CLIENT_ID and saved["refresh_token"] == "refresh1"
    assert saved["account"] == "Saad" and saved["product"] == "premium"
    assert "secret" not in json.dumps(saved).lower()
    form = fake.calls[0][2]
    assert form["grant_type"] == "authorization_code" and "code_verifier" in form


def test_login_link_can_be_used_once(sp):
    sp.set_client_id(CLIENT_ID)
    url = sp.login_url()
    state = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]
    sp.finish_login("code123", state)
    with pytest.raises(spotify.SpotifyError):
        sp.finish_login("code123", state)


def test_settings_survive_a_restart(sp, tmp_path, fake):
    login(sp)
    again = Spotify(tmp_path / "spotify.json", REDIRECT, session=fake)
    assert again.connected and again.client_id == CLIENT_ID


def test_new_client_id_needs_a_new_login(sp):
    login(sp)
    sp.set_client_id("f" * 32)
    assert sp.configured and not sp.connected


def test_disconnect_keeps_the_client_id(sp):
    login(sp)
    sp.disconnect()
    assert sp.client_id == CLIENT_ID and not sp.connected


# ---------------------------------------------------------------------------
# Playback
# ---------------------------------------------------------------------------

def test_not_connected(sp):
    r = sp.handle("play")
    assert (r["ok"], r["code"]) == (False, "not_connected")


def test_play_a_song_wakes_the_laptop(sp, fake):
    login(sp)
    r = sp.handle("play:blinding lights by the weeknd")
    assert r == {"ok": True, "action": "play", "track": "Blinding Lights",
                 "artist": "The Weeknd", "code": None, "message": None}
    play = [c for c in fake.calls if c[1] == "/me/player/play"][0]
    assert play[2] == {"device_id": "laptop1"} and play[3] == {"uris": ["spotify:track:1"]}
    search = [c for c in fake.calls if c[1] == "/search"][0]
    assert search[2]["q"] == "track:blinding lights artist:the weeknd"


def test_play_on_the_active_device(sp, fake):
    login(sp)
    fake.devices = [{"id": "phone", "type": "Smartphone", "is_active": True}]
    assert sp.handle("play")["ok"]
    play = [c for c in fake.calls if c[1] == "/me/player/play"][0]
    assert play[2] is None and play[3] is None


def test_song_not_found(sp):
    login(sp)
    r = sp.handle("play:a song that does not exist")
    assert (r["ok"], r["code"]) == (False, "not_found")
    assert "a song that does not exist" in r["message"]


def test_no_device(sp, fake):
    login(sp)
    fake.devices = []
    assert sp.handle("play")["code"] == "no_device"


def test_premium_needed(sp, fake):
    login(sp)
    fake.premium = False
    assert sp.handle("pause")["code"] == "premium"


@pytest.mark.parametrize("action, path", [("pause", "/me/player/pause"), ("next", "/me/player/next")])
def test_pause_and_next(sp, fake, action, path):
    login(sp)
    assert sp.handle(action)["ok"]
    assert any(c[1] == path for c in fake.calls)


def test_expired_token_is_refreshed(sp, fake):
    login(sp)
    fake.expire_token = True
    assert sp.handle("pause")["ok"]
    assert any(c[0] == "POST" and c[2]["grant_type"] == "refresh_token" for c in fake.calls)


def test_token_refreshed_before_it_runs_out(sp, fake):
    login(sp)
    sp.data["expires_at"] = time.time() - 1
    assert sp.handle("pause")["ok"]
    assert any(c[0] == "POST" and c[2]["grant_type"] == "refresh_token" for c in fake.calls)


def test_withdrawn_login_asks_to_connect_again(sp, fake):
    login(sp)
    sp.data["expires_at"] = time.time() - 1
    fake.refresh_ok = False
    assert sp.handle("pause")["code"] == "not_connected"
    assert not sp.connected


def test_network_down(sp, fake):
    import requests

    login(sp)

    def broken(*a, **k):
        raise requests.ConnectionError("no internet")

    fake.request = broken
    assert sp.handle("play")["code"] == "network"


def test_status_shows_whats_playing(sp, fake):
    login(sp)
    assert sp.status(max_age=0)["playing"] is False
    sp.handle("play:blinding lights")
    st = sp.status(max_age=0)
    assert (st["connected"], st["playing"], st["track"], st["artist"], st["image"]) == \
        (True, True, "Blinding Lights", "The Weeknd", "mid")
    assert st["account"] == "Saad"


# ---------------------------------------------------------------------------
# No Spotify open anywhere: open it on this laptop and wait for it
# ---------------------------------------------------------------------------

def opened_sp(tmp_path, fake, opener, wait=2):
    sp = Spotify(tmp_path / "spotify.json", REDIRECT, session=fake, opener=opener,
                 open_wait_s=wait, poll_s=0.01)
    login(sp)
    return sp


def test_opens_spotify_and_plays(tmp_path, fake):
    fake.devices = []
    opened = []

    def opener():
        opened.append(1)
        fake.devices = [{"id": "web1", "type": "Computer", "is_active": False}]
        return "web"

    sp = opened_sp(tmp_path, fake, opener)
    r = sp.handle("play:blinding lights")
    assert r["ok"] and opened == [1]
    play = [c for c in fake.calls if c[1] == "/me/player/play"][0]
    assert play[2] == {"device_id": "web1"}


def test_player_that_comes_online_slowly(tmp_path, fake):
    fake.devices = []
    polls = {"n": 0}
    real_request = fake.request

    def slow(method, url, **kw):
        if url.endswith("/me/player/devices"):
            polls["n"] += 1
            if polls["n"] == 4:
                fake.devices = [{"id": "app1", "type": "Computer", "is_active": False}]
        return real_request(method, url, **kw)

    fake.request = slow
    sp = opened_sp(tmp_path, fake, lambda: "app")
    assert sp.handle("play")["ok"]


def test_first_play_refused_then_works(tmp_path, fake):
    fake.devices = []
    refused = {"n": 0}
    real_request = fake.request

    def picky(method, url, **kw):
        if url.endswith("/me/player/play") and refused["n"] < 1:
            refused["n"] += 1
            return Resp(404, {"error": {"status": 404, "message": "Device not found"}})
        return real_request(method, url, **kw)

    def opener():
        fake.devices = [{"id": "web1", "type": "Computer", "is_active": False}]
        return "web"

    fake.request = picky
    sp = opened_sp(tmp_path, fake, opener)
    assert sp.handle("play:blinding lights")["ok"]


def test_opened_but_never_came_online(tmp_path, fake):
    fake.devices = []
    sp = opened_sp(tmp_path, fake, lambda: "web", wait=0.05)
    r = sp.handle("play")
    assert r["code"] == "no_device" and "logged in" in r["message"]


def test_no_opener_just_says_so(sp, fake):
    login(sp)
    fake.devices = []
    r = sp.handle("play")
    assert r["code"] == "no_device" and "Open Spotify" in r["message"]


def test_already_open_is_not_opened_again(tmp_path, fake):
    sp = opened_sp(tmp_path, fake, lambda: pytest.fail("should not open Spotify"))
    assert sp.handle("play")["ok"]


# ---------------------------------------------------------------------------
# Too many requests, picking from a list, going back, status while busy
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("body, headers, low, high", [
    ({"error": {"status": 429, "message": "API rate limit exceeded"}}, {"Retry-After": "7"}, 5, 7),
    ({"error": {"status": 429, "reason": "QUOTA_EXCEEDED"}}, {"Retry-After": "1"}, 1700, 1800),
    (None, {}, 25, 30),
])
def test_rate_limit_is_respected(sp, fake, body, headers, low, high):
    login(sp)
    reply = Resp(429, body)
    reply.headers = headers
    fake.request = lambda *a, **k: fake.calls.append("asked") or reply
    n = len(fake.calls)
    assert sp.handle("next")["code"] == "rate_limited"
    assert sp.handle("next")["code"] == "rate_limited"
    assert sp.status(max_age=0)["code"] == "rate_limited"
    assert len(fake.calls) == n + 1             # asked once, then left Spotify alone
    # 1 ms of slack: on Windows the clock may not move, and 2960.296 - 1160.296 is 1800.0000000000002.
    assert low <= sp._rest_until - time.monotonic() <= high + 0.001


def test_find_and_play_a_picked_song(sp, fake):
    login(sp)
    (hit,) = sp.find("blinding lights", limit=50)
    assert (hit["track"], hit["artist"], hit["uri"]) == ("Blinding Lights", "The Weeknd", "spotify:track:1")
    assert [c for c in fake.calls if c[1] == "/search"][-1][2]["limit"] == 10   # Spotify's maximum
    assert sp.handle(f"play:{hit['uri']}")["ok"] and fake.playing == "spotify:track:1"


@pytest.mark.parametrize("text", ["previous song", "play the previous track", "go back a song", "previous"])
def test_previous_by_voice(text):
    assert spotify.parse_command(text) == "previous"


def test_status_does_not_wait_for_a_player_that_is_opening(sp, fake):
    login(sp)
    import threading
    held = threading.Event()
    done = threading.Event()

    def hold():
        with sp._lock:
            held.set()
            done.wait(5)
    t = threading.Thread(target=hold)
    t.start()
    held.wait()
    start = time.monotonic()
    assert sp.status(max_age=0)["connected"] is True and time.monotonic() - start < 1
    done.set()
    t.join()
