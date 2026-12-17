"""docs/openapi.json is what the interface's types are made from. After changing a route:
    python tests/test_openapi.py          and then, in web:  npm run types"""

import json
from pathlib import Path
from types import SimpleNamespace

from api.server import create_app

FILE = Path(__file__).resolve().parent.parent / "docs" / "openapi.json"


def current() -> str:
    app = create_app(SimpleNamespace(cfg={"api": {"port": 8000}}))
    return json.dumps(app.openapi(), indent=1, ensure_ascii=False) + "\n"


def test_the_saved_description_is_current():
    assert json.loads(current()) == json.loads(FILE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    FILE.write_text(current(), encoding="utf-8", newline="\n")
