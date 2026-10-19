"""scan 命令列入口。每個子指令一個模組，模組提供 add_parser(sub) 與 run(args)。"""

from __future__ import annotations

import argparse
import importlib

from scan.rtab import ToolMissing

MODULES = ("doctor", "camset", "record", "convert", "rtab", "fuse", "merge", "build", "share", "game")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="scan", description="校園 3D 掃描工具")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in MODULES:
        importlib.import_module(f"scan.{name}").add_parser(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.run(args) or 0)
    except ToolMissing as e:  # 找不到 RTAB-Map 工具：一行中文告訴使用者怎麼辦，不要 traceback
        raise SystemExit(str(e)) from None
