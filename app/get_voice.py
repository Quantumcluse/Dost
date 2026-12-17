"""Downloads Dost's own voice (Kitten TTS nano 0.8, 60 MB, Apache 2.0) into models/. Needed
once; without it Dost uses the Windows voice.

    python app/get_voice.py
"""

from pathlib import Path

REPO = "KittenML/kitten-tts-nano-0.8-fp32"
TARGET = Path(__file__).resolve().parent.parent / "models" / "kitten-nano-0.8"


def main():
    from huggingface_hub import snapshot_download

    snapshot_download(REPO, local_dir=TARGET, ignore_patterns=[".gitattributes"])
    print(f"Dost's voice is in {TARGET}. Start Dost again to hear it.")


if __name__ == "__main__":
    main()
