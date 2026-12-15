"""The laptop speaks the answers (plan section 1), because Dost has no speaker.

Contract: speak(text) -> None
"""

from __future__ import annotations

import logging
import sys
import threading

log = logging.getLogger("dost.speak")

_lock = threading.Lock()    # one sentence at a time


def speak(text: str) -> None:
    """Laptop reads the text aloud. Returns when it has finished; a failure (no
    voice, no speakers) is logged and never raised."""
    if not text or not text.strip():
        return
    with _lock:
        try:
            _say(text)
        except Exception as e:  # noqa: BLE001 - the answer is still on Dost's screen
            log.warning("could not speak: %s", e)


def _say(text: str) -> None:
    import pyttsx3

    windows = sys.platform == "win32"
    if windows:
        import pythoncom            # comes with pyttsx3; each thread must do this

        pythoncom.CoInitialize()
    engine = None
    try:
        engine = pyttsx3.init()
        engine.say(text)
        engine.runAndWait()
    finally:
        if engine is not None:
            engine.stop()
            del engine              # released before COM is closed
        if windows:
            pythoncom.CoUninitialize()
