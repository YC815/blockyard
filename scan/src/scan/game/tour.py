"""遊戲版的導覽影片（room tour）：自動挑幾個平滑前推的鏡頭（一顆 3–5 秒），剪成一支 mp4。

1. 平面格網（10 cm）：地板（朝上、在地板高的面）、擋路（離地 0.1–2.0 m 有東西）、擋視線（離地 1.3–1.9 m 有東西：牆、高櫃）。
2. 候選鏡頭：空地上的起點 × 24 個方向，往前推 1–2.2 m，整段離障礙物要夠遠。
3. 貪婪挑鏡頭：每顆鏡頭從中點看得到的地板格（家具所在的格加權）扣掉已經看過的，挑新看到最多的；
   鏡頭數依地板面積（每 10 m² 一顆，4–18 顆），新看到的太少就提早停。
4. 從出生點附近開始，照最近鄰排成一條路線；每顆 ease-in-out 前推、輕微橫搖，鏡頭之間短暫交叉淡化。
5. 用網頁走動模式同一套 three.js 畫法逐幀渲染（viewer/scripts/tour-render.mjs：Vite＋無頭 Chrome，用 GPU），ffmpeg 編成 H.264。
輸出在 遊戲版/<名>/導覽/：tour.mp4、shots.json（鏡頭）、plan.png（鏡頭畫在平面圖上）。"""
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from scan.paths import REPO

CELL = 0.1
EYE = 1.45  # 鏡頭離地（比站著的眼睛低一點，畫面比較穩）
PITCH = -7.0  # 往下看幾度
VFOV = 50.0
CLEAR_START = 0.45  # 起點離障礙物至少（公尺）
CLEAR_PATH = 0.35  # 前推路上離障礙物至少
SPEED = 0.42  # 前推速度（公尺／秒）：1.2 m 約 3 秒、2.1 m 約 5 秒
FADE = 0.35  # 鏡頭之間交叉淡化（秒）
RENDERER = REPO / "viewer" / "scripts" / "tour-render.mjs"


def grids(sp: Path) -> dict:
    """平面格網（世界 XZ，第 i 列＝z、第 j 行＝x）：floor、block（擋路）、sight（擋視線）、items（家具所在格的數量）。"""
    import trimesh

    fit = json.loads((sp / "instances.fit.json").read_text())
    fy = fit["frame"]["floor_y"]
    yaw = fit["frame"]["yaw_deg"]
    m = trimesh.load(sp / "模型" / "collision.glb", force="mesh")
    lo, hi = m.bounds
    x0, z0 = lo[0] - CELL, lo[2] - CELL
    W, H = int((hi[0] - x0) / CELL) + 2, int((hi[2] - z0) / CELL) + 2

    def cells(p):
        j = np.clip(((p[:, 0] - x0) / CELL).astype(int), 0, W - 1)
        i = np.clip(((p[:, 2] - z0) / CELL).astype(int), 0, H - 1)
        return i, j

    up = (m.face_normals[:, 1] > 0.9) & (np.abs(m.triangles_center[:, 1] - fy) < 0.08)
    floor = np.zeros((H, W), bool)
    fm = m.submesh([np.nonzero(up)[0]], append=True)
    p, _ = trimesh.sample.sample_surface(fm, int(fm.area / CELL**2 * 6) + 100, seed=0)
    floor[cells(p)] = True
    p, _ = trimesh.sample.sample_surface(m, int(m.area / CELL**2 * 3) + 1000, seed=1)
    h = p[:, 1] - fy
    block = np.zeros((H, W), bool)
    block[cells(p[(h > 0.1) & (h < 2.0)])] = True
    sight = np.zeros((H, W), bool)
    sight[cells(p[(h > 1.3) & (h < 1.9)])] = True
    items = np.zeros((H, W), float)
    a = math.radians(yaw)
    for it in fit["items"]:
        x, z = it["u"] * math.cos(a) - it["v"] * math.sin(a), it["u"] * math.sin(a) + it["v"] * math.cos(a)
        i, j = cells(np.array([[x, 0, z]]))
        items[i[0], j[0]] += 1
    from scipy import ndimage

    floor = ndimage.binary_closing(floor, iterations=2) | (floor & ~block)  # 家具底下的地板沒有朝上的面，補起來
    free = floor & ~block
    clear = ndimage.distance_transform_edt(free) * CELL
    spawn = json.loads((sp / "模型" / "scene.json").read_text())["spawn"]["position"]
    return {"floor": floor, "block": block, "sight": sight, "items": items, "clear": clear, "x0": x0, "z0": z0, "fy": fy, "spawn": spawn}


