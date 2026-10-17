"""scan camset：設定相機曝光上限與 depth preset（Task 7 實作）。"""


def add_parser(sub) -> None:
    p = sub.add_parser("camset", help="設定相機曝光上限與 depth preset")
    p.set_defaults(run=run)


def run(args) -> int:
    raise SystemExit("scan camset 尚未實作")
