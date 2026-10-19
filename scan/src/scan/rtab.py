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

from scan.imu import gravity_errors, gravity_rotation, gyro_rotation, optical_to_base, ups_optical_any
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
        _level_odom(con, nodes, ups)
        con.commit()
        return n
    finally:
        con.close()


LEVEL_KEYFRAMES = 10  # 用最前面幾個關鍵幀的 IMU 上方（中位數）決定 odometry 座標要轉多少


def _level_odom(con, nodes, ups) -> None:
    """odometry 座標是第一幀相機的機體座標，相機一開始俯仰多少，整張地圖就歪多少。最佳化時第一個節點固定不動，
    重力連線只能把後面扭過去：走廊開頭往下俯 42°，有 25% 的位姿被扭成上下顛倒；先整張轉正後偏差中位 1.4°、沒有超過 10° 的。
    所以先把所有 Node.pose（最佳化的起點）整張剛體轉到 z 朝上。已經轉正的算出來是單位矩陣。"""
    from scipy.spatial.transform import Rotation

    pose = dict(con.execute("SELECT id, pose FROM Node WHERE pose IS NOT NULL"))
    first = [(nid, up) for (nid, _), up in zip(nodes, ups) if not np.isnan(up[0]) and nid in pose][:LEVEL_KEYFRAMES]
    if not first:
        return
    U = np.array([np.frombuffer(pose[nid], np.float32).reshape(3, 4)[:, :3].astype(np.float64) @ up for nid, up in first])
    up_odom = np.median(U, 0)
    G, _ = Rotation.align_vectors([[0, 0, 1.0]], [up_odom / np.linalg.norm(up_odom)])
    G = G.as_matrix()
    if np.allclose(G, np.eye(3), atol=1e-4):
        return
    upd = []
    for nid, blob in pose.items():
        P = np.frombuffer(blob, np.float32).reshape(3, 4).astype(np.float64)
        upd.append((np.hstack([G @ P[:, :3], G @ P[:, 3:]]).astype(np.float32).tobytes(), nid))
    con.executemany("UPDATE Node SET pose = ? WHERE id = ?", upd)


# 跟丟超過這麼久不補：平移只能當 0，久了位置會偏（走廊、自主教室實測：1 秒中位偏 24 cm、2 秒 40 cm），
# 接上後由 add_more_loops 在斷點兩側找閉環拉正。走廊第 546 秒跟丟 1.0 秒，上限 1 秒時後面 9 分鐘全丟
BRIDGE_MAX_S = 2.0
BRIDGE_SPEED = 0.5  # 公尺／秒：平移當 0 的誤差，用手持走路的速度估
BRIDGE_ROT_SIGMA = 0.02  # 弧度：陀螺儀積分和 odometry 的轉動差，自主教室實測 0.5 秒內中位 0.5°、最大 1.2°


def _info(sigma_t: float, sigma_r: float) -> bytes:
    return np.diag([sigma_t**-2] * 3 + [sigma_r**-2] * 3).astype(np.float64).tobytes()


def _gyro_any(segs, gyros, t0: float, t1: float):
    for seg, g in zip(segs, gyros):
        R = gyro_rotation(seg, t0, t1, g)
        if R is not None:
            return R
    return None


def bridge_resets(db: Path, segs) -> int:
    """odometry 跟丟時（Odom/ResetCountdown 1）下一幀另開一段地圖，RTAB-Map 把位姿原樣接下去卻不連線，
    沒有跨段閉環就整段進不了模型（自主教室：第 19 秒一幀沒對上，後面 6 分鐘全丟）。
    這裡把跟丟前最後一幀和跟丟的幀逐一連起來（neighbor 連線，兩個方向都存，同 RTAB-Map）：轉動用陀螺儀積分、平移當 0。
    連續跟丟超過 BRIDGE_MAX_S 不補，交給閉環。已經有連線的不重複加。回傳補了幾條（一條算一對）。"""
    con = sqlite3.connect(db)
    try:
        nodes = con.execute("SELECT id, map_id, stamp FROM Node ORDER BY id").fetchall()
        linked = {(a, b) for a, b in con.execute("SELECT from_id, to_id FROM Link")}
        gyros = [s.imu("gyro") for s in segs]
        n, i = 0, 1
        while i < len(nodes):
            if nodes[i][1] == nodes[i - 1][1]:
                i += 1
                continue
            j = i  # 跟丟的幀各自是新地圖的第一個節點：i..j 連續換地圖
            while j + 1 < len(nodes) and nodes[j + 1][1] != nodes[j][1]:
                j += 1
            if nodes[j][2] - nodes[i - 1][2] <= BRIDGE_MAX_S:
                for k in range(i, j + 1):
                    (a, _, ta), (b, _, tb) = nodes[k - 1], nodes[k]
                    if (a, b) in linked:
                        continue
                    R = _gyro_any(segs, gyros, ta, tb)
                    sr = BRIDGE_ROT_SIGMA
                    if R is None:  # 沒有陀螺儀（TUM 假相機）：轉動也當 0
                        R, sr = np.eye(3), max(BRIDGE_ROT_SIGMA, tb - ta)
                    info = _info(max(0.02, BRIDGE_SPEED * (tb - ta)), sr)
                    for f, t, Rt in ((a, b, R), (b, a, R.T)):
                        T = np.hstack([Rt, np.zeros((3, 1))]).astype(np.float32)
                        con.execute(
                            "INSERT INTO Link (from_id, to_id, type, information_matrix, transform) VALUES (?, ?, 0, ?, ?)",
                            (f, t, info, T.tobytes()),
                        )
                    n += 1
            i = j + 1
        _rechain(con)
        con.commit()
        return n
    finally:
        con.close()