def visible(G: dict, x: float, z: float, yaw: float, hfov: float, max_d: float = 12.0) -> np.ndarray:
    """從 (x, z) 朝 yaw（弧度，方向見 heading）看過去，水平視角內看得到的地板格（2D 光線，碰到擋視線的格停）。"""
    H, W = G["floor"].shape
    seen = np.zeros((H, W), bool)
    for t in np.linspace(-hfov / 2, hfov / 2, 64):
        dx, dz = heading(yaw + t)
        for d in np.arange(0.3, max_d, CELL * 0.7):
            j, i = int((x + dx * d - G["x0"]) / CELL), int((z + dz * d - G["z0"]) / CELL)
            if not (0 <= i < H and 0 <= j < W) or G["sight"][i, j]:
                break
            seen[i, j] = True
    return seen & G["floor"]


def heading(yaw: float) -> tuple[float, float]:
    """鏡頭方向（世界 XZ 單位向量）：yaw 0＝朝 −z（three.js 相機預設），往左轉為正。"""
    return -math.sin(yaw), -math.cos(yaw)


def plan(G: dict, n_max: int | None = None) -> tuple[list[dict], dict]:
    """挑鏡頭、排順序。回傳 ([{start: [x, z], end: [x, z], yaw, seconds}], {floor_m2, coverage})。"""
    floor_area = G["floor"].sum() * CELL**2
    n_want = n_max or int(np.clip(round(floor_area / 10), 4, 18))
    hfov = 2 * math.atan(math.tan(math.radians(VFOV) / 2) * 16 / 9)
    clear, H, W = G["clear"], *G["floor"].shape
    rng = np.random.default_rng(0)
    starts = np.argwhere(clear >= CLEAR_START)
    if len(starts) == 0:
        raise RuntimeError("找不到能放鏡頭的空地（地板格都離障礙物太近）")
    starts = starts[rng.choice(len(starts), min(len(starts), 400), replace=False)]
    cands = []
    for i, j in starts:
        x, z = G["x0"] + (j + 0.5) * CELL, G["z0"] + (i + 0.5) * CELL
        for yaw in np.radians(np.arange(0, 360, 15)):
            dx, dz = heading(yaw)
            L = 0.0
            for d in np.arange(CELL, 2.2 + 1e-6, CELL):  # 往前推到快撞到東西為止，最長 2.2 m
                jj, ii = int((x + dx * d - G["x0"]) / CELL), int((z + dz * d - G["z0"]) / CELL)
                if not (0 <= ii < H and 0 <= jj < W) or clear[ii, jj] < CLEAR_PATH:
                    break
                L = d
            if L < 1.0:
                continue
            L -= 0.2  # 停在離障礙物還有一點的地方
            mx, mz = x + dx * L / 2, z + dz * L / 2
            cands.append({"start": [x, z], "end": [x + dx * L, z + dz * L], "yaw": float(yaw), "len": L, "seen": visible(G, mx, mz, yaw, hfov)})
    weight = G["floor"] * 1.0 + np.minimum(G["items"], 3) * 2.0
    total = (weight * G["floor"]).sum()
    covered = np.zeros_like(G["floor"])
    shots = []
    while len(shots) < n_want and cands:
        gains = [(weight * (c["seen"] & ~covered)).sum() for c in cands]
        k = int(np.argmax(gains))
        if shots and gains[k] < 0.015 * total:
            break
        c = cands.pop(k)
        covered |= c["seen"]
        shots.append(c)
        mid = lambda d: ((d["start"][0] + d["end"][0]) / 2, (d["start"][1] + d["end"][1]) / 2)
        cands = [d for d in cands if math.dist(d["start"], c["start"]) > 0.8 and math.dist(mid(d), mid(c)) > 1.5]  # 同一個地方不要拍兩次
    # 路線：從離出生點最近的開始，每次接最近的
    order, left = [], shots[:]
    pos = G["spawn"][0], G["spawn"][2]
    while left:
        k = min(range(len(left)), key=lambda i: math.dist(left[i]["start"], pos))
        order.append(left.pop(k))
        pos = order[-1]["end"]
    out = [{"start": [round(v, 3) for v in c["start"]], "end": [round(v, 3) for v in c["end"]], "yaw": round(c["yaw"], 4),
            "seconds": round(float(np.clip(c["len"] / SPEED, 3.0, 5.0)), 2)} for c in order]
    coverage = (weight * covered).sum() / total
    return out, {"floor_m2": round(float(floor_area), 1), "coverage": round(float(coverage), 3)}


