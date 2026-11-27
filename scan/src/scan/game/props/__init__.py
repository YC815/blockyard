"""一件一檔的參數化物件（跨域的雷切機、3D 列印機、車床……）：每個模組裡有 parts() 的 dataclass 都自動註冊成家具類型（kind＝類別名）。
寫法照 scan.game.furniture：原點在物件正下方地面、正面朝 +z、單位公尺，parts() 回傳 [(材質名, 網格)]。材質名加物件前綴（lathe_orange），顏色寫在清單的 colors。"""

from __future__ import annotations

import dataclasses
import importlib
import importlib.util
import pkgutil
from pathlib import Path


def discover() -> dict:
    kinds = {}
    for m in pkgutil.iter_modules(__path__):
        kinds.update(_classes(importlib.import_module(f"{__name__}.{m.name}")))
    return kinds


def _classes(mod) -> dict:
    return {name: obj for name, obj in vars(mod).items()
            if dataclasses.is_dataclass(obj) and isinstance(obj, type) and callable(getattr(obj, "parts", None))
            and obj.__module__ == mod.__name__ and obj.__name__ == name}


_loaded: dict[Path, dict] = {}


def project_of(path: Path) -> Path | None:
    """往上找有 project.json 的資料夾（data/projects/<專案>/）。"""
    for p in [Path(path).resolve(), *Path(path).resolve().parents]:
        if (p / "project.json").exists():
            return p
    return None


def load_project(path: Path) -> dict:
    """專案自己的家具程式：<專案>/家具/*.py，寫法同這個資料夾；專案整包帶走時家具跟著走。每個專案只載一次。"""
    proj = project_of(path)
    if proj is None:
        return {}
    if proj not in _loaded:
        kinds = {}
        for f in sorted((proj / "家具").glob("*.py")):
            spec = importlib.util.spec_from_file_location(f"scan_project_props.{abs(hash(proj))}.{f.stem}", f)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            kinds.update(_classes(mod))
        _loaded[proj] = kinds
    return _loaded[proj]
