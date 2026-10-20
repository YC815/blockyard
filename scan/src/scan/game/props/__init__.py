"""一件一檔的參數化物件（跨域的雷切機、3D 列印機、車床……）：每個模組裡有 parts() 的 dataclass 都自動註冊成家具類型（kind＝類別名）。
寫法照 scan.game.furniture：原點在物件正下方地面、正面朝 +z、單位公尺，parts() 回傳 [(材質名, 網格)]。材質名加物件前綴（lathe_orange），顏色寫在清單的 colors。"""

from __future__ import annotations

import dataclasses
import importlib
import pkgutil


def discover() -> dict:
    kinds = {}
    for m in pkgutil.iter_modules(__path__):
        mod = importlib.import_module(f"{__name__}.{m.name}")
        for name, obj in vars(mod).items():
            if dataclasses.is_dataclass(obj) and isinstance(obj, type) and callable(getattr(obj, "parts", None)) and obj.__module__ == mod.__name__ and obj.__name__ == name:
                kinds[name] = obj
    return kinds
