"""scan convert：備援資料轉成 RTAB-Map 輸入（Task 8 實作）。"""


def add_parser(sub) -> None:
    p = sub.add_parser("convert", help="備援資料轉成 RTAB-Map 輸入")
    p.set_defaults(run=run)


def run(args) -> int:
    raise SystemExit("scan convert 尚未實作")