def _rechain(con) -> None:
    """跟丟另開的地圖，odometry 位姿（Node.pose，最佳化的初始值）是從上一幀原樣接下去的，沒有跟丟那段的轉動。
    只補連線不改初始值，走廊（160 段、轉動累積上百度）會被最佳化卡在「整段上下顛倒」的解：重力約束在剛好 180° 時沒有拉力。
    這裡沿 id 順序，每遇到有連線的換地圖，就把後面那張地圖整張剛體搬到「前一幀 × 連線」的位置。已經對好的算出來是單位矩陣。"""
    rows = con.execute("SELECT id, map_id, pose FROM Node ORDER BY id").fetchall()
    links = {(a, b): T for a, b, T in con.execute("SELECT from_id, to_id, transform FROM Link WHERE type = 0")}

    def mat(blob):
        return np.vstack([np.frombuffer(blob, np.float32).reshape(3, 4).astype(np.float64), [0, 0, 0, 1]])

    C = np.eye(4)
    prev = None  # (id, 搬過的位姿, map_id)
    updates = []
    for nid, m, blob in rows:
        if blob is None:
            continue
        P = mat(blob)
        if prev is not None and m != prev[2]:
            T = links.get((prev[0], nid))
            C = prev[1] @ mat(T) @ np.linalg.inv(P) if T is not None else np.eye(4)
        Q = C @ P
        if not np.allclose(C, np.eye(4), atol=1e-6):
            updates.append((Q[:3].astype(np.float32).tobytes(), nid))
        prev = (nid, Q, m)
    con.executemany("UPDATE Node SET pose = ? WHERE id = ?", updates)


# rtabmap-detectMoreLoopClosures：在優化後的地圖上，找位置相近但時間相隔很遠的關鍵幀補閉環。
# 自主教室（6 分鐘、在小教室裡來回）重算軌跡只找到 17 個閉環，地板 4 分鐘往上飄 25 cm、14.7% 的地板格有兩層；
# 預設半徑 1 m、30° 只多找到 47 個、全在前 3 分鐘，沒改善；2 m、60°、5 輪找到 112 個（最遠隔 210 秒），兩層降到 1.9%。
MORE_LOOPS_ARGS = ("-r", "2", "-a", "60", "-i", "5")
LOOP_TYPES = (1, 2, 4)  # 全域、近距離、使用者（detectMoreLoopClosures 加的是 4）


def add_more_loops(db: Path) -> int:
    """跑 rtabmap-detectMoreLoopClosures，把新找到的閉環連線複製回 db。回傳補了幾個（一個算一對）。
    在副本上跑：它存檔時會因為重建字典撞 Word.id 而以 FATAL 結束（連線已經寫進去），不能讓原檔經過這一步。"""
    db = Path(db)
    with tempfile.TemporaryDirectory(dir=db.parent) as d:
        tmp = Path(d) / "loops.db"
        shutil.copyfile(db, tmp)
        tool = find_tool("rtabmap-detectMoreLoopClosures")
        cmd = [str(c) for c in (tool, *MORE_LOOPS_ARGS, tmp)]
        print("$ " + " ".join(cmd), flush=True)
        subprocess.run(cmd, env=tool_env(tool), capture_output=True)  # 結束碼不可信，見上面；看實際多了哪些連線
        src = sqlite3.connect(f"file:{tmp}?mode=ro", uri=True)
        try:
            rows = src.execute(
                f"SELECT from_id, to_id, type, information_matrix, transform, user_data FROM Link WHERE type IN {LOOP_TYPES}"
            ).fetchall()
        finally:
            src.close()
    con = sqlite3.connect(db)
    try:
        have = {(a, b) for a, b in con.execute("SELECT from_id, to_id FROM Link")}
        new = [r for r in rows if (r[0], r[1]) not in have]
        con.executemany("INSERT INTO Link (from_id, to_id, type, information_matrix, transform, user_data) VALUES (?, ?, ?, ?, ?, ?)", new)
        con.commit()
        return len({tuple(sorted(r[:2])) for r in new})
    finally:
        con.close()


