"""scan rtab：RTAB-Map 命令列工具包裝（找工具、帶參數、產生 ini）。參數單一來源是 rtabmap/params.toml。"""

from __future__ import annotations

import configparser
import os
import shutil
import sqlite3
import subprocess
import tempfile
import tomllib
from pathlib import Path

import numpy as np
from scipy.ndimage import median_filter

from scan.imu import gravity_errors, gravity_rotation, optical_to_base, ups_optical_any
from scan.meshio import load_poses
from scan.paths import DATA, REPO
from scan.rawfmt import SegmentReader

PARAMS_FILE = REPO / "rtabmap" / "params.toml"
LIVE_HOME = DATA / "rtabmap_home"
TOOL_DIRS = (
    Path("/Applications/RTABMap.app/Contents/bin"),
    Path("/Applications/RTABMap.app/Contents/MacOS"),
    Path("/opt/homebrew/bin"),
)
KSRC_RGBD_IMAGES = 7


class ToolMissing(RuntimeError):
    pass


def find_tool(name: str, dirs=TOOL_DIRS) -> Path:
    for d in dirs:
        p = Path(d) / name
        if p.exists():
            return p
    found = shutil.which(name)
    if found:
        return Path(found)
    raise ToolMissing(f"找不到 {name}：安裝 RTAB-Map 0.23.8（見 rtabmap/README.md）或 brew install rtabmap")


def tool_env(tool, headless: bool = True) -> dict[str, str]:
    """RTAB-Map app 內附的命令列工具沒修好函式庫路徑，強制改用 app 內附的 Frameworks 與 Qt 外掛。"""
    env = dict(os.environ)
    p = Path(tool).resolve()
    contents = next((q for q in p.parents if q.name == "Contents" and q.parent.suffix == ".app"), None)
    if contents is not None:
        env["DYLD_LIBRARY_PATH"] = str(contents / "Frameworks")
        env["DYLD_FRAMEWORK_PATH"] = str(contents / "Frameworks")
        env["QT_PLUGIN_PATH"] = str(contents / "PlugIns")
    if headless:
        env["QT_QPA_PLATFORM"] = "offscreen"
    return env


def load_params(path: Path = PARAMS_FILE) -> dict:
    return tomllib.loads(Path(path).read_text())


def core_args(params: dict, extra: dict | None = None) -> list[str]:
    out = []
    for k, v in {**params.get("core", {}), **(extra or {})}.items():
        out += [f"--{k}", str(v)]
    return out


def write_ini(path: Path, sections: dict[str, dict[str, str]]) -> None:
    """把 sections 寫進 QSettings 格式的 ini：只更新給定的 key，其他設定原樣保留。"""
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    path = Path(path)
    if path.exists():
        cp.read(path)
    for section, values in sections.items():
        if not cp.has_section(section):
            cp.add_section(section)
        for k, v in values.items():
            cp.set(section, k, str(v))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        cp.write(f, space_around_delimiters=False)


def images_camera(dataset: Path) -> dict[str, str]:
    """RTAB-Map「RGB-D Images」來源的 [Camera] 設定，對應 scan convert 的輸出。"""
    d = Path(dataset).resolve()
    return {
        "type": "0",
        "rgbd\\driver": str(KSRC_RGBD_IMAGES),
        "imgRate": "0",
        "RGBDImages\\path_rgb": str(d / "rgb_sync"),
        "RGBDImages\\path_depth": str(d / "depth_sync"),
        "RGBDImages\\scale": "1",
        "Images\\filenames_as_stamps": "true",
        # 不照時間戳記的間隔播放、讀完就送：跨域 3296 幀從 229 秒變 16 秒，時間戳記照樣取自檔名
        "Images\\sync_stamps": "false",
        "calibrationName": str(d / "calibration.yaml"),
    }


def _run(cmd: list, headless: bool = True) -> int:
    cmd = [str(c) for c in cmd]
    print("$ " + " ".join(cmd), flush=True)
    return subprocess.run(cmd, env=tool_env(cmd[0], headless)).returncode


