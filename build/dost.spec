# PyInstaller settings for the Dost .exe (plan section 9.6). Run from the repo folder:
#
#   pyinstaller build/dost.spec --noconfirm --distpath dist --workpath build/work
#
# Result (one folder, like --onedir):
#   dist/dost/dost.exe
#   dist/dost/_internal/     libraries
#   dist/dost/app/           config.yaml and intents.yaml, can be edited
#   dist/dost/models/        both AI models, so it works offline
#   dist/dost/data/          database and error log, made on the first run

import shutil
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

a = Analysis(
    [str(ROOT / "app" / "main.py")],
    pathex=[str(ROOT)],
    # kernels comes with transformers and reads a data file when imported
    datas=collect_data_files("faster_whisper") + collect_data_files("kernels"),
    hiddenimports=[
        "sentence_transformers",
        "faster_whisper",
        "ctranslate2",
        "uvicorn.logging",
    ],
    excludes=["streamlit", "pytest"],   # the dashboard runs on its own
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="dost", console=True)
COLLECT(exe, a.binaries, a.datas, name="dost")

# next to the .exe
(OUT / "app").mkdir(exist_ok=True)
for name in ("config.yaml", "intents.yaml", "jokes.yaml", "lines.yaml"):
    shutil.copy2(ROOT / "app" / name, OUT / "app" / name)
for folder, repo in MODELS.items():
    cached = snapshot_download(repo, ignore_patterns=UNUSED)
    shutil.copytree(cached, OUT / "models" / folder, ignore=shutil.ignore_patterns(*UNUSED),
                    dirs_exist_ok=True)