def run_loops(args) -> int:
    if not args.db.exists():
        raise SystemExit(f"找不到 {args.db}")
    print(f"多補了 {add_more_loops(args.db)} 個閉環")
    return 0


def run_floor(args) -> int:
    from scan.floorfix import FIX_FILE, compute, write
    from scan.fuse import open_segs

    if not args.db.exists():
        raise SystemExit(f"找不到 {args.db}")
    (seg,) = open_segs([args.raw])
    stamps, floor, dz = compute(seg, camera_poses(args.db, floor_fix=False))
    seen = np.isfinite(floor)
    print(f"地板高度：{seen.sum()}/{len(floor)} 個取樣量得到，範圍 {np.nanmin(floor):+.2f} ~ {np.nanmax(floor):+.2f} m；修正量最大 {np.abs(dz).max() * 100:.0f} cm")
    if not seen.any() or np.abs(dz).max() < 0.03:
        print("地板沒有明顯漂移，不寫修正")
        return 0
    write(args.db.parent / FIX_FILE, stamps, dz)
    print(f"寫入 {args.db.parent / FIX_FILE}")
    return 0


def run_icp(args) -> int:
    from scan.chunkalign import add_icp_loops

    if not args.db.exists():
        raise SystemExit(f"找不到 {args.db}")
    print(f"幾何閉環補了 {add_icp_loops(args.db, args.raw, progress=lambda m: print(m, flush=True))} 個")
    return 0


def run_bridge(args) -> int:
    if not args.db.exists():
        raise SystemExit(f"找不到 {args.db}")
    n = bridge_resets(args.db, [SegmentReader(r) for r in args.raw])
    print(f"跟丟後另開的地圖補了 {n} 條連線")
    return 0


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


def camera_poses(db: Path, floor_fix: bool = True) -> list[tuple[float, np.ndarray]]:
    """rtabmap-export 優化後的相機（光學座標）位姿：[(時間戳記秒, 4×4 相機→地圖)]，只含跟第一段相連的節點。
    db 旁有 floor_fix.json（scan rtab floor 算的地板高度修正）就套上，floor_fix=False 不套。"""
    with tempfile.TemporaryDirectory() as d:
        rc = subprocess.run(
            [str(c) for c in (find_tool("rtabmap-export"), "--poses_camera", "--poses_format", 11, "--Optimizer/GravitySigma", GRAVITY_SIGMA, "--output", "p", "--output_dir", d, db)],
            env=tool_env(find_tool("rtabmap-export")), capture_output=True,
        ).returncode
        files = list(Path(d).glob("*camera_poses.txt"))
        if rc != 0 or not files:
            raise RuntimeError(f"rtabmap-export 匯出位姿失敗（結束碼 {rc}）")
        stamps = [float(line.split()[0]) for line in files[0].read_text().splitlines() if line.strip() and not line.startswith("#")]
        poses = list(zip(stamps, load_poses(files[0])))
    if floor_fix:
        from scan.floorfix import FIX_FILE, apply

        poses = apply(Path(db).parent / FIX_FILE, poses)
    return poses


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
    a = s.add_parser("bridge", help="跟丟後另開的地圖用陀螺儀接回去（重算軌跡後、補重力連線前）")
    a.add_argument("db", type=Path)
    a.add_argument("--raw", type=Path, nargs="+", required=True, help="原始錄影資料夾")
    a.set_defaults(run=run_bridge)
    a = s.add_parser("loops", help="在整張地圖找位置相近、時間相隔遠的關鍵幀補閉環（補重力連線之後）")
    a.add_argument("db", type=Path)
    a.set_defaults(run=run_loops)
    a = s.add_parser("icp", help="每 30 秒一塊各自融合、用 ICP 對齊前面的塊，偏得明顯就補閉環（影像閉環接不上的漂移）")
    a.add_argument("db", type=Path)
    a.add_argument("--raw", type=Path, required=True, help="原始錄影資料夾")
    a.set_defaults(run=run_icp)
    a = s.add_parser("floor", help="同一層樓、地板全平的段：量每秒的地板高度，把軌跡高度漂移（z）的修正寫進 db 旁的 floor_fix.json")
    a.add_argument("db", type=Path)
    a.add_argument("--raw", type=Path, required=True, help="原始錄影資料夾")
    a.set_defaults(run=run_floor)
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