def camera_frames(G: dict, shots: list[dict], fps: int) -> list[dict]:
    """每顆鏡頭逐幀的 c2w（OpenCV 相機：看 +z、y 往下）。前推用 smoothstep，同時橫搖 4°。"""
    y = G["fy"] + EYE
    frames = []
    for s, shot in enumerate(shots):
        n = max(2, round(shot["seconds"] * fps))
        pan = math.radians(4.0) * (1 if s % 2 else -1)
        for f in range(n):
            t = f / (n - 1)
            e = t * t * (3 - 2 * t)
            x = shot["start"][0] + (shot["end"][0] - shot["start"][0]) * e
            z = shot["start"][1] + (shot["end"][1] - shot["start"][1]) * e
            yaw = shot["yaw"] + pan * (e - 0.5)
            frames.append({"name": f"s{s:02d}_{f:04d}", "shot": s, "c2w": c2w(x, y, z, yaw, math.radians(PITCH)).tolist()})
    return frames


def c2w(x: float, y: float, z: float, yaw: float, pitch: float) -> np.ndarray:
    """three.js 的 YXZ 尤拉角（yaw 繞 Y、pitch 繞 X）→ OpenCV 相機的 c2w。"""
    cy, sy, cp, sp_ = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rx = np.array([[1, 0, 0], [0, cp, -sp_], [0, sp_, cp]])
    T = np.eye(4)
    T[:3, :3] = Ry @ Rx @ np.diag([1.0, -1.0, -1.0])  # three 相機（看 −Z）→ OpenCV（看 +Z）
    T[:3, 3] = [x, y, z]
    return T


def draw_plan(G: dict, shots: list[dict], out: Path) -> None:
    import cv2

    s = 4
    H, W = G["floor"].shape
    img = np.full((H, W, 3), 245, np.uint8)
    img[G["floor"]] = (215, 215, 215)
    img[G["block"] & G["floor"]] = (150, 150, 150)
    img[G["sight"]] = (40, 40, 40)
    img = cv2.resize(img, (W * s, H * s), interpolation=cv2.INTER_NEAREST)
    px = lambda p: (int((p[0] - G["x0"]) / CELL * s), int((p[1] - G["z0"]) / CELL * s))
    for k, sh in enumerate(shots):
        a, b = px(sh["start"]), px(sh["end"])
        if k:
            cv2.line(img, px(shots[k - 1]["end"]), a, (200, 170, 120), 1, cv2.LINE_AA)
        cv2.arrowedLine(img, a, b, (30, 90, 230), 2, cv2.LINE_AA, tipLength=0.25)
        cv2.putText(img, str(k + 1), (a[0] + 4, a[1] - 4), 0, 0.5, (0, 0, 180), 1, cv2.LINE_AA)
    cv2.imwrite(str(out), img)


