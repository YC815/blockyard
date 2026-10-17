"""scan rtab：RTAB-Map 命令列包裝（Task 9 實作）。"""


def add_parser(sub) -> None:
    p = sub.add_parser("rtab", help="RTAB-Map 命令列包裝")
    p.set_defaults(run=run)


def run(args) -> int:
    raise SystemExit("scan rtab 尚未實作")
