"""scan fuse：RTAB-Map 優化好的軌跡＋原始錄影 → TSDF 融合網格＋原始照片烘的貼圖。取代 rtabmap-export 的網格。

為什麼不用 rtabmap-export：它只拿關鍵幀的深度、每 4×4 像素取 1 點再用 Poisson 擬合，牆面波浪、細節糊；
貼圖把整張照片縮小拼進一張圖（3296 張時每張只剩約 140 px 寬）。這裡把全部幀的深度疊進 TSDF 平均掉雜訊，
每個三角形再各自挑最正面、最近、沒被擋住的原始 1280×720 照片上色。跨域實測見 rtabmap/README.md。

位姿要用中間幀也存著的 db（reprocess 時 Rtabmap/CreateIntermediateNodes=true），重力連線只加在關鍵幀
（scan rtab gravity）：中間幀也加的話，走路時的加速度把相鄰幀各拉偏幾度，地板會融合出兩層。
"""

from __future__ import annotations

import argparse
import shutil
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from scan.convert import stamp_name
from scan.d2c import DepthAligner, undistort, undistort_maps
from scan.paths import DATA
from scan.rawfmt import FrameRow, SegmentReader

# base_link（x 前、y 左、z 上）下的光學座標旋轉，同 convert.OPTICAL_LOCAL_TRANSFORM
R_BASE_OPTICAL = np.array([[0, 0, 1], [-1, 0, 0], [0, -1, 0]], float)
FUSE_SIZE = (640, 360)  # 融合用的解析度：深度 848×480 對齊到彩色，再大只是空洞變多
MIN_FRAGMENT_FACES = 500  # 融合後小於這個面數的不相連碎片丟掉
PRE_CLUSTER = 20  # 面數超過目標這麼多倍，先格點合併再精細簡化（自主教室 760 萬面、目標 40 萬：不會觸發）
PRE_TARGET = 8  # 格點合併後大約是目標面數的幾倍


@dataclass
class Preset:
    voxel: float  # TSDF 格子邊長（公尺）
    trunc: float  # 只融合這個距離以內的深度（公尺）：遠處的雙目深度有系統性偏差，疊多了地板會變厚
    step: int  # 每幾個有位姿的幀融合一張
    faces: int  # 簡化後的面數（per_m2 不是 0 時是下限）
    bake: bool  # 烘貼圖（否則只有頂點色）
    per_m2: float = 0.0  # 每平方公尺表面給幾個面：大場景（合併三段、長走廊）固定面數會粗到糊掉
    max_faces: int = 0  # per_m2 算出來的上限




# 正式：跨域實測 2 m 時地板有兩層的格子 3.1%（3 m 是 11.4%，重力只加關鍵幀後 2.2%）
# 面數：單間教室（約 240 m² 表面）40 萬面＝每 m² 約 1,550 面；合併三段（1,100 m²）原本只剩 200 面／m²，所以改成依面積、至少 40 萬
FULL = Preset(voxel=0.01, trunc=2.0, step=1, faces=400_000, bake=True, per_m2=1000.0, max_faces=1_500_000)
# 預覽：只看哪裡沒掃到，粗格子、跳幀、不烘貼圖
PREVIEW = Preset(voxel=0.03, trunc=2.0, step=3, faces=100_000, bake=False)


@dataclass
class Seg:
    """一段錄影與它的校正：去畸變表、深度對齊到 FUSE_SIZE 的彩色相機。"""

    reader: SegmentReader
    maps: object
    aligner: DepthAligner

    @property
    def color(self):
        return self.reader.calib.color.intrinsics

    @property
    def small(self):
        return self.color.scaled(*FUSE_SIZE)


def open_segs(paths) -> list[Seg]:
    segs = []
    for p in paths:
        r = SegmentReader(Path(p))
        c = r.calib.color.intrinsics
        segs.append(Seg(r, undistort_maps(c, r.calib.color.distortion), DepthAligner(r.calib.depth, r.calib.depth_to_color, c.scaled(*FUSE_SIZE))))
    return segs


def match_frames(segs: list[Seg], poses: list[tuple[float, np.ndarray]]) -> list[tuple[Seg, FrameRow, np.ndarray]]:
    """[(段, frames.csv 的列, 相機→地圖)]：時間戳記對得上位姿的幀，依段、再依幀序。"""
    by_stamp = {f"{st:.6f}": T for st, T in poses}
    return [(s, row, by_stamp[stamp_name(row)]) for s in segs for row in s.reader.frames if stamp_name(row) in by_stamp]


