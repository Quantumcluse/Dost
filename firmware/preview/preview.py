"""Draws the real firmware faces on this computer, without a board.

Compiles firmware/dost/faces.cpp with the real U8g2 drawing code and a few stand-ins for
Arduino, and saves the frames as pictures. This checks what would be drawn. It is not a test
of the physical screen.

    pip install ziglang pillow          (a C++ compiler in a Python package)
    python firmware/preview/preview.py <folder of the U8g2 library> <folder for the pictures>
"""

import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
SHOTS = [("neutral", "", 0, 20), ("happy", "Hi!", 0, 1), ("happy", "12 x 7 = 84", 2000, 2),
         ("sad", "", 0, 1), ("sleepy", "gonna take a nap...", 0, 1), ("confused", "", 0, 1),
         ("hot", "28.4C", 0, 1), ("listening", "", 0, 1), ("offline", "", 0, 1), ("angry", "", 0, 1),
         ("music", "", 0, 4), ("joke", "Why did the robot fail its driving test?", 0, 1),
         ("laugh", "Hard drive.", 0, 1), ("smug", "", 0, 2), ("curious", "", 0, 1),
         ("thinking", "", 0, 2), ("love", "", 0, 2), ("smug", "", 2000, 2),
         # Saathi, the study personality
         ("transform", "", 0, 2), ("saathi", "Saathi mode", 0, 1), ("saathi_read", "", 0, 5),
         ("saathi_think", "", 0, 2), ("saathi_write", "", 0, 3), ("saathi_smug", "Ask Dost", 0, 4),
         ("saathi_shock", "1/8 Quiz DS tmrw", 0, 1), ("saathi_smug", "", 2000, 2)]


def build(u8g2: Path, out: Path) -> Path:
    exe, objects = out / "preview.exe", out / "objects"
    objects.mkdir(parents=True, exist_ok=True)
    zig = [sys.executable, "-m", "ziglang"]
    csrc = u8g2 / "src" / "clib"
    if not list(objects.glob("*.o")):
        for part in sorted(csrc.glob("*.c")):
            subprocess.run([*zig, "cc", "-c", "-O1", "-w", str(part), "-o",
                            str(objects / f"{part.stem}.o")], check=True)
    subprocess.run([*zig, "c++", "-O1", "-w", "-fno-sanitize=all", f"-I{HERE}", f"-I{csrc}",
                    str(HERE / "main.cpp"), str(HERE.parent / "dost" / "faces.cpp"),
                    *map(str, objects.glob("*.o")), "-o", str(exe)], check=True)
    return exe


def frames(exe: Path, face: str, text: str, talk: int, seconds: int):
    lines = subprocess.run([str(exe), face, text, str(talk), str(seconds)], check=True,
                           capture_output=True, text=True).stdout.splitlines()
    for i in range(0, len(lines), 65):
        picture = Image.new("L", (128, 64))
        picture.putdata([255 if c == "#" else 0 for row in lines[i + 1:i + 65] for c in row])
        yield int(lines[i]), picture


def main():
    u8g2, out = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
    exe = build(u8g2, out)
    rows = []
    for shot in SHOTS:
        got = list(frames(exe, *shot))
        picks = got[:6] if len(got) <= 6 else [got[k] for k in (0, 2, len(got) // 4, len(got) // 2,
                                                          3 * len(got) // 4, len(got) - 1)]
        print(f"{shot[0]:10} {len(got)} frames")
        rows.append([p for _, p in picks])
    sheet = Image.new("L", (6 * 264 + 8, len(rows) * 136 + 8), 70)
    for y, row in enumerate(rows):
        for x, p in enumerate(row):
            sheet.paste(p.resize((256, 128), Image.NEAREST), (8 + x * 264, 8 + y * 136))
    sheet.save(out / "faces.png")
    print(out / "faces.png")


if __name__ == "__main__":
    main()
