"""scan doctor：出發前相機自檢。逐項 [PASS]/[FAIL]，第一個 FAIL 之後都 [SKIP]。"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from scan.d2c import DepthAligner, undistort, undistort_maps
from scan.frames import FrameBundle
from scan.health import _run, parse_pmset_batt
from scan.owner import chown_back
from scan.paths import DATA
from scan.preview import depth_colormap


class CheckFailed(Exception):
    pass


@dataclass
class Ctx:
    out: Path
    fake: Path | None
    seconds: float = 10.0
    write_test_mb: int = 256
    report: dict = field(default_factory=dict)
    cam: object | None = None
    calib: object | None = None
    last: FrameBundle | None = None


def run_checks(checks, ctx, echo=print) -> bool:
    failed = False
    for name, fn in checks:
        if failed:
            echo(f"[SKIP] {name}")
            continue
        try:
            echo(f"[PASS] {name}：{fn(ctx)}")
        except CheckFailed as e:
            echo(f"[FAIL] {name}：{e}")
            failed = True
        except Exception as e:
            echo(f"[FAIL] {name}：{type(e).__name__}: {e}")
            failed = True
    return not failed


def check_sdk(ctx: Ctx) -> str:
    from scan import orbbec

    if orbbec.ob is None:
        raise CheckFailed("pyorbbecsdk2 沒裝：cd scan && uv sync")
    if orbbec.needs_sudo():
        raise CheckFailed(f"沒有用 root 執行。{orbbec.SUDO_HINT}")
    ctx.report["sdk"] = orbbec.ob.get_version()
    return f"SDK {ctx.report['sdk']}，root 執行"


def _firmware_tuple(s: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", s)[:3])


def check_device(ctx: Ctx) -> str:
    from scan import orbbec

    ob = orbbec.ob
    try:
        p = ob.Pipeline()
        dev = p.get_device()
    except Exception as e:
        raise CheckFailed(f"找不到相機：{e}（換 USB3 線或孔、剛插上等 30 秒、{orbbec.BUSY_HINT}）")
    i = dev.get_device_info()
    d = {
        "name": i.get_name(),
        "serial": i.get_serial_number(),
        "firmware": i.get_firmware_version(),
        "connection": i.get_connection_type(),
        "pid": hex(i.get_pid()),
    }
    ctx.report["device"] = d  # 先記下來：後面列 profile 失敗的話，部分報告也要認得出是哪一台
    color_list = p.get_stream_profile_list(ob.OBSensorType.COLOR_SENSOR)
    depth_list = p.get_stream_profile_list(ob.OBSensorType.DEPTH_SENSOR)
    hw = {}
    for fmt in (ob.OBFormat.RGB, ob.OBFormat.MJPG, ob.OBFormat.YUYV):
        try:
            cp = color_list.get_video_stream_profile(640, 480, fmt, 30)
            hw[fmt.name] = orbbec.video_profiles(p.get_d2c_depth_profile_list(cp, ob.OBAlignMode.HW_MODE))
        except Exception as e:
            hw[fmt.name] = f"沒有：{e}"
    rgb = orbbec.rgb_profiles(color_list)
    ctx.report.update(
        profiles={"color": orbbec.video_profiles(color_list), "depth": orbbec.video_profiles(depth_list)},
        hw_d2c_color_640x480=hw,
        rgb_profiles=rgb,
        presets=orbbec.presets(dev),
        color_ae_max=orbbec.color_ae_max(dev),
    )
    del p, dev
    if not d["connection"].upper().startswith("USB3"):
        raise CheckFailed(f"連線是 {d['connection']}，要 USB3（換線或換孔）")
    note = "（韌體低於 1.2.20，建議更新）" if _firmware_tuple(d["firmware"]) < (1, 2, 20) else ""
    rgb_text = f"有（{', '.join(rgb)}）" if rgb else "沒有"  # RTAB-Map 的 Orbbec 驅動要 RGB
    return f"{d['name']}，序號 {d['serial']}，韌體 {d['firmware']}{note}，{d['connection']}，RTAB-Map 要的 RGB：{rgb_text}"


def check_stream(ctx: Ctx) -> str:
    if ctx.fake:
        from scan.fakecam import FakeCamera

        cam = FakeCamera(ctx.fake, speed=1.0)
    else:
        from scan.orbbec import OrbbecCamera

        cam = OrbbecCamera()
    ctx.cam = cam
    ctx.calib, _info, settings = cam.open()
    ctx.report["stream_settings"] = settings
    t0 = time.monotonic()
    n = accel = gyro = backwards = 0
    prev = first_dev = None
    gaps_ms = []
    while time.monotonic() - t0 < ctx.seconds:
        b = cam.read(500)
        a, g = cam.drain_imu()
        accel, gyro = accel + len(a), gyro + len(g)
        if b is None:
            if cam.finished:
                break
            continue
        n += 1
        ctx.last = b
        if first_dev is None:
            first_dev = b.color.dev_us
        if prev is not None and b.color.dev_us <= prev:
            backwards += 1
        prev = b.color.dev_us
        gaps_ms.append(abs(b.color.dev_us - b.depth.dev_us) / 1000)
    elapsed = max(time.monotonic() - t0, 1e-6)
    # fps 用裝置時間戳算：用牆鐘的話，第一幀之前的啟動延遲（真相機約 1–2 秒）也算進去，30 fps 會被誤判成 24 fps
    span_s = (prev - first_dev) / 1e6 if n >= 2 else 0.0
    fps = (n - 1) / span_s if span_s > 0 else 0.0
    ctx.report["stream"] = {
        "frames": n,
        "seconds": round(elapsed, 2),
        "fps": round(fps, 2),
        "accel_hz": round(accel / elapsed, 1),
        "gyro_hz": round(gyro / elapsed, 1),
        "color_depth_gap_ms_median": float(np.median(gaps_ms)) if gaps_ms else None,
        "timestamp_backwards": backwards,
    }
    if n == 0:
        reason = getattr(cam, "skip_reason", None)  # 相機有跳過格式不對的幀就說原因
        raise CheckFailed(f"{ctx.seconds:.0f} 秒內沒拿到任何完整幀" + (f"（{reason}）" if reason else ""))
    if backwards:
        raise CheckFailed(f"時間戳倒退 {backwards} 次")
    if not ctx.fake and fps < 25:
        raise CheckFailed(f"只有 {fps:.1f} fps（USB2？CPU 太忙？）")
    if not ctx.fake and gyro / elapsed < 50:
        raise CheckFailed(f"IMU 只有 {gyro / elapsed:.0f} Hz（{settings.get('imu')}）")
    s = ctx.report["stream"]
    return f"{s['fps']} fps，IMU {s['accel_hz']}/{s['gyro_hz']} Hz，color/depth 時間差中位數 {s['color_depth_gap_ms_median']:.1f} ms"


def check_calib(ctx: Ctx) -> str:
    c = ctx.calib
    ctx.report["calib"] = c.to_dict()
    t_mm = float(np.linalg.norm(c.depth_to_color.t) * 1000)
    if not ctx.fake and not 5 <= t_mm <= 100:
        raise CheckFailed(f"depth→color 平移 {t_mm:.1f} mm 不合理（應在 5–100 mm）")
    if not ctx.fake and (c.accel_to_color is None or c.gyro_to_color is None):
        raise CheckFailed("拿不到 IMU 外參")
    ci = c.color.intrinsics
    fov = 2 * math.degrees(math.atan(ci.width / 2 / ci.fx))
    # 印 SDK 回報的畸變模型名稱（週一靠它判斷；INVERSE／MODIFIED_BROWN_CONRADY 我們沒有支援）。假相機沒有就用 calib 裡的
    s = ctx.report.get("stream_settings", {})
    cm = s.get("color_distortion_model", c.color.distortion.model)
    dm = s.get("depth_distortion_model", c.depth.distortion.model)
    return f"color {ci.width}x{ci.height}、fx {ci.fx:.1f}（水平 FOV {fov:.0f}°、畸變 color {cm}／depth {dm}），depth→color 平移 {t_mm:.1f} mm"


def check_disk(ctx: Ctx) -> str:
    ctx.out.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(ctx.out).free / 1e9
    path = ctx.out / "write-test.bin"
    chunk = os.urandom(1 << 20)
    t0 = time.monotonic()
    with path.open("wb") as f:
        for _ in range(ctx.write_test_mb):
            f.write(chunk)
        f.flush()
        os.fsync(f.fileno())
    mbps = ctx.write_test_mb / max(time.monotonic() - t0, 1e-6)
    path.unlink()
    battery = parse_pmset_batt(_run(["pmset", "-g", "batt"]))
    ctx.report["disk"] = {"free_gb": round(free, 1), "write_mb_s": round(mbps), "battery": battery}
    if free < 50:
        raise CheckFailed(f"磁碟只剩 {free:.0f} GB（備援錄影一小時約 40–60 GB）")
    if mbps < 50:
        raise CheckFailed(f"寫入只有 {mbps:.0f} MB/s")
    return f"剩 {free:.0f} GB，寫入 {mbps:.0f} MB/s，電量 {battery or '?'}"


def write_report(ctx: Ctx) -> None:
    (ctx.out / "device.json").write_text(json.dumps(ctx.report, indent=2, ensure_ascii=False, default=str))


def check_snapshot(ctx: Ctx) -> str:
    b, c = ctx.last, ctx.calib
    bgr = cv2.imdecode(np.frombuffer(b.color_jpeg, np.uint8), cv2.IMREAD_COLOR)
    bgr = undistort(bgr, undistort_maps(c.color.intrinsics, c.color.distortion))
    aligned = DepthAligner(c.depth, c.depth_to_color, c.color.intrinsics)(b.depth_mm)
    overlay = cv2.addWeighted(bgr, 0.5, depth_colormap(aligned), 0.5, 0)
    cv2.imwrite(str(ctx.out / "doctor.png"), overlay)
    write_report(ctx)
    valid = np.count_nonzero(aligned) / aligned.size
    return f"已存 doctor.png（對齊後有效深度 {valid:.0%}，請看彩色與深度邊緣有沒有對齊）與 device.json"


REAL_CHECKS = [
    ("SDK 與權限", check_sdk),
    ("找到相機", check_device),
    ("串流", check_stream),
    ("校正參數", check_calib),
    ("磁碟與電量", check_disk),
    ("快照與裝置報告", check_snapshot),
]
FAKE_CHECKS = [
    ("串流", check_stream),
    ("校正參數", check_calib),
    ("磁碟與電量", check_disk),
    ("快照與裝置報告", check_snapshot),
]


def add_parser(sub) -> None:
    p = sub.add_parser("doctor", help="出發前相機自檢（Orbbec 要 sudo）")
    p.add_argument("--fake", type=Path, help="用 TUM 資料夾模擬相機（測試用）")
    p.add_argument("--out", type=Path, default=DATA / "doctor", help="報告輸出資料夾（預設 data/doctor）")
    p.add_argument("--seconds", type=float, default=10.0, help="串流測幾秒")
    p.add_argument("--write-test-mb", type=int, default=256, help="磁碟寫入測試大小")
    p.set_defaults(run=run)


def save_partial_report(ctx: Ctx) -> None:
    """有項目沒過時最後的「快照與裝置報告」不會跑；先把已收集到的資訊（profile 清單、串流設定…）存下來，方便回報。"""
    try:
        write_report(ctx)
    except OSError as e:
        print(f"device.json 存不下來：{e}")
        return
    print(f"已收集到的資訊存在 {ctx.out / 'device.json'}")


def run(args) -> int:
    ctx = Ctx(out=args.out, fake=args.fake, seconds=args.seconds, write_test_mb=args.write_test_mb)
    ctx.out.mkdir(parents=True, exist_ok=True)
    for stale in ("doctor.png", "device.json"):  # 上一次的結果不能跟這一次的混在一起（例如這次只有部分報告，卻放著舊快照）
        (ctx.out / stale).unlink(missing_ok=True)
    try:
        ok = run_checks(FAKE_CHECKS if args.fake else REAL_CHECKS, ctx)
        if not ok and ctx.report:
            save_partial_report(ctx)
    finally:
        if ctx.cam is not None:
            ctx.cam.close()
        chown_back(ctx.out)
    print("全部通過，可以出發。" if ok else "有項目沒過：照上面的訊息處理後再跑一次。")
    return 0 if ok else 1
