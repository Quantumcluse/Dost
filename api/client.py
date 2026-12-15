"""Demo script for the API (plan section 9.4): sends 5 typed commands and 2 WAV
files to the running Dost program, then prints the replies.

    python api/client.py                       # the two clips in api/samples
    python api/client.py one.wav two.wav       # your own recordings
    python api/client.py --url http://127.0.0.1:8000

The clips in api/samples are made with the laptop's text-to-speech voice. They only
show that the API works; they are not part of the voice accuracy test.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import requests

SAMPLES = Path(__file__).resolve().parent / "samples"
COMMANDS = [            # the example of each command type in the plan
    "Hi Dost",
    "What is 12 times 7?",
    "What's the weather?",
    "How's the room?",
    "Be happy",
]
TIMEOUT_S = 30


def show(label: str, send) -> bool:
    """Sends one request and prints the reply. False if it failed."""
    print(f"\n> {label}")
    try:
        r = send()
    except requests.RequestException as e:
        print(f"  FAILED: {type(e).__name__}: no reply from the API")
        return False
    if not r.ok:
        print(f"  FAILED: HTTP {r.status_code}: {r.text}")
        return False
    d = r.json()
    print(f"  heard:      {d['heard']}")
    print(f"  command:    {d['command']} (confidence {d['confidence']:.2f})")
    print(f"  answer:     {d['say'] or d['text']}")
    print(f"  face:       {d['face']}")
    if d["response_ms"] is not None:
        print(f"  response:   {d['response_ms']:.0f} ms")
    if d["error"]:
        print(f"  error:      {d['error']}")
    return True


def send_wav(url: str, path: Path):
    with open(path, "rb") as f:
        return requests.post(f"{url}/infer/audio", timeout=TIMEOUT_S,
                             files={"file": (path.name, f, "audio/wav")})


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Dost API demo")
    p.add_argument("wav", nargs="*", type=Path, help="two WAV files (default: api/samples)")
    p.add_argument("--url", default="http://127.0.0.1:8000")
    args = p.parse_args(argv)
    wavs = args.wav or [SAMPLES / "math.wav", SAMPLES / "weather.wav"]
    if len(wavs) != 2:
        p.error("give exactly two WAV files")
    for path in wavs:
        if not path.is_file():
            p.error(f"no such file: {path}")

    ok = [show(text, lambda: requests.post(f"{args.url}/infer/text", json={"text": text},
                                           timeout=TIMEOUT_S))
          for text in COMMANDS]
    ok += [show(path.name, lambda: send_wav(args.url, path)) for path in wavs]

    print(f"\n{sum(ok)} of {len(ok)} requests answered")
    return 0 if all(ok) else 1


if __name__ == "__main__":
    sys.exit(main())