def run_live_ini(args) -> int:
    ini = LIVE_HOME / ".rtabmap" / "rtabmap.ini"
    write_ini(ini, {"Camera": load_params()["live_camera"]})
    print(ini)
    return 0


def run_core_args(args) -> int:
    extra = {"Rtabmap/WorkingDirectory": str(args.working_dir)} if args.working_dir else None
    print("\n".join(core_args(load_params(), extra)))
    return 0


def _count_images(folder: Path) -> int:
    if not folder.is_dir():
        return 0
    return sum(1 for f in folder.iterdir() if f.is_file() and not f.name.startswith("."))


def _check_images_dataset(dataset: Path) -> None:
    """RGB-D Images 來源初始化失敗時，無視窗的 dataRecorder 會卡死在看不見的對話框，所以先在這裡擋掉。"""
    if "," in str(dataset) or ";" in str(dataset):  # write_ini 不替值加引號；QSettings 讀到沒引號的逗號（清單分隔）或分號（註解）會把路徑讀壞
        raise SystemExit(f"{dataset} 的路徑含有逗號或分號，RTAB-Map 讀了會卡住：把這個資料夾（或上層資料夾）改名")
    if not (dataset / "calibration.yaml").is_file():
        raise SystemExit(f"{dataset} 裡沒有 calibration.yaml：先跑 scan convert")
    counts = {}
    for name in ("rgb_sync", "depth_sync"):
        counts[name] = _count_images(dataset / name)
        if counts[name] == 0:
            raise SystemExit(f"{dataset} 裡沒有 {name}/ 或裡面是空的：先跑 scan convert")
    if counts["rgb_sync"] != counts["depth_sync"]:
        raise SystemExit(f"rgb_sync/ 有 {counts['rgb_sync']} 張、depth_sync/ 有 {counts['depth_sync']} 張，數量要一樣：重新跑 scan convert")


# 關鍵幀的重力方向（前後 5 幀取中位數）和整體差超過這個角度，代表軌跡在那裡轉歪了。
# 實測：跨域正常 ≤ 6°；跨域小空間有一段轉歪 21–22°；補了重力連線後兩者都 ≤ 7°
BEND_WARN_DEG = 10.0
GRAVITY_SIGMA = 0.1  # 弧度：0.3（RTAB-Map 預設）只把 22° 拉到 11°，0.1 拉到 7°
GRAVITY_LINK = 9  # RTAB-Map Link::kGravity：自己連自己，transform 是 base_link 在 z 朝上世界的姿態


def _runs(times, mask, min_len_s: float = 3.0) -> list[tuple[float, float]]:
    """mask 連續為真、長度至少 min_len_s 秒的時間區段。"""
    out, start = [], None
    for t, m in zip(list(times) + [None], list(mask) + [False]):
        if m and start is None:
            start = t
        elif not m and start is not None:
            if prev - start >= min_len_s:
                out.append((start, prev))
            start = None
        prev = t
    return out


def add_gravity_links(db: Path, segs) -> int:
    """依每個節點當下的 IMU，幫 RTAB-Map db 補上重力連線（先刪掉舊的）。回傳補了幾條。
    segs：一段或多段錄影（合併過的 db）；每個節點用時間對得上的那一段。
    只加在關鍵幀（weight ≠ −1）：中間幀一秒 15 張、只靠前後幀連著，走路時的加速度讓每張的上方各偏幾度，
    逐張拉會把相鄰幀拉開，TSDF 融合出兩層地板（跨域：全部幀都加 11.4% 的地板格有兩層，只加關鍵幀 2.2%）。
    RTAB-Map 讀影像資料夾時不會讀 IMU，所以自己補；最佳化（Optimizer/GravitySigma）會讓每一幀的上方對準重力，
    跨域小空間的軌跡轉歪從 22° 降到 7°。"""
    con = sqlite3.connect(db)
    try:
        nodes = con.execute("SELECT id, stamp FROM Node WHERE weight <> -1").fetchall()
        ups = optical_to_base(ups_optical_any(segs, [st for _, st in nodes]))
        info = np.eye(6, dtype=np.float64).tobytes()
        con.execute("DELETE FROM Link WHERE type = ?", (GRAVITY_LINK,))
        n = 0
        for (nid, _), up in zip(nodes, ups):
            if np.isnan(up[0]):
                continue
            T = np.hstack([gravity_rotation(up), np.zeros((3, 1))]).astype(np.float32)  # 3×4、float32、row-major，同 Link.transform
            con.execute(
                "INSERT INTO Link (from_id, to_id, type, information_matrix, transform) VALUES (?, ?, ?, ?, ?)",
                (nid, nid, GRAVITY_LINK, info, T.tobytes()),
            )
            n += 1
        con.commit()
        return n
    finally:
        con.close()


