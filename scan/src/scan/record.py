"""scan record：備援錄影（Task 6 實作）。"""


def add_parser(sub) -> None:
    p = sub.add_parser("record", help="備援錄影")
    p.set_defaults(run=run)


def run(args) -> int:
    raise SystemExit("scan record 尚未實作")