def render(sp: Path, out_dir: Path, fps: int = 30, width: int = 1280, progress=print) -> Path:
    import cv2

    G = grids(sp)
    shots, stats = plan(G)
    total = sum(s["seconds"] for s in shots) - FADE * (len(shots) - 1)
    progress(f"地板 {stats['floor_m2']} m²：{len(shots)} 顆鏡頭、約 {total:.0f} 秒，看到 {stats['coverage'] * 100:.0f}% 的地板")
    out_dir.mkdir(parents=True, exist_ok=True)
    draw_plan(G, shots, out_dir / "plan.png")
    (out_dir / "shots.json").write_text(json.dumps({"stats": stats, "fps": fps, "shots": shots}, ensure_ascii=False, indent=1))
    frames = camera_frames(G, shots, fps)
    Wd, Hd = width, round(width * 9 / 16 / 2) * 2
    fy = (Hd / 2) / math.tan(math.radians(VFOV) / 2)
    model = sp / "模型"
    with tempfile.TemporaryDirectory() as tmp:
        cj = Path(tmp) / "cams.json"
        cj.write_text(json.dumps({"width": Wd, "height": Hd, "fx": fy, "cx": Wd / 2, "cy": Hd / 2, "frames": frames}))
        progress(f"渲染 {len(frames)} 幀（{Wd}×{Hd}）")
        node = shutil.which("node") or "/opt/homebrew/bin/node"
        proc = subprocess.Popen([node, str(RENDERER), str(model), str(cj), tmp], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        done = 0
        for line in proc.stdout:
            if not line.startswith("TOUR_FRAME"):
                progress(line.rstrip())  # GPU 名稱、每幀時間、錯誤訊息
                continue
            done += 1
            if done % max(1, len(frames) // 100) == 0:
                progress(f"{done}/{len(frames)}")  # 管理頁的子進度（同 scan convert 的「n/N」）
        if proc.wait() != 0 or done < len(frames):
            raise RuntimeError(f"渲染失敗（{done}/{len(frames)} 幀）")
        progress("剪接、編碼")
        tmp_mp4 = out_dir / "tour.tmp.mp4"
        enc = subprocess.Popen([shutil.which("ffmpeg") or "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{Wd}x{Hd}", "-r", str(fps), "-i", "-",
                                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium", "-movflags", "+faststart", str(tmp_mp4)], stdin=subprocess.PIPE)
        nf = round(FADE * fps)
        by_shot: dict[int, list[str]] = {}
        for f in frames:
            by_shot.setdefault(f["shot"], []).append(f"{tmp}/{f['name']}.jpg")
        tail: list[np.ndarray] = []
        for s in sorted(by_shot):
            names = by_shot[s]
            for k, name in enumerate(names):
                im = cv2.imread(name)
                if k < len(tail):  # 跟上一顆的最後幾幀交叉淡化
                    a = (k + 1) / (len(tail) + 1)
                    im = cv2.addWeighted(tail[k], 1 - a, im, a, 0)
                if s != max(by_shot) and k >= len(names) - nf:
                    continue  # 留給下一顆淡化
                enc.stdin.write(im.tobytes())
            tail = [cv2.imread(n) for n in names[-nf:]] if nf else []
        enc.stdin.close()
        if enc.wait() != 0:
            raise RuntimeError("ffmpeg 編碼失敗")
    out = out_dir / "tour.mp4"
    tmp_mp4.replace(out)
    progress(f"完成：{out}（{total:.0f} 秒）")
    return out


def add_parser(sub) -> None:
    a = sub.add_parser("tour", help="遊戲版的導覽影片：自動挑平滑前推的鏡頭，剪成 mp4（輸出在 遊戲版/<名>/導覽/）")
    a.add_argument("game", type=Path, help="遊戲版資料夾（要有 模型/ 與 instances.fit.json）")
    a.add_argument("--fps", type=int, default=30)
    a.add_argument("--width", type=int, default=1280)
    a.add_argument("--plan-only", action="store_true", help="只挑鏡頭、畫 plan.png，不渲染")

    def run(args):
        out = args.game / "導覽"
        if args.plan_only:
            G = grids(args.game)
            shots, stats = plan(G)
            out.mkdir(parents=True, exist_ok=True)
            draw_plan(G, shots, out / "plan.png")
            print(f"地板 {stats['floor_m2']} m²：{len(shots)} 顆鏡頭、{sum(s['seconds'] for s in shots):.0f} 秒，看到 {stats['coverage'] * 100:.0f}%；{out / 'plan.png'}")
            return 0
        render(args.game, out, args.fps, args.width, progress=lambda m: print(m, flush=True))
        return 0

    a.set_defaults(run=run)