def run_gravity(args) -> int:
    if not args.db.exists():
        raise SystemExit(f"找不到 {args.db}")
    n = add_gravity_links(args.db, [SegmentReader(r) for r in args.raw])
    print(f"補了 {n} 條重力連線")
    return 0


def disconnected_segments(db: Path) -> list[tuple[float, float, int]]:
    """跟丟後另開、又沒有跨段閉環接回第一段的地圖段（Node.map_id）：(開始秒, 結束秒, 關鍵幀數)，秒數從第一個節點起算。
    rtabmap-export 只匯出跟第一段相連的部分，所以這些段不會疊錯位置，但那一塊會缺。相隔 3 秒內的合併成一段回報（關鍵幀約每秒一個）。"""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        nodes = con.execute("SELECT id, map_id, stamp, weight FROM Node").fetchall()
        cross = con.execute(
            "SELECT a.map_id, b.map_id FROM Link l JOIN Node a ON a.id = l.from_id JOIN Node b ON b.id = l.to_id"
            " WHERE a.map_id <> b.map_id"
        ).fetchall()
    finally:
        con.close()
    if not nodes:
        return []
    parent = {m: m for _, m, _, _ in nodes}

    def find(m):
        while parent[m] != m:
            parent[m] = parent[parent[m]]
            m = parent[m]
        return m

    for ma, mb in cross:
        parent[find(ma)] = find(mb)
    root = find(min(nodes)[1])
    t0 = min(st for _, _, st, _ in nodes)
    out: list[list] = []
    # 回報的是關鍵幀數（中間幀 weight −1 不算）
    for st in sorted(st - t0 for _, m, st, w in nodes if find(m) != root and w != -1):
        if out and st - out[-1][1] <= 3.0:
            out[-1][1] = st
            out[-1][2] += 1
        else:
            out.append([st, st, 1])
    return [tuple(x) for x in out]


def camera_poses(db: Path) -> list[tuple[float, np.ndarray]]:
    """rtabmap-export 優化後的相機（光學座標）位姿：[(時間戳記秒, 4×4 相機→地圖)]，只含跟第一段相連的節點。"""
    with tempfile.TemporaryDirectory() as d:
        rc = subprocess.run(
            [str(c) for c in (find_tool("rtabmap-export"), "--poses_camera", "--poses_format", 11, "--Optimizer/GravitySigma", GRAVITY_SIGMA, "--output", "p", "--output_dir", d, db)],
            env=tool_env(find_tool("rtabmap-export")), capture_output=True,
        ).returncode
        files = list(Path(d).glob("*camera_poses.txt"))
        if rc != 0 or not files:
            raise RuntimeError(f"rtabmap-export 匯出位姿失敗（結束碼 {rc}）")
        stamps = [float(line.split()[0]) for line in files[0].read_text().splitlines() if line.strip() and not line.startswith("#")]
        return list(zip(stamps, load_poses(files[0])))


