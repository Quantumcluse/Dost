"""Spotify: play, pause and skip songs on your own Spotify account.

Uses the Spotify Web API with the "Authorization Code with PKCE" login, so only the
app's Client ID is needed (no client secret is stored). The Client ID and the login
tokens are saved in data/spotify.json, which is never committed.

Spotify plays the music on one of your own devices (the Spotify app on this laptop,
your phone, ...). Controlling playback needs Spotify Premium.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import sys
import secrets
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Callable

import requests

log = logging.getLogger("dost.spotify")

AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1"
SCOPES = "user-read-playback-state user-modify-playback-state user-read-currently-playing"
TIMEOUT = 5
STATUS_CACHE_S = 3
WEB_PLAYER = "https://open.spotify.com"

# ---------------------------------------------------------------------------
# Understanding music commands
# ---------------------------------------------------------------------------

_LEAD = r"^(?:(?:hey|hi|ok(?:ay)?)\s+)?(?:dost[\s,]+)?(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?"
_PLAY = re.compile(_LEAD + r"(?:play|put\s+on|start\s+playing)\b\s*(.*)$")
_PAUSE = re.compile(_LEAD + r"(?:pause|stop)\b(?:\s+(?:the\s+)?(?:music|song|track|playing|spotify|it|this))?\s*(?:please)?$")
_RESUME = re.compile(_LEAD + r"(?:resume|continue|unpause)\b.*$")
_NEXT = re.compile(_LEAD + r"(?:(?:skip|next)\b(?:\s+(?:this|the))?(?:\s+(?:song|track|one))?|play\s+the\s+next\s+(?:song|track|one))\s*(?:please)?$")
_PREVIOUS = re.compile(_LEAD + r"(?:(?:play\s+)?(?:the\s+)?previous(?:\s+(?:song|track|one))?|go\s+back(?:\s+(?:a|one)\s+(?:song|track))?)\s*(?:please)?$")
# "play music" / "play a song": nothing to search for, just start playing
_GENERIC = re.compile(r"^(?:some\s+|a\s+|any\s+|the\s+|my\s+)?(?:music|songs?|tracks?|something|anything|spotify)"
                      r"(?:\s+(?:on\s+spotify|please|for\s+me))*$")
_TAIL = re.compile(r"\s+(?:on\s+spotify|please|for\s+me)$")


def _clean(text: str) -> str:
    t = (text or "").lower().strip()
    t = re.sub(r"[?!.]+$", "", t)
    return re.sub(r"\s+", " ", t).strip()


def parse_command(text: str) -> str | None:
    """Words -> an action, or None if it isn't a music command.

    Actions: "pause", "resume", "next", "previous", "play" (start playing) or "play:<what to search>".
    """
    t = _clean(text)
    if not t:
        return None
    if _NEXT.match(t):
        return "next"
    if _PREVIOUS.match(t):
        return "previous"
    if _PAUSE.match(t):
        return "pause"
    if _RESUME.match(t):
        return "resume"
    m = _PLAY.match(t)
    if m:
        what = m.group(1).strip()
        while _TAIL.search(what):
            what = _TAIL.sub("", what).strip()
        what = re.sub(r"^(?:the\s+song|the\s+track|song|track)\s+", "", what)
        if not what or _GENERIC.match(what):
            return "play"
        return f"play:{what}"
    return None


def action_from_words(text: str) -> str:
    """For a sentence the intent model put under "music" but no rule matched
    (e.g. "I want to listen to something"): start playing."""
    return parse_command(text) or "play"


# ---------------------------------------------------------------------------
# Opening a player
# ---------------------------------------------------------------------------

def _app_installed() -> bool:
    """Is the Spotify app installed (it registers spotify: links)?"""
    if sys.platform != "win32":
        return False
    import winreg
    try:
        winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "spotify").Close()
        return True
    except OSError:
        return False


def open_player() -> str:
    """Opens Spotify on this laptop: the app if it is installed, otherwise the web
    player in the browser. Returns which one."""
    if _app_installed():
        os.startfile("spotify:")    # noqa: S606 - starts the Spotify app
        return "app"
    webbrowser.open(WEB_PLAYER)
    return "web"


# ---------------------------------------------------------------------------
# Login and playback
# ---------------------------------------------------------------------------

class SpotifyError(Exception):
    """code: not_setup, not_connected, no_device, premium, not_found, auth, network,
    rate_limited, api"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class Spotify:
    def __init__(self, path: str | Path, redirect_uri: str,
                 session: requests.Session | None = None,
                 opener: Callable[[], str] | None = None, open_wait_s: float = 20,
                 poll_s: float = 1.0):
        """opener: called when no Spotify is open anywhere (None: just say so)."""
        self.path = Path(path)
        self.redirect_uri = redirect_uri
        self.http = session or requests.Session()
        self.opener = opener
        self.open_wait_s = open_wait_s
        self.poll_s = poll_s
        self._just_opened = False
        self._lock = threading.RLock()
        self._pending: dict[str, str] = {}   # login state -> code verifier
        self._status: dict | None = None
        self._status_at = 0.0
        self._rest_until = 0.0       # Spotify asked us to wait until then
        self.data = self._load()

    # ----- saved settings -----

    def _load(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    @property
    def client_id(self) -> str | None:
        return self.data.get("client_id")

    @property
    def configured(self) -> bool:
        return bool(self.client_id)

    @property
    def connected(self) -> bool:
        return self.configured and bool(self.data.get("refresh_token"))

    def set_client_id(self, client_id: str):
        client_id = client_id.strip()
        if not re.fullmatch(r"[0-9a-fA-F]{32}", client_id):
            raise ValueError("a Spotify Client ID is 32 letters and numbers (0-9, a-f)")
        with self._lock:
            if client_id != self.client_id:
                self.data = {"client_id": client_id}   # a new app needs a new login
                self._save()
                self._forget_status()

    def disconnect(self):
        with self._lock:
            self.data = {"client_id": self.client_id} if self.client_id else {}
            self._save()
            self._forget_status()

    # ----- login (PKCE) -----

    def login_url(self) -> str:
        if not self.configured:
            raise SpotifyError("not_setup", "Save your Spotify Client ID in Settings first.")
        verifier = secrets.token_urlsafe(64)[:96]
        challenge = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        state = secrets.token_urlsafe(16)
        with self._lock:
            self._pending = {state: verifier}     # only the newest login link works
        return AUTH_URL + "?" + urllib.parse.urlencode({
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": self.redirect_uri,
            "code_challenge_method": "S256",
            "code_challenge": challenge,
            "scope": SCOPES,
            "state": state,
        })

    def finish_login(self, code: str, state: str):
        with self._lock:
            verifier = self._pending.pop(state, None)
        if verifier is None:
            raise SpotifyError("auth", "This login link has expired. Start again from Settings.")
        tokens = self._token_request({
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.redirect_uri,
            "client_id": self.client_id,
            "code_verifier": verifier,
        })
        with self._lock:
            self._store_tokens(tokens)
            try:
                me = self._call("GET", "/me").json()
                self.data["account"] = me.get("display_name") or me.get("id")
                self.data["product"] = me.get("product")
            except SpotifyError:
                pass
            self._save()
            self._forget_status()

    def _token_request(self, form: dict) -> dict:
        try:
            r = self.http.post(TOKEN_URL, data=form, timeout=TIMEOUT)
        except requests.RequestException as e:
            raise SpotifyError("network", "Can't reach Spotify. Check the internet.") from e
        if not r.ok:
            try:
                why = r.json().get("error_description") or r.json().get("error")
            except ValueError:
                why = r.text[:100]
            raise SpotifyError("auth", f"Spotify refused the login: {why}")
        return r.json()

    def _store_tokens(self, tokens: dict):
        self.data["access_token"] = tokens["access_token"]
        self.data["expires_at"] = time.time() + int(tokens.get("expires_in", 3600)) - 60
        if tokens.get("refresh_token"):
            self.data["refresh_token"] = tokens["refresh_token"]

    def _access_token(self, force_refresh: bool = False) -> str:
        if not self.connected:
            raise SpotifyError("not_connected",
                               "Spotify isn't connected. Connect it in the dashboard's Settings.")
        if force_refresh or time.time() >= self.data.get("expires_at", 0):
            try:
                tokens = self._token_request({
                    "grant_type": "refresh_token",
                    "refresh_token": self.data["refresh_token"],
                    "client_id": self.client_id,
                })
            except SpotifyError as e:
                if e.code == "auth":     # the login was withdrawn: start again
                    self.data.pop("refresh_token", None)
                    self.data.pop("access_token", None)
                    self._save()
                    raise SpotifyError("not_connected",
                                       "The Spotify login has expired. Connect it again in Settings.") from e
                raise
            self._store_tokens(tokens)
            self._save()
        return self.data["access_token"]

    # ----- Web API -----

    def _call(self, method: str, path: str, **kw) -> requests.Response:
        wait = self._rest_until - time.monotonic()
        if wait > 0:
            raise SpotifyError("rate_limited", "Spotify wants me to slow down. Try again in "
                                               f"{max(1, round(wait / 60))} min.")
        for attempt in (1, 2):
            headers = {"Authorization": f"Bearer {self._access_token(force_refresh=attempt == 2)}"}
            try:
                r = self.http.request(method, API + path, headers=headers, timeout=TIMEOUT, **kw)
            except requests.RequestException as e:
                raise SpotifyError("network", "Can't reach Spotify. Check the internet.") from e
            if r.status_code == 401 and attempt == 1:
                continue
            break
        if r.status_code in (200, 201, 202, 204):
            return r
        if r.status_code == 429:
            self._rest(r)
        reason, message = "", ""
        try:
            err = r.json().get("error", {})
            reason, message = err.get("reason", ""), err.get("message", "")
        except (ValueError, AttributeError):
            pass
        if reason == "PREMIUM_REQUIRED" or (r.status_code == 403 and "premium" in message.lower()):
            raise SpotifyError("premium", "Playing songs needs Spotify Premium.")
        if reason == "NO_ACTIVE_DEVICE" or r.status_code == 404:
            raise SpotifyError("no_device", "Open Spotify on your laptop or phone first.")
        if r.status_code == 403:
            raise SpotifyError("auth", "Spotify refused this. Is your account allowed in the app's "
                                       "User Management?")
        raise SpotifyError("api", f"Spotify error {r.status_code}: {message or 'unknown'}")

    def _rest(self, r: requests.Response):
        """Too many requests. Spotify says how long to wait, except when the app's quota is
        used up: then asking again soon only makes it worse."""
        try:
            quota = "QUOTA" in json.dumps(r.json()).upper()
        except ValueError:
            quota = False
        try:
            wait = float((getattr(r, "headers", None) or {}).get("Retry-After", 30))
        except (TypeError, ValueError):
            wait = 30.0
        wait = max(wait, 1800.0) if quota else max(wait, 1.0)
        self._rest_until = time.monotonic() + wait
        log.warning("Spotify: too many requests, waiting %.0f s", wait)
        raise SpotifyError("rate_limited", "This Spotify app has used up its quota for now."
                           if quota else "Spotify wants me to slow down for a moment.")

    def _devices(self) -> list[dict]:
        return self._call("GET", "/me/player/devices").json().get("devices", [])

    def _device_id(self) -> str | None:
        """None if a device is already active; otherwise the best one to wake up.
        With none open anywhere, opens Spotify on this laptop and waits for it."""
        devices = self._devices()
        if not devices and self.opener is not None:
            try:
                which = self.opener()
            except OSError as e:
                log.warning("couldn't open Spotify: %s", e)
                which = None
            if which:
                self._just_opened = True
                log.info("no Spotify open: opened the %s, waiting for it", which)
                end = time.monotonic() + self.open_wait_s
                while not devices and time.monotonic() < end:
                    time.sleep(self.poll_s)
                    devices = self._devices()
            if not devices:
                raise SpotifyError(
                    "no_device", "I opened Spotify, but it didn't come online. Make sure you're "
                                 "logged in there, then ask again.")
        if not devices:
            raise SpotifyError("no_device", "Open Spotify on your laptop or phone first.")
        if any(d.get("is_active") for d in devices):
            return None
        devices.sort(key=lambda d: d.get("type") != "Computer")   # this laptop first
        return devices[0]["id"]

    def _play(self, body: dict | None):
        self._just_opened = False
        device = self._device_id()
        params = {"device_id": device} if device else None
        tries = 4 if self._just_opened else 1    # a player that just opened needs a moment
        for attempt in range(tries):
            try:
                self._call("PUT", "/me/player/play", params=params, json=body)
                return
            except SpotifyError as e:
                if attempt == tries - 1 or e.code not in ("no_device", "api"):
                    raise
                time.sleep(2 * self.poll_s)

    def _tracks(self, q: str, limit: int) -> list[dict]:
        r = self._call("GET", "/search", params={"q": q, "type": "track", "limit": limit})
        return [t for t in r.json().get("tracks", {}).get("items", []) if t]

    def _first_track(self, q: str) -> dict | None:
        items = self._tracks(q, 1)
        return items[0] if items else None

    def find(self, query: str, limit: int = 8) -> list[dict]:
        """Songs to choose from, for the interface. Spotify gives 10 at most."""
        out = []
        for t in self._tracks(query, min(limit, 10)):
            images = (t.get("album") or {}).get("images") or []
            out.append({"uri": t["uri"], "track": t["name"],
                        "artist": ", ".join(a["name"] for a in t.get("artists", [])),
                        "album": (t.get("album") or {}).get("name"),
                        "image": images[-1]["url"] if images else None,
                        "duration_ms": t.get("duration_ms")})
        return out

    def search(self, query: str) -> dict:
        """"blinding lights by the weeknd" searches title and artist first."""
        track = None
        if " by " in query:
            title, artist = query.rsplit(" by ", 1)
            track = self._first_track(f"track:{title.strip()} artist:{artist.strip()}")
        track = track or self._first_track(query)
        if track is None:
            raise SpotifyError("not_found", f"I couldn't find {query} on Spotify.")
        return track

    # ----- what Dost asks for -----

    def handle(self, action: str) -> dict:
        """Runs a music action. Returns {"ok", "action", "track", "artist", "code",
        "message"}; never raises."""
        out = {"ok": False, "action": action.split(":", 1)[0], "track": None,
               "artist": None, "code": None, "message": None}
        try:
            with self._lock:
                if action.startswith("play:spotify:track:"):     # picked from a list
                    self._play({"uris": [action[5:]]})
                elif action.startswith("play:"):
                    track = self.search(action[5:])
                    self._play({"uris": [track["uri"]]})
                    out["track"] = track["name"]
                    out["artist"] = ", ".join(a["name"] for a in track.get("artists", []))
                elif action in ("play", "resume"):
                    self._play(None)
                    out["action"] = "resume"
                elif action == "pause":
                    self._call("PUT", "/me/player/pause")
                elif action in ("next", "previous"):
                    self._call("POST", f"/me/player/{action}")
                else:
                    raise SpotifyError("api", f"unknown music action {action!r}")
                self._forget_status()
            out["ok"] = True
        except SpotifyError as e:
            out["code"], out["message"] = e.code, e.message
            log.warning("spotify %s: %s", action, e.message)
        return out

    def _forget_status(self):
        self._status, self._status_at = None, 0.0

    def status(self, max_age: float = STATUS_CACHE_S) -> dict:
        """Connection and what's playing, for the dashboard widget. Cached a few seconds."""
        # while a command waits for a player to open, the last answer is good enough
        if not self._lock.acquire(timeout=0.5):
            return self._status or self._blank_status()
        try:
            if self._status is not None and time.monotonic() - self._status_at < max_age:
                return self._status
            return self._fresh_status()
        finally:
            self._lock.release()

    def _blank_status(self) -> dict:
        return {"configured": self.configured, "connected": self.connected,
                "account": self.data.get("account"), "playing": False, "track": None,
                "artist": None, "image": None, "device": None, "uri": None,
                "progress_ms": None, "duration_ms": None, "error": None, "code": None}

    def _fresh_status(self) -> dict:
        with self._lock:
            st = self._blank_status()
            if self.connected:
                try:
                    r = self._call("GET", "/me/player")
                    if r.status_code == 200 and r.content:
                        p = r.json()
                        item = p.get("item") or {}
                        images = (item.get("album") or {}).get("images") or []
                        st.update(
                            playing=bool(p.get("is_playing")),
                            track=item.get("name"),
                            artist=", ".join(a["name"] for a in item.get("artists", [])) or None,
                            image=images[min(1, len(images) - 1)]["url"] if images else None,
                            device=(p.get("device") or {}).get("name"),
                            uri=item.get("uri"),
                            progress_ms=p.get("progress_ms"),
                            duration_ms=item.get("duration_ms"),
                        )
                except SpotifyError as e:
                    st["error"], st["code"] = e.message, e.code
                    st["connected"] = self.connected
            self._status, self._status_at = st, time.monotonic()
            return st
