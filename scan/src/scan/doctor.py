"""scan doctor：相機自檢（Task 7 實作）。"""


def add_parser(sub) -> None:
    p = sub.add_parser("doctor", help="相機自檢")
    p.set_defaults(run=run)


def run(args) -> int:
    raise SystemExit("scan doctor 尚未實作")
