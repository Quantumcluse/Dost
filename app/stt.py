"""Speech-to-text (plan section 8, step 1). Owner: Saad.

PART 2 PLACEHOLDER: not built yet. Keep this exact signature (docs/contracts.md).
To build: faster-whisper base.en on the CPU (compute_type="int8", beam_size=1),
initial_prompt="Dost, weather, plus, minus, times, divided by, happy, sad, sleepy",
clean the sound first, and return "" for an almost silent clip.
"""


def transcribe(audio) -> str:
    """audio: path to a WAV file, or raw 16-bit mono PCM bytes at 16000 Hz.
    Returns the words heard, or "" if the clip is almost silent."""
    raise NotImplementedError("stt.transcribe() is built in Part 2")