def run_check(args) -> int:
    """重算軌跡之後的品質檢查：沒接回的段、（給了原始錄影時）軌跡有沒有轉歪。只印訊息，不改資料庫。"""
    if not args.db.exists():
        raise SystemExit(f"找不到 {args.db}")
    for a, b, n in disconnected_segments(args.db):
        print(f"警告：第 {a:.0f}–{b:.0f} 秒（{n} 個關鍵幀）跟丟後沒有接回來，模型那一塊會缺，要補掃")
    if args.raw:
        poses = camera_poses(args.db)
        segs = [SegmentReader(r) for r in args.raw]
        err = median_filter(gravity_errors(segs, [t for t, _ in poses], [T[:3, :3] for _, T in poses]), 5, mode="nearest")
        t0 = poses[0][0]
        worst = int(np.argmax(err))
        print(f"軌跡和 IMU 重力的偏差：中位 {np.median(err):.1f}°、最大 {err[worst]:.1f}°（第 {poses[worst][0] - t0:.0f} 秒）")
        for a, b in _runs([t - t0 for t, _ in poses], err > BEND_WARN_DEG):
            print(f"警告：軌跡轉歪了，第 {a:.0f}–{b:.0f} 秒的方向和重力差超過 {BEND_WARN_DEG:.0f}°，那附近的牆或地板會是斜的。重錄這段，轉身時放慢")
    return 0


def run_record_images(args) -> int:
    dataset = args.dataset.resolve()
    _check_images_dataset(dataset)
    out = args.out or DATA / "db" / f"{dataset.name}_raw.db"
    out.parent.mkdir(parents=True, exist_ok=True)
    ini = DATA / "rtabmap_ini" / f"{dataset.name}.ini"
    write_ini(ini, {"Camera": images_camera(dataset)})
    return _run([find_tool("rtabmap-dataRecorder"), "-hide", ini, out])


