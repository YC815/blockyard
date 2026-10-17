"""用 sudo 跑的指令寫出的檔案會變成 root 擁有；結束前還給原本的使用者。"""

from __future__ import annotations

import os
from pathlib import Path


def chown_back(path: Path) -> None:
    uid = os.environ.get("SUDO_UID")
    if os.geteuid() != 0 or not uid or not Path(path).exists():
        return
    gid = int(os.environ.get("SUDO_GID", uid))
    for p in [Path(path), *Path(path).rglob("*")]:
        os.chown(p, int(uid), gid, follow_symlinks=False)
