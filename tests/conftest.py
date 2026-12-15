import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def cfg():
    with open(ROOT / "app" / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)