def run_reprocess(args) -> int:
    for p in args.inputs:
        if not p.exists():
            raise SystemExit(f"找不到 {p}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    # dataRecorder 的 db 內存「錄影專用」參數（Kp/MaxFeatures=-1…），重算 odometry 要用 -default 忽略它們
    # Vis/MaxFeatures 2000、Odom/ResetCountdown 1：跨域第 770 幀附近只配到 15–24 個特徵（門檻 20），RANSAC 運氣差就跟丟，
    # 預設跟丟後不會恢復、後面整段報廢（3296 幀廢了 2526 幀）。跟丟後下一幀重新開始一段，靠跨段閉環接回同一套座標。
    # 中間幀照 params.toml 存著（Rtabmap/CreateIntermediateNodes）：scan fuse 要每一幀的位姿
    extra = {"Vis/MaxFeatures": "2000", "Odom/ResetCountdown": "1"} if args.odom else None
    cmd = [find_tool("rtabmap-reprocess"), *(["-default", "-odom"] if args.odom else []), *core_args(load_params(), extra)]
    return _run([*cmd, ";".join(str(p) for p in args.inputs), args.out])


def run_export(args) -> int:
    name = args.name or args.db.stem
    out = args.out or DATA / "export" / name
    out.mkdir(parents=True, exist_ok=True)
    return _run([
        find_tool("rtabmap-export"),
        "--mesh", "--texture", "--poses",
        "--texture_size", args.texture_size,
        "--texture_count", args.texture_count,
        "--max_polygons", args.max_polygons,
        "--max_range", args.max_range,
        "--Optimizer/GravitySigma", GRAVITY_SIGMA,
        *(["--decimation", args.decimation] if args.decimation else []),
        *(["--poisson_depth", args.poisson_depth] if args.poisson_depth else []),
        "--output", name,
        "--output_dir", out,
        args.db,
    ])


def run_recovery(args) -> int:
    if not args.db.exists():
        raise SystemExit(f"找不到 {args.db}")
    return _run([find_tool("rtabmap-recovery"), args.db])


def run_view(args) -> int:
    return _run([find_tool("rtabmap-databaseViewer"), args.db], headless=False)


def run_ate(args) -> int:
    from scan.ate import ate_rmse, read_trajectory

    for p in (args.estimate, args.groundtruth):
        if not p.exists():
            raise SystemExit(f"找不到 {p}")
    try:
        rmse, n = ate_rmse(read_trajectory(args.estimate), read_trajectory(args.groundtruth))
    except ValueError as e:
        raise SystemExit(str(e)) from None
    print(f"ATE RMSE {rmse * 100:.1f} cm（{n} 個配對點）")
    return 0


def add_parser(sub) -> None:
    p = sub.add_parser("rtab", help="RTAB-Map 命令列包裝")
    s = p.add_subparsers(dest="rtab_cmd", required=True)
    a = s.add_parser("live-ini", help="產生現場 GUI 的相機設定（data/rtabmap_home/.rtabmap/rtabmap.ini）")
    a.set_defaults(run=run_live_ini)
    a = s.add_parser("core-args", help="印出核心參數（一行一個，給 start.sh 用）")
    a.add_argument("--working-dir", type=Path)
    a.set_defaults(run=run_core_args)
    a = s.add_parser("record-images", help="scan convert 的輸出 → RTAB-Map 原始資料 db")
    a.add_argument("dataset", type=Path)
    a.add_argument("--out", type=Path)
    a.set_defaults(run=run_record_images)
    a = s.add_parser("reprocess", help="重算／合併 db")
    a.add_argument("inputs", type=Path, nargs="+")
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--odom", action="store_true", help="逐幀重算 odometry")
    a.set_defaults(run=run_reprocess)
    a = s.add_parser("export", help="匯出帶貼圖網格與相機軌跡")
    a.add_argument("db", type=Path)
    a.add_argument("--out", type=Path, help="輸出資料夾（預設 data/export/<name>）")
    a.add_argument("--name", help="輸出檔名前綴（預設 db 檔名）")
    # 預設值是實測過的組合（跨域、TUM）；RTAB-Map 原本的 100 萬面、4 張貼圖沒量過
    a.add_argument("--max-polygons", type=int, default=300_000)
    a.add_argument("--texture-count", type=int, default=1)
    a.add_argument("--texture-size", type=int, default=8192)
    a.add_argument("--max-range", type=float, default=4.0, help="只用這個距離（公尺）以內的深度")
    a.add_argument("--decimation", type=int, help="深度圖每 N×N 像素取 1 點（RTAB-Map 預設 4）；快速預覽用 8")
    a.add_argument("--poisson-depth", type=int, help="網格精細度（RTAB-Map 依場景大小自動決定，跨域是 10）；快速預覽用 8")
    a.set_defaults(run=run_export)
    a = s.add_parser("gravity", help="依原始錄影的 IMU 幫 db 補重力連線（匯出時軌跡會對準重力）")
    a.add_argument("db", type=Path)
    a.add_argument("--raw", type=Path, nargs="+", required=True, help="原始錄影資料夾（合併過的 db 給多段）")
    a.set_defaults(run=run_gravity)
    a = s.add_parser("check", help="重算軌跡後的品質檢查：沒接回的段、軌跡有沒有轉歪（要給 --raw）")
    a.add_argument("db", type=Path)
    a.add_argument("--raw", type=Path, nargs="+", help="原始錄影資料夾（合併過的 db 給多段），用 IMU 檢查軌跡有沒有轉歪")
    a.set_defaults(run=run_check)
    a = s.add_parser("recovery", help="救回沒正常關閉的暫存地圖（data/db/rtabmap.tmp.db）")
    a.add_argument("db", type=Path)
    a.set_defaults(run=run_recovery)
    a = s.add_parser("view", help="開 rtabmap-databaseViewer 檢查、刪除錯誤 loop")
    a.add_argument("db", type=Path)
    a.set_defaults(run=run_view)
    a = s.add_parser("ate", help="估計軌跡對 ground truth 的誤差")
    a.add_argument("estimate", type=Path)
    a.add_argument("groundtruth", type=Path)
    a.set_defaults(run=run_ate)