def integrate(frames, voxel: float, trunc: float, progress=print):
    """frames：可迭代的 (RGB uint8 H×W×3, 深度 uint16 毫米 H×W, 內參 3×3, 相機→地圖 4×4)。回傳 open3d 的網格（legacy、頂點色）。"""
    import open3d as o3d

    # open3d 0.20 的 legacy ScalableTSDFVolume 壞了（永遠 0 面），用 tensor 版的 VoxelBlockGrid
    vol = o3d.t.geometry.VoxelBlockGrid(
        attr_names=("tsdf", "weight", "color"),
        attr_dtypes=(o3d.core.float32, o3d.core.float32, o3d.core.float32),
        attr_channels=((1), (1), (3)),
        voxel_size=voxel,
        block_resolution=16,
        block_count=30_000,
        device=o3d.core.Device("CPU:0"),
    )
    n = 0
    for rgb, depth, K, T_wc in frames:
        n += 1
        if n % 300 == 0:
            progress(f"融合 {n} 幀")
        if not ((depth > 0) & (depth <= trunc * 1000)).any():  # 整張都在範圍外（例如對著遠處的牆）：open3d 會丟錯，跳過
            continue
        Kt = o3d.core.Tensor(K, o3d.core.float64)
        E = o3d.core.Tensor(np.linalg.inv(T_wc), o3d.core.float64)
        dt, ct = o3d.t.geometry.Image(np.ascontiguousarray(depth)), o3d.t.geometry.Image(np.ascontiguousarray(rgb))
        blocks = vol.compute_unique_block_coordinates(dt, Kt, E, 1000.0, trunc)
        vol.integrate(blocks, dt, ct, Kt, Kt, E, 1000.0, trunc)
    if vol.hashmap().size() == 0:
        return o3d.geometry.TriangleMesh()
    return vol.extract_triangle_mesh().to_legacy()


def face_budget(area_m2: float, preset: Preset) -> int:
    """簡化的目標面數：preset.faces 起跳，有 per_m2 就依表面積加，最多 max_faces。"""
    return int(min(max(preset.faces, area_m2 * preset.per_m2), preset.max_faces or preset.faces)) if preset.per_m2 else preset.faces


def spatial_order(centers: np.ndarray, block_m: float = 10.0) -> np.ndarray:
    """三角形依所在的 block_m 見方格子排序（同 scan build 的分塊）：貼圖分成好幾張時，同一塊的三角形多半在同一張。"""
    cell = np.floor(centers[:, [0, 1]] / block_m).astype(int)  # RTAB-Map 座標 z 上，水平是 x、y
    return np.lexsort((cell[:, 1], cell[:, 0]))


def clean(mesh, faces: int):
    """丟小碎片、簡化到 faces 面、清掉退化與非流形的面。"""
    labels, counts, _ = mesh.cluster_connected_triangles()
    labels, counts = np.asarray(labels), np.asarray(counts)
    if len(labels):
        mesh.remove_triangles_by_mask(counts[labels] < MIN_FRAGMENT_FACES)
        mesh.remove_unreferenced_vertices()
    if len(mesh.triangles) > faces * PRE_CLUSTER:
        # 二次誤差簡化在上千萬面時跑不完（走廊 18 分鐘：2654 萬面卡 3 小時以上），先用格點合併（線性時間）縮到約 PRE_TARGET 倍
        import open3d as o3d

        v = float(np.sqrt(2 * mesh.get_surface_area() / (PRE_TARGET * faces)))
        mesh = mesh.simplify_vertex_clustering(v, o3d.geometry.SimplificationContraction.Average)
    if len(mesh.triangles) > faces:
        mesh = mesh.simplify_quadric_decimation(faces)
    mesh.remove_degenerate_triangles()
    mesh.remove_duplicated_triangles()
    mesh.remove_duplicated_vertices()
    mesh.remove_non_manifold_edges()
    mesh.remove_unreferenced_vertices()
    mesh.compute_vertex_normals()
    mesh.compute_triangle_normals()
    return mesh


class LazySeq(Sequence):
    """photos／views 用：取第 i 個時才讀（合併三段有上萬張候選照片，全解析度全部讀進來要 27 GB）。"""

    def __init__(self, items, load):
        self.items, self.load = items, load

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        return self.load(self.items[i])


