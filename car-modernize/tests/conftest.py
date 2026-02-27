from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
COMMON_PY_DIR = ROOT_DIR / "libs" / "common_py"
GEN_PY_DIR = ROOT_DIR / "gen" / "python"

if str(COMMON_PY_DIR) not in sys.path:
    sys.path.insert(0, str(COMMON_PY_DIR))

if str(GEN_PY_DIR) not in sys.path:
    sys.path.insert(0, str(GEN_PY_DIR))
