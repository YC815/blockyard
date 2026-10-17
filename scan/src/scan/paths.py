"""repo 與 data 資料夾位置。data/ 不進 git；SCAN_DATA_DIR 可以換到別的地方。"""

from __future__ import annotations

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DATA = Path(os.environ.get("SCAN_DATA_DIR", REPO / "data"))