def choose_views(centers, normals, views, max_range: float = 4.0) -> np.ndarray:
    """每個三角形挑分數最高的照片：正對（法向量・視線）÷ 距離，而且要通過深度遮擋檢查（量到的深度和三角形距離吻合）。
    views：[(內參 3×3, 深度 公尺 H×W, 相機→地圖 4×4)]。回傳每個三角形的照片索引，沒有照片的是 −1。"""
    best_score = np.zeros(len(centers))
    best = np.full(len(centers), -1)
    for ci, (K, depth, T_wc) in enumerate(views):
        T_cw = np.linalg.inv(T_wc)
        pc = centers @ T_cw[:3, :3].T + T_cw[:3, 3]
        z = pc[:, 2]
        ok = (z > 0.2) & (z < max_range)
        zz = np.where(ok, z, 1.0)
        u, v = K[0, 0] * pc[:, 0] / zz + K[0, 2], K[1, 1] * pc[:, 1] / zz + K[1, 2]
        h, w = depth.shape
        ok &= (u >= 2) & (u < w - 2) & (v >= 2) & (v < h - 2)
        view = T_wc[:3, 3] - centers
        dist = np.linalg.norm(view, axis=1)
        cos = np.einsum("ij,ij->i", normals, view) / np.maximum(dist, 1e-9)
        ok &= cos > 0.2
        idx = np.flatnonzero(ok)
        d = depth[v[idx].astype(int), u[idx].astype(int)]
        idx = idx[(d > 0) & (np.abs(d - z[idx]) < 0.04 + 0.02 * z[idx])]
        score = cos[idx] / dist[idx]
        better = score > best_score[idx]
        best_score[idx[better]] = score[better]
        best[idx[better]] = ci
    return best


