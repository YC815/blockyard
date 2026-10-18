"""scan rtab：RTAB-Map 命令列工具包裝（找工具、帶參數、產生 ini）。參數單一來源是 rtabmap/params.toml。"""

from __future__ import annotations

import configparser
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

from scan.paths import DATA, REPO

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
    cmd = [find_tool("rtabmap-reprocess"), *(["-default", "-odom"] if args.odom else []), *core_args(load_params())]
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
    a.add_argument("--max-polygons", type=int, default=1_000_000)
    a.add_argument("--texture-count", type=int, default=4)
    a.add_argument("--texture-size", type=int, default=8192)
    a.add_argument("--max-range", type=float, default=4.0, help="只用這個距離（公尺）以內的深度")
    a.set_defaults(run=run_export)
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
