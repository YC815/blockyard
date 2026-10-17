"""scan build：RTAB-Map 匯出 → 遊戲資產（Task 10 實作）。"""


def add_parser(sub) -> None:
    p = sub.add_parser("build", help="RTAB-Map 匯出 → 遊戲資產")
    p.set_defaults(run=run)


def run(args) -> int:
    raise SystemExit("scan build 尚未實作")
