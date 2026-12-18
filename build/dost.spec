# PyInstaller settings for the Dost .exe (plan section 9.6). Run from the repo folder:
#
#   cd web; npm install; npm run build; cd ..
#   python app/get_voice.py          (without it the .exe uses the Windows voice)
#   pyinstaller build/dost.spec --noconfirm --distpath dist --workpath build/work
#
# Result (one folder, like --onedir):
#   dist/dost/dost.exe
#   dist/dost/_internal/     libraries
#   dist/dost/app/           config.yaml and intents.yaml, can be edited
#   dist/dost/web/           the interface
#   dist/dost/models/        the AI models, so it works offline
#   dist/dost/data/          database, settings and error log, made on the first run
#
# With his own voice inside, the folder contains phonemizer and eSpeak NG (GPL 3). Using it
# yourself is fine. Before giving it to others, read "Licence" in docs/V3_STATUS.md.

import shutil
from importlib.util import find_spec
from pathlib import Path

from huggingface_hub import snapshot_download
from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH).parent
OUT = Path(DISTPATH) / "dost"

# folder names match intent.model and stt.model in app/config.yaml
MODELS = {
    "all-MiniLM-L6-v2": "sentence-transformers/all-MiniLM-L6-v2",
    "base.en": "Systran/faster-whisper-base.en",
}
UNUSED = ["onnx/*", "openvino/*", "*.h5", "*.ot", "*.bin.index*", "pytorch_model.bin", "*.py"]

VOICE = ROOT / "models" / "kitten-nano-0.8"
PAGE = ROOT / "web" / "dist"
if not (PAGE / "index.html").is_file():
    raise SystemExit("Build the interface first: cd web, npm install, npm run build")

extra = []
if VOICE.is_dir() and find_spec("phonemizer"):
    extra = [d for p in ("espeakng_loader", "phonemizer") for d in collect_data_files(p)]

a = Analysis(
    [str(ROOT / "app" / "main.py")],
    pathex=[str(ROOT)],
    # kernels comes with transformers and reads a data file when imported
    datas=collect_data_files("faster_whisper") + collect_data_files("kernels") + extra,
    hiddenimports=[
        "sentence_transformers",
        "faster_whisper",
        "ctranslate2",
        "uvicorn.logging",
        "soundcard",                    # imported inside the beat thread (app/beat.py)
        *(["phonemizer.backend.espeak.wrapper", "espeakng_loader"] if extra else []),
    ],
    excludes=["streamlit", "pytest"],   # the dashboard runs on its own
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="dost", console=False)      # it has a window
COLLECT(exe, a.binaries, a.datas, name="dost")

# next to the .exe
(OUT / "app").mkdir(exist_ok=True)
for name in ("config.yaml", "intents.yaml", "jokes.yaml", "lines.yaml"):
    shutil.copy2(ROOT / "app" / name, OUT / "app" / name)
shutil.copytree(PAGE, OUT / "web", dirs_exist_ok=True)
if extra:
    shutil.copytree(VOICE, OUT / "models" / VOICE.name, dirs_exist_ok=True)
for folder, repo in MODELS.items():
    cached = snapshot_download(repo, ignore_patterns=UNUSED)
    shutil.copytree(cached, OUT / "models" / folder, ignore=shutil.ignore_patterns(*UNUSED),
                    dirs_exist_ok=True)
