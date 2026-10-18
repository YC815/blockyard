"""scan camset：設定彩色曝光上限、depth preset 後離開。設定會不會保留給下一個開相機的程式（例如 RTAB-Map），要用 doctor 實測。"""

from __future__ import annotations

from scan.frames import CameraError


def add_parser(sub) -> None:
    p = sub.add_parser("camset", help="設定相機曝光上限與 depth preset（要 sudo）")
    p.add_argument("--ae-max-ratio", type=float, help="彩色自動曝光上限 = 預設 × 比例，例如 0.3")
    p.add_argument("--preset", help="depth preset 名稱，例如 Default、High Accuracy")
    p.set_defaults(run=run)


def run(args) -> int:
    from scan import orbbec

    if orbbec.ob is None:
        print("pyorbbecsdk2 沒裝：cd scan && uv sync")
        return 2
    try:
        p = orbbec.ob.Pipeline()
        dev = p.get_device()
    except Exception as e:
        print(f"找不到相機：{e}{orbbec.hint()}")
        return 2
    if args.preset:
        try:
            orbbec.load_preset(dev, args.preset)
        except CameraError as e:
            print(e)
            return 2
    if args.ae_max_ratio:
        r = orbbec.set_color_ae_max(dev, args.ae_max_ratio)
        if "set" not in r:  # 不支援、唯讀、或設定時丟了例外：不能印成「已設定」
            print("曝光上限沒設成功：", r)
            return 2
        print("已設定曝光上限：", r)
    print("曝光上限：", orbbec.color_ae_max(dev))
    print("depth preset：", orbbec.presets(dev))
    return 0