def atlas_layout(n_tri: int, cell: int, tex: int):
    """每個三角形在 tex×tex 的貼圖上分到一格 cell×cell，三角形頂點在格內 (1,1)、(c−2,1)、(1,c−2)。
    回傳 (各格左上角 n×2、格內 texel 中心 m×2、這些 texel 的重心座標 m×3、三個角的像素座標 3×2)。
    texel 往外多取 1.5 px，接縫取樣時不會吃到旁邊的格子或黑底。"""
    per_row = tex // cell
    if per_row * per_row < n_tri:
        raise ValueError(f"{n_tri} 個三角形放不進 {tex}² 的貼圖（每格 {cell} px 最多 {per_row * per_row} 個）")
    i = np.arange(n_tri)
    origin = np.stack([(i % per_row) * cell, (i // per_row) * cell], 1)
    jj, ii = np.mgrid[0:cell, 0:cell]
    px = np.stack([ii.ravel() + 0.5, jj.ravel() + 0.5], 1)
    s = cell - 3.0
    b1, b2 = (px[:, 0] - 1) / s, (px[:, 1] - 1) / s
    b0 = 1 - b1 - b2
    inside = (b0 > -1.5 / s) & (b1 > -1.5 / s) & (b2 > -1.5 / s)
    bary = np.clip(np.stack([b0, b1, b2], 1)[inside], 0, 1)
    bary /= bary.sum(1, keepdims=True)
    corners = np.array([[1.0, 1.0], [cell - 2.0, 1.0], [1.0, cell - 2.0]])
    return origin, px[inside], bary, corners


def _remap(img, u, v):
    """cv2.remap 的對照表邊長要 < 32767：攤平後排成 1024 寬再還原。"""
    n = len(u)
    pad = -n % 1024
    u, v = np.pad(u, (0, pad)).reshape(-1, 1024), np.pad(v, (0, pad)).reshape(-1, 1024)
    return cv2.remap(img, u.astype(np.float32), v.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).reshape(-1, 3)[:n]


CELL, TEX = 12, 8192  # 每個三角形在貼圖上分到 CELL×CELL px；一張貼圖 TEX×TEX


def atlas_capacity(cell: int = CELL, tex: int = TEX) -> int:
    """一張貼圖放得下幾個三角形。"""
    return (tex // cell) ** 2


def bake(V, F, vertex_colors, best, photos, cell: int = CELL, tex: int = TEX):
    """photos：[(內參 3×3, BGR 去畸變全解析度, 相機→地圖 4×4)]，索引對應 best。沒有照片的三角形用頂點色（RGB 0–1）。
    回傳 (貼圖 BGR tex×tex×3, 每個三角形三個角的 UV n×3×2，OBJ 慣例 v 往上)。"""
    origin, px, bary, corners = atlas_layout(len(F), cell, tex)
    img = np.zeros((tex, tex, 3), np.uint8)
    tri = V[F]

    def put(sel, colors):
        tx = (origin[sel, 0, None] + px[None, :, 0]).astype(int)
        ty = (origin[sel, 1, None] + px[None, :, 1]).astype(int)
        img[ty, tx] = colors

    none = np.flatnonzero(best < 0)
    if len(none) and len(vertex_colors):
        put(none, (vertex_colors[F[none]].mean(1) * 255).astype(np.uint8)[:, None, ::-1])
    has = np.flatnonzero(best >= 0)
    groups = np.split(has[np.argsort(best[has], kind="stable")], np.flatnonzero(np.diff(np.sort(best[has]))) + 1) if len(has) else []
    for sel in groups:  # 只讀這張貼圖用得到的照片（photos 可以是 LazySeq：一次只在記憶體放一張）
        K, photo, T_wc = photos[int(best[sel[0]])]
        T_cw = np.linalg.inv(T_wc)
        P = np.einsum("pk,tkd->tpd", bary, tri[sel]) @ T_cw[:3, :3].T + T_cw[:3, 3]
        u = (K[0, 0] * P[..., 0] / P[..., 2] + K[0, 2]).ravel()
        v = (K[1, 1] * P[..., 1] / P[..., 2] + K[1, 2]).ravel()
        put(sel, _remap(photo, u, v).reshape(len(sel), len(px), 3))
    uv = (origin[:, None, :] + corners[None]) / tex
    uv[..., 1] = 1 - uv[..., 1]
    return img, uv


def write_obj(out: Path, name: str, V, F, uv, img, per_image: int | None = None) -> Path:
    """<name>_mesh.obj＋<name>.mtl＋<name>.jpg。每個三角形三個角各自一組 vt。
    img 可以是好幾張（bake 一張放不下時）：第 k 張是 <name>.jpg、<name>_1.jpg…，對到 F 的第 k 段（每段 per_image 個，預設 atlas_capacity()）。"""
    imgs = img if isinstance(img, list) else [img]
    names = [name] + [f"{name}_{k}" for k in range(1, len(imgs))]
    for n, im in zip(names, imgs):
        cv2.imwrite(str(out / f"{n}.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 92])
    (out / f"{name}.mtl").write_text("".join(f"newmtl tex{k or ''}\nKa 1 1 1\nKd 1 1 1\nmap_Kd {n}.jpg\n" for k, n in enumerate(names)))
    cap = len(F) if len(imgs) == 1 else per_image or atlas_capacity()
    path = out / f"{name}_mesh.obj"
    with open(path, "w") as f:
        f.write(f"mtllib {name}.mtl\n")
        np.savetxt(f, V, fmt="v %.5f %.5f %.5f")
        np.savetxt(f, uv.reshape(-1, 2), fmt="vt %.7f %.7f")
        vt = np.arange(len(F) * 3).reshape(-1, 3) + 1
        rows = np.stack([F[:, 0] + 1, vt[:, 0], F[:, 1] + 1, vt[:, 1], F[:, 2] + 1, vt[:, 2]], 1)
        for k in range(len(imgs)):
            f.write(f"usemtl tex{k or ''}\n")
            np.savetxt(f, rows[k * cap : (k + 1) * cap], fmt="f %d/%d %d/%d %d/%d")
    return path


def write_base_poses(path: Path, poses: list[tuple[float, np.ndarray]]) -> None:
    """相機（光學座標）位姿 → base_link 位姿檔（TUM 格式），給 scan build 的出生點與 --imu。"""
    from scipy.spatial.transform import Rotation

    lines = ["#timestamp x y z qx qy qz qw"]
    for st, T in poses:
        q = Rotation.from_matrix(T[:3, :3] @ R_BASE_OPTICAL.T).as_quat()
        lines.append(f"{st:.6f} {T[0, 3]:.6f} {T[1, 3]:.6f} {T[2, 3]:.6f} " + " ".join(f"{x:.9f}" for x in q))
    path.write_text("\n".join(lines) + "\n")


def _sharpness(bgr) -> float:
    g = cv2.cvtColor(cv2.resize(bgr, FUSE_SIZE, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


def fuse(frames, out: Path, name: str, preset: Preset, photo_window: int = 3, progress=print) -> Path:
    """frames：match_frames 的結果。寫出網格（正式：貼圖 OBJ；預覽：頂點色 PLY），回傳網格檔路徑。"""
    import open3d as o3d

    t0 = time.time()
    used = frames[:: preset.step]

    def gen():
        for s, row, T in used:
            bgr = undistort(s.reader.color(row.idx), s.maps)
            rgb = cv2.cvtColor(cv2.resize(bgr, FUSE_SIZE, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
            yield rgb, s.aligner(s.reader.depth(row.idx)), s.small.matrix(), T

    progress(f"融合 {len(used)} 幀（格子 {preset.voxel * 100:.0f} cm、深度 {preset.trunc:g} m 內）")
    mesh = integrate(gen(), preset.voxel, preset.trunc, progress)
    faces = face_budget(mesh.get_surface_area(), preset)
    progress(f"網格 {len(mesh.triangles)} 面、表面 {mesh.get_surface_area():.0f} m²，簡化到 {faces} 面（{time.time() - t0:.0f} 秒）")
    mesh = clean(mesh, faces)
    if not len(mesh.triangles):
        raise ValueError("融合出來是空的：位姿和錄影對不上，或深度都在範圍外")
    if not preset.bake:
        path = out / f"{name}_mesh.ply"
        o3d.io.write_triangle_mesh(str(path), mesh)
        progress(f"完成：{len(mesh.triangles)} 面（{time.time() - t0:.0f} 秒）")
        return path

    V, F = np.asarray(mesh.vertices), np.asarray(mesh.triangles)
    order = spatial_order(V[F].mean(1))
    F = F[order]
    centers, normals = V[F].mean(1), np.asarray(mesh.triangle_normals)[order]
    picks = []  # 每 photo_window 幀挑最清楚的一張當候選照片
    for i in range(0, len(frames), photo_window):
        picks.append(max(frames[i : i + photo_window], key=lambda f: _sharpness(f[0].reader.color(f[1].idx))))
    progress(f"候選照片 {len(picks)} 張，替每個三角形挑照片")
    views = LazySeq(picks, lambda p: (p[0].small.matrix(), p[0].aligner(p[0].reader.depth(p[1].idx)).astype(np.float32) / 1000.0, p[2]))
    best = choose_views(centers, normals, views)
    progress(f"有照片的三角形 {np.mean(best >= 0) * 100:.0f}%（沒照片的用頂點色）")
    photos = LazySeq(picks, lambda p: (p[0].color.matrix(), undistort(p[0].reader.color(p[1].idx), p[0].maps), p[2]))
    cap = atlas_capacity()
    imgs, uvs = [], []
    for k in range(0, len(F), cap):  # 一張貼圖放不下就分好幾張（每張 8192²）
        img, uv = bake(V, F[k : k + cap], np.asarray(mesh.vertex_colors), best[k : k + cap], photos)
        imgs.append(img)
        uvs.append(uv)
    if len(imgs) > 1:
        progress(f"貼圖分成 {len(imgs)} 張")
    path = write_obj(out, name, V, F, np.concatenate(uvs), imgs, cap)
    progress(f"完成：{len(F)} 面（{time.time() - t0:.0f} 秒）")
    return path


def add_parser(sub) -> None:
    p = sub.add_parser("fuse", help="RTAB-Map 軌跡＋原始錄影 → TSDF 融合網格＋貼圖（取代 rtabmap-export 的網格）")
    p.add_argument("db", type=Path, help="中間幀也存著的 RTAB-Map db（reprocess --odom）")
    p.add_argument("--raw", type=Path, nargs="+", required=True, help="原始錄影資料夾（合併過的 db 給多段）")
    p.add_argument("--out", type=Path, help="輸出資料夾（預設 data/export/<name>）")
    p.add_argument("--name", help="輸出檔名前綴（預設 db 檔名）")
    p.add_argument("--preview", action="store_true", help="快速預覽：3 cm 格子、每 3 幀融合 1 幀、不烘貼圖")
    p.set_defaults(run=run)


def run(args) -> int:
    from scan.rtab import camera_poses

    name = args.name or args.db.stem
    out = args.out or DATA / "export" / name
    if out.exists() and any(out.iterdir()):
        print(f"{out} 已存在且不是空的")
        return 2
    tmp = out.with_name(out.name + ".partial")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        poses = camera_poses(args.db)
        frames = match_frames(open_segs(args.raw), poses)
        print(f"位姿 {len(poses)} 個，對得上錄影的 {len(frames)} 幀", flush=True)
        if not frames:
            raise ValueError("位姿的時間戳記和錄影都對不上：--raw 給錯段了？")
        fuse(frames, tmp, name, PREVIEW if args.preview else FULL, progress=lambda m: print(m, flush=True))
        write_base_poses(tmp / f"{name}_poses.txt", poses)
        if out.exists():
            out.rmdir()
        tmp.rename(out)
    except BaseException as e:
        shutil.rmtree(tmp, ignore_errors=True)
        if isinstance(e, (OSError, ValueError, RuntimeError)):
            print(f"融合失敗：{e}")
            return 2
        raise
    return 0
