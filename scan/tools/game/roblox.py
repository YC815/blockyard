"""roblox.py：遊戲版 scene.glb → Roblox Studio 要的檔（槍戰地圖用）。
  1. roblox.py split <模型資料夾> <輸出資料夾> [--origin X Y Z]
       school.glb         畫面網格：沒貼圖的依「格子＋顏色＋透明度」併成一塊，有貼圖的一個節點一塊，
                          發光的（燈罩、LED、窗外天空）自己一塊；名稱 ASCII
       parts.json         名稱 → src（來源節點清單）、rgb（sRGB）、alpha、tex，發光的多 material: "Neon"
       apply_colors.luau  套顏色、透明度、材質（發光 Neon、其餘 SmoothPlastic），關掉 MeshPart 碰撞，模型設 Persistent 串流，
                          把 Lighting／Atmosphere 調成接近網頁走動模式（檔頭開關）；有給 --origin 會順便把模型原點搬過去
     --vcolor：顏色改寫成頂點色，同格不同色也併一塊，塊數再少六倍；apply 只把 Color 設白（發光的照舊分色）。
  2. Studio：Import 3D 選 school.glb（Scale Unit 選 Meter、勾 Anchored）→ 在 Explorer 選取匯入的模型
     → apply_colors.luau 整段貼進 Command Bar 按 Enter。Output 會印出模型原點。
     （Import 3D 不讀 glTF 材質的 baseColorFactor，顏色只能事後套。）
  3. roblox.py data <模型資料夾> <輸出資料夾> --origin X Y Z（上一步印的原點）
       arena.rbxmx        Model Arena：Colliders 隱形碰撞方塊、Shelves 書櫃擋塊、Lights 燈（PointLight，抽稀過，參數見 LIGHT_*）、
                          Bounds 接底板和屋頂；Persistent 串流
       place_arena.luau   把 Arena 搬回設計位置（Import Roblox Model 會把它往上推到不重疊，玩家會掉穿）
       colliders.json／shelves.json／lights.json 照舊（舊流程用；lights.json 是全部燈位）
  4. Studio：右鍵 Workspace → Import Roblox Model 選 arena.rbxmx → place_arena.luau 整段貼進 Command Bar 按 Enter。
座標：Roblox = (-s·x, s·y, -s·z) + origin，s = 1/0.28（Studio 匯入 glTF 會繞 Y 轉 180°）。
MeshPart 只負責畫面；拆過的網格面是零厚度平面，精確碰撞會漏，所以碰撞全靠另外算的方塊。"""
import argparse
import io
import json
import re
import struct
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
import trimesh
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

S = 1 / 0.28  # 1 m = 3.57 stud
A = np.diag([-1.0, 1.0, -1.0])  # Studio 匯入 glTF 會繞 Y 轉 180°
CELL = 16.0  # 畫面網格分組的格子（m）。地圖才 25×41 m、整張都在串流半徑內，塊數（draw call）比剔除重要
FACE_CAP = 18000  # Studio 一個 MeshPart 最多約 2 萬面

# 不擋人也不擋子彈：貼牆的照片、小擺設、燈
NOCOL = re.compile(
    r"(lamp|light|^photo_|poster|sign|_btn|socket|switch|sticky|notice|flyer|intercom|mural|chalk|nosmoke|vent|_fan|"
    r"projector|screen_fabric|led_|text|label|exit|^cshelf_(book|bottle|plush|fig|flower|helmet|card|wrap)|^gmRoom_book|"
    r"leaf|flower|stem|ivy|lavender|string|soil|paper|cord|chain|seam|knob|handle|sticker)",
    re.I,
)
STRUCT = re.compile(r"(wall|floor|ceil|slab|soffit|glass|door|bookshelf|cshelf_wood|stage|panel|window|col|beam|lintel)", re.I)
SHELF = re.compile(r"^(cshelf_wood|走廊/bookshelf|gmRoom_wood|gmRoom_inside)$")
# 會發光的：材質有 emissive，或名稱是燈罩發光面／LED／窗外天空 → 自己一塊 MeshPart，Studio 設 Neon
GLOW = re.compile(r"(glow|_led(_|$)|^led_|sky)", re.I)


def srgb(c):
    return [round(255 * (12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055)) for x in c]


def linear(rgb):
    c = np.asarray(rgb, float) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def world_meshes(glb):
    sc = trimesh.load(glb, force="scene")
    for node in sc.graph.nodes_geometry:
        T, g = sc.graph[node]
        m = sc.geometry[g].copy()
        m.apply_transform(T)
        yield node, m


# ---------- split：畫面網格 ----------


def material_of(g):
    mat = getattr(g.visual, "material", None)
    bc = getattr(mat, "baseColorFactor", None)
    bc = np.asarray([1, 1, 1, 1] if bc is None else bc, float).ravel()
    if bc.max() > 1.0:
        bc = bc / 255.0
    if len(bc) < 4:
        bc = np.append(bc, 1.0)
    em = getattr(mat, "emissiveFactor", None)
    em = 0.0 if em is None else float(np.max(em))
    return bc, getattr(mat, "baseColorTexture", None), getattr(mat, "alphaMode", None), em


def components(V, F):
    """依位置焊接後的連通塊編號（每個面一個）。"""
    _, inv = np.unique(np.round(V * 1e5).astype(np.int64), axis=0, return_inverse=True)
    f = inv.ravel()[F]
    n = int(f.max()) + 1
    rows = np.concatenate([f[:, 0], f[:, 1]])
    cols = np.concatenate([f[:, 1], f[:, 2]])
    _, lab = connected_components(coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(n, n)), directed=False)
    return lab[f[:, 0]]


def weld(tri, uv=None, col=None):
    """三角形（m×3×3）→ 索引網格。同位置、同面法線（、同 UV、同顏色）才共用頂點，所以還是平面著色；丟掉退化面。"""
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(n, axis=1)
    ok = ln > 1e-12
    tri, n = tri[ok], n[ok] / ln[ok, None]
    if col is not None:
        col = np.repeat(col[ok], 3, axis=0)
    pos = tri.reshape(-1, 3)
    nrm = np.repeat(n, 3, axis=0)
    cols = [np.round(pos * 1e5), np.round(nrm * 1e3)]
    if uv is not None:
        uv = uv[ok].reshape(-1, 2)
        cols.append(np.round(uv * 1e5))
    if col is not None:
        cols.append(col)
    _, first, inv = np.unique(np.hstack(cols).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    idx = inv.ravel().reshape(-1, 3)
    keep = (idx[:, 0] != idx[:, 1]) & (idx[:, 1] != idx[:, 2]) & (idx[:, 0] != idx[:, 2])  # 焊完縮成線的極小面
    out = {"pos": pos[first], "nrm": nrm[first], "idx": idx[keep]}
    if uv is not None:
        out["uv"] = uv[first]
    if col is not None:
        out["col"] = col[first]
    return out


def chunks(pieces):
    """[(src, tri, 每面附帶資料 or None)] 依面數上限分批；單一塊超過上限就照面切。"""
    flat = []
    for src, tri, ext in pieces:
        for s in range(0, len(tri), FACE_CAP):
            flat.append((src, tri[s : s + FACE_CAP], None if ext is None else ext[s : s + FACE_CAP]))
    batch, nf = [], 0
    for p in flat:
        if batch and nf + len(p[1]) > FACE_CAP:
            yield batch
            batch, nf = [], 0
        batch.append(p)
        nf += len(p[1])
    if batch:
        yield batch


def split(model, out, cell=CELL, origin=None, vcolor=False):
    """vcolor：顏色寫進頂點色（COLOR_0，sRGB），同格不同色也併成一塊；Studio 端 MeshPart.Color 設白。"""
    groups = {}  # (格子 or big, rgb（vcolor 時 None）, alpha) → [(src, tri, 每面顏色 or None, 中心)]
    textured = []  # (src, tri, uv, bc, img, alphaMode)；有貼圖的發光物目前沒有，照一般貼圖處理
    for node, g in world_meshes(model / "scene.glb"):
        if not len(g.faces):
            continue
        bc, img, amode, em = material_of(g)
        glow = em > 0 or GLOW.search(node) is not None
        V, F = np.asarray(g.vertices, float), np.asarray(g.faces)
        if img is not None:
            uv = np.asarray(g.visual.uv, float)
            textured.append((node, V[F], uv[F], bc, img, amode))
            continue
        rgb, alpha = tuple(srgb(bc[:3])), round(float(bc[3]), 3)
        lab = components(V, F)
        tri = V[F]
        order = np.argsort(lab, kind="stable")
        starts = np.r_[0, np.cumsum(np.bincount(lab))[:-1]]
        lo = np.minimum.reduceat(tri.min(1)[order], starts)
        hi = np.maximum.reduceat(tri.max(1)[order], starts)
        for c, fs in enumerate(np.split(order, starts[1:])):
            big = max(hi[c, 0] - lo[c, 0], hi[c, 2] - lo[c, 2]) > cell * 1.5
            mid = (lo[c] + hi[c]) / 2
            where = "big" if big else (int(mid[0] // cell), int(mid[2] // cell))
            vc = vcolor and not glow  # 發光的照顏色分塊、不寫頂點色（Neon 吃 Color）
            col = np.tile(np.array(rgb, np.uint8), (len(fs), 1)) if vc else None
            groups.setdefault((where, None if vc else rgb, alpha, glow), []).append((node, tri[fs], col, mid))

    parts, info, mats = [], {}, {}
    for (where, rgb, alpha, glow), pieces in sorted(groups.items(), key=lambda kv: str(kv[0])):
        vc = rgb is None
        pieces.sort(key=lambda p: (round(p[3][0] / 2), round(p[3][2] / 2)))  # 同一批空間上靠在一起
        rgb = rgb or (255, 255, 255)
        for batch in chunks([p[:3] for p in pieces]):
            name = f"m{len(parts):03d}"
            mesh = weld(np.concatenate([p[1] for p in batch]), col=np.concatenate([p[2] for p in batch]) if vc else None)
            lin = [round(v, 5) for v in linear(rgb)]  # glb 裡的顏色只給預覽用，Studio 不讀
            mesh["mat"] = mats.setdefault((rgb, alpha, vc), {"name": "c%02x%02x%02x_%d" % (*rgb, round(alpha * 100)),
                                                         "bc": [*lin, alpha], "blend": alpha < 1})
            parts.append((name, mesh))
            info[name] = {"src": sorted({p[0] for p in batch}), "rgb": list(rgb), "alpha": alpha, "tex": False}
            if glow:
                info[name]["material"] = "Neon"
    for node, tri, uv, bc, img, amode in textured:
        for batch in chunks([(node, tri, uv)]):
            name = f"t{len(parts):03d}"
            mesh = weld(np.concatenate([p[1] for p in batch]), np.concatenate([p[2] for p in batch]))
            alpha = round(float(bc[3]), 3)
            mesh["mat"] = {"name": name, "bc": [round(float(v), 5) for v in bc], "img": img,
                           "blend": alpha < 1 or amode == "BLEND"}
            parts.append((name, mesh))
            info[name] = {"src": [node], "rgb": srgb(bc[:3]), "alpha": alpha, "tex": True}
    write_glb(out / "school.glb", parts)
    (out / "parts.json").write_text(json.dumps(info, ensure_ascii=False))
    (out / "apply_colors.luau").write_text(apply_colors_luau(info, origin))
    print("parts", len(parts), "faces", sum(len(m["idx"]) for _, m in parts), "verts", sum(len(m["pos"]) for _, m in parts))


def write_glb(path, parts):
    """最小 glTF 2.0 writer：每塊一個 node＋mesh（同名，跟舊版一樣），POSITION/NORMAL（/TEXCOORD_0），uint16 索引。"""
    bins, views, acc = [], [], []
    nbytes = 0

    def view(data, target=None):
        nonlocal nbytes
        pad = (-nbytes) % 4
        if pad:
            bins.append(b"\0" * pad)
            nbytes += pad
        v = {"buffer": 0, "byteOffset": nbytes, "byteLength": len(data)}
        if target:
            v["target"] = target
        views.append(v)
        bins.append(data)
        nbytes += len(data)
        return len(views) - 1

    def accessor(arr, ctype, typ, target, minmax=False):
        a = {"bufferView": view(arr.tobytes(), target), "componentType": ctype, "count": len(arr), "type": typ}
        if minmax:
            a["min"], a["max"] = arr.min(0).tolist(), arr.max(0).tolist()
        acc.append(a)
        return len(acc) - 1

    materials, mat_ix, images, textures, meshes, nodes = [], {}, [], [], [], []
    for name, m in parts:
        mat = m["mat"]
        if id(mat) not in mat_ix:
            pbr = {"baseColorFactor": mat["bc"], "metallicFactor": 0.0, "roughnessFactor": 0.8}
            if "img" in mat:
                im = mat["img"]
                buf = io.BytesIO()
                if im.mode in ("RGBA", "LA", "P"):
                    im.save(buf, "PNG")
                    mime = "image/png"
                else:
                    im.convert("RGB").save(buf, "JPEG", quality=90)
                    mime = "image/jpeg"
                images.append({"bufferView": view(buf.getvalue()), "mimeType": mime})
                textures.append({"source": len(images) - 1, "sampler": 0})
                pbr["baseColorTexture"] = {"index": len(textures) - 1}
            mt = {"name": mat["name"], "pbrMetallicRoughness": pbr, "doubleSided": True}
            if mat["blend"]:
                mt["alphaMode"] = "BLEND"
            materials.append(mt)
            mat_ix[id(mat)] = len(materials) - 1
        attrs = {
            "POSITION": accessor(m["pos"].astype(np.float32), 5126, "VEC3", 34962, True),
            "NORMAL": accessor(m["nrm"].astype(np.float32), 5126, "VEC3", 34962),
        }
        if "uv" in m:
            uv = m["uv"].astype(np.float32).copy()
            uv[:, 1] = 1 - uv[:, 1]  # trimesh 讀進來翻過 v
            attrs["TEXCOORD_0"] = accessor(uv, 5126, "VEC2", 34962)
        if "col" in m:  # 每個元素要 4 byte 對齊，所以用 RGBA
            rgba = np.hstack([m["col"], np.full((len(m["col"]), 1), 255)]).astype(np.uint8)
            attrs["COLOR_0"] = accessor(rgba, 5121, "VEC4", 34962)
            acc[-1]["normalized"] = True
        idx = m["idx"].ravel()
        small = len(m["pos"]) < 65536
        ind = accessor(idx.astype(np.uint16 if small else np.uint32), 5123 if small else 5125, "SCALAR", 34963)
        meshes.append({"name": name, "primitives": [{"attributes": attrs, "indices": ind, "material": mat_ix[id(mat)]}]})
        nodes.append({"name": name, "mesh": len(meshes) - 1})
    gl = {"asset": {"version": "2.0", "generator": "scan roblox.py"}, "scene": 0,
          "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes, "materials": materials,
          "accessors": acc, "bufferViews": views, "buffers": [{"byteLength": nbytes}]}
    if images:
        gl.update(images=images, textures=textures, samplers=[{}])
    bn = b"".join(bins)
    bn += b"\0" * ((-len(bn)) % 4)
    gl["buffers"][0]["byteLength"] = len(bn)
    js = json.dumps(gl, separators=(",", ":")).encode()
    js += b" " * ((-len(js)) % 4)
    total = 12 + 8 + len(js) + 8 + len(bn)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(bn), 0x004E4942) + bn)


# 網頁走動模式（viewer/src/lights.ts）的打底是 HemisphereLight(白, 地面 0x8a7a66, 1.0)，沒有太陽、沒有天空反射。
# three 的打底亮度 = 反照率 × mix(地面, 天空)/π（線性）：牆（法線水平）≈ 0.20、地板 0.32、天花板 0.08。
# Roblox 室內只有一個均勻的 Ambient，取牆的值 (0.200, 0.190, 0.180) 線性 → sRGB (124, 121, 118)；
# Studio 實測偏暗，提到 (150, 146, 140)。
# 天空反射（EnvironmentDiffuseScale）關掉：網頁沒有，而且就是它讓室內牆偏藍灰。
LIGHTING = {
    "Ambient": "Color3.fromRGB(150, 146, 140)",
    "OutdoorAmbient": "Color3.fromRGB(150, 146, 140)",  # 窗邊照得到天空的地方也一樣，不要偏藍
    "EnvironmentDiffuseScale": "0",
    "Brightness": "1",  # 太陽：網頁沒有，調弱，免得窗邊一塊死白
    "ClockTime": "12",  # 太陽在頭頂，幾乎不會斜射進窗
    "ExposureCompensation": "0",
}
ATMOSPHERE = {"Density": "0.1", "Haze": "0"}  # Lighting 底下有 Atmosphere 才改：室內不要霧


def apply_colors_luau(info, origin=None):
    rows = []
    for name, r in info.items():
        mat = '"%s"' % r["material"] if r.get("material") else "nil"
        rows.append('\t%s = {%d, %d, %d, %g, %d, %s},' % (name, *r["rgb"], round(1 - r["alpha"], 3), 1 if r["tex"] else 0, mat))
    org = "nil" if origin is None else "Vector3.new(%g, %g, %g)" % tuple(origin)
    light = "\n".join(f"\t{k} = {v}," for k, v in LIGHTING.items())
    atmo = "\n".join(f"\t{k} = {v}," for k, v in ATMOSPHERE.items())
    return f"""-- roblox.py split 產生。Explorer 選取 Import 3D 匯入的模型，整段貼進 Command Bar 按 Enter（可 Ctrl+Z 復原）。
-- 依 MeshPart 名稱套顏色、透明度；MeshPart 只負責畫面，碰撞全關（碰撞用 arena.rbxmx 的方塊）。
local ORIGIN = {org} -- 模型原點要放的位置（stud）；nil = 不搬
local SET_LIGHTING = true -- 順便把 Lighting 調成接近網頁走動模式（只改下面幾個屬性，不動效果物件；改前值會印出來）
local LIGHTING = {{
{light}
}}
local ATMOSPHERE = {{
{atmo}
}}
-- 名稱 = {{R, G, B, Transparency, 有貼圖(1 = 不改顏色), Material(nil = SmoothPlastic)}}
local D = {{
{chr(10).join(rows)}
}}

local Selection = game:GetService("Selection")
local CHS = game:GetService("ChangeHistoryService")
local model = Selection:Get()[1]
if not (model and model:IsA("Model")) then
	model = workspace:FindFirstChild("school")
end
assert(model and model:IsA("Model"), "先在 Explorer 選取匯入的模型")

-- glTF 匯入是 Model（節點，可能多 _Node 尾巴）包 MeshPart，名字可能掛在任一層
local function lookup(p: Instance)
	while p and p ~= model do
		local r = D[(p.Name:gsub("_Node$", ""))]
		if r then
			return r
		end
		p = p.Parent
	end
	return nil
end

local rec = CHS:TryBeginRecording("ApplyColors")
local hit, miss, i = 0, {{}}, 0
for _, p in model:GetDescendants() do
	if not p:IsA("MeshPart") then
		continue
	end
	p.Anchored = true
	p.CanCollide = false
	p.CanQuery = false
	p.CanTouch = false
	pcall(function()
		p.CollisionFidelity = Enum.CollisionFidelity.Box
	end)
	local r = lookup(p)
	if r then
		hit += 1
		if r[5] == 0 then
			p.Color = Color3.fromRGB(r[1], r[2], r[3])
		end
		p.Transparency = r[4]
		if r[6] then
			p.Material = Enum.Material[r[6]]
			p.CastShadow = false
		else
			p.Material = Enum.Material.SmoothPlastic -- Plastic 的顆粒紋在牆上很明顯
		end
	else
		table.insert(miss, p.Name)
	end
	i += 1
	if i % 200 == 0 then
		task.wait()
	end
end
if ORIGIN then
	model:PivotTo(model:GetPivot().Rotation + ORIGIN)
end
model.ModelStreamingMode = Enum.ModelStreamingMode.Persistent -- 開了 StreamingEnabled 也一次載完，不會晚出現
if SET_LIGHTING then
	local Lighting = game:GetService("Lighting")
	local function show(v)
		if typeof(v) == "Color3" then
			return string.format("Color3.fromRGB(%d, %d, %d)", math.floor(v.R * 255 + 0.5), math.floor(v.G * 255 + 0.5), math.floor(v.B * 255 + 0.5))
		end
		return tostring(v)
	end
	local undo = {{}}
	for k, v in LIGHTING do
		table.insert(undo, string.format("game.Lighting.%s = %s", k, show(Lighting[k])))
		Lighting[k] = v
	end
	local atmosphere = Lighting:FindFirstChildOfClass("Atmosphere")
	if atmosphere then
		for k, v in ATMOSPHERE do
			table.insert(undo, string.format("game.Lighting.%s.%s = %s", atmosphere.Name, k, show(atmosphere[k])))
			atmosphere[k] = v
		end
	end
	print("Lighting 改前值（要復原就貼回 Command Bar）：\\n" .. table.concat(undo, "\\n"))
end
if rec then
	CHS:FinishRecording(rec, Enum.FinishRecordingOperation.Commit)
end
local o = model:GetPivot().Position
print(string.format("套色 %d 塊，對不到 %d 塊 %s", hit, #miss, table.concat(miss, ","):sub(1, 300)))
print(string.format("模型原點（給 roblox.py data --origin）：%.4f %.4f %.4f", o.X, o.Y, o.Z))
"""


# ---------- data：碰撞方塊、書櫃擋塊、燈 ----------


def to_roblox(p, origin):
    return A @ np.asarray(p) * S + origin


def boxes_of(m, depth=0, maxdepth=3):
    """接近方塊（凸包填滿 OBB 65% 以上）就用一個 OBB，不然沿最長軸切半再試。回傳 [(transform, extents)]"""
    if len(m.faces) == 0:
        return []
    try:
        obb = m.bounding_box_oriented
    except Exception:
        return []
    ext = obb.primitive.extents
    if ext.max() < 0.12:
        return []
    try:
        hv = m.convex_hull.volume
    except Exception:
        hv = 0.0
    fill = hv / max(np.prod(np.maximum(ext, 1e-3)), 1e-9)
    if fill > 0.65 or ext.min() < 0.06 or depth >= maxdepth or ext.max() < 0.6:
        return [(obb.primitive.transform, ext)]
    T = obb.primitive.transform
    c = m.triangles_center @ T[:3, np.argmax(ext)]
    mid = np.median(c)
    res = []
    for mask in (c <= mid, c > mid):
        idx = np.nonzero(mask)[0]
        if len(idx):
            res += boxes_of(m.submesh([idx], append=True), depth + 1, maxdepth)
    return res


def colliders(model, origin):
    """[(位置, 旋轉 3×3（欄 = 三軸）, 尺寸, 來源名)]，Roblox 座標、全精度。"""
    rows = []
    for node, m in world_meshes(model / "scene.glb"):
        if NOCOL.search(node):
            continue
        # 合併重複頂點才找得到真的連通塊（glb 每個面各自一份頂點）
        k = trimesh.Trimesh(m.vertices.copy(), m.faces.copy(), process=False)
        k.merge_vertices(merge_tex=True, merge_norm=True)
        labels = trimesh.graph.connected_component_labels(k.face_adjacency, node_count=len(k.faces))
        struct_ = STRUCT.search(node) is not None
        for lab in np.unique(labels):
            comp = k.submesh([np.nonzero(labels == lab)[0]], append=True)
            lo, hi = comp.bounds
            if (hi - lo).max() < (0.25 if struct_ else 0.45) and "floor" not in node:
                continue
            for Tb, ext in boxes_of(comp, 0, 3 if struct_ else 1):
                R = Tb[:3, :3].copy()
                if np.linalg.det(R) < 0:
                    R[:, 2] *= -1
                rows.append((to_roblox(Tb[:3, 3], origin), A @ R @ A, np.maximum(ext * S, 0.2), node))
    return rows


def collider_json(rows):
    return [[round(float(x), 3) for x in [*p, *R[:, 0], *R[:, 1], *R[:, 2], *size]] + [node] for p, R, size, node in rows]


def merge_boxes(boxes, tol=0.01):
    """軸對齊方塊 [cx, cy, cz, sx, sy, sz]：另外兩軸位置、尺寸都一樣，第三軸接上或重疊 → 併成一塊（聯集剛好還是方塊）。"""
    boxes = [(np.array(b[:3], float), np.array(b[3:6], float)) for b in boxes]
    changed = True
    while changed:
        changed = False
        for ax in range(3):
            o = [a for a in range(3) if a != ax]
            buckets = {}
            for c, sz in boxes:
                buckets.setdefault(tuple(np.round(np.r_[c[o], sz[o]] / tol).astype(int)), []).append((c, sz))
            boxes = []
            for bs in buckets.values():
                bs.sort(key=lambda b: b[0][ax] - b[1][ax] / 2)
                c, sz = bs[0]
                lo, hi = c[ax] - sz[ax] / 2, c[ax] + sz[ax] / 2
                for c2, sz2 in bs[1:]:
                    lo2, hi2 = c2[ax] - sz2[ax] / 2, c2[ax] + sz2[ax] / 2
                    if lo2 <= hi + tol:
                        hi = max(hi, hi2)
                        changed = True
                        continue
                    boxes.append(_span(c, sz, ax, lo, hi))
                    c, sz, lo, hi = c2, sz2, lo2, hi2
                boxes.append(_span(c, sz, ax, lo, hi))
    return [[*c, *sz] for c, sz in boxes]


def _span(c, sz, ax, lo, hi):
    c, sz = c.copy(), sz.copy()
    c[ax], sz[ax] = (lo + hi) / 2, hi - lo
    return c, sz


def drop_contained(rows, tol=0.02):
    """整塊被另一塊包住的方塊丟掉（聯集不變）。大的先留，一樣大的只留一塊。"""
    P = np.array([r[0] for r in rows], float)
    R = np.array([r[1] for r in rows], float)
    H = np.array([r[2] for r in rows], float) / 2
    signs = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
    corners = P[:, None, :] + np.einsum("nij,nkj->nki", R, signs[None] * H[:, None, :])
    keep = []
    for b in np.argsort(-np.prod(H, axis=1), kind="stable"):
        if keep:
            k = np.array(keep)
            loc = np.einsum("nji,nkj->nki", R[k], corners[b][None] - P[k][:, None, :])  # b 的 8 角在各塊座標
            if (np.abs(loc) <= H[k][:, None, :] + tol).all(axis=(1, 2)).any():
                continue
        keep.append(b)
    return [rows[i] for i in sorted(keep)]


def shelves(model, origin, floor_y, cell=0.2):
    """書櫃表面取樣點投影到俯視 0.2 m 格子，每格高度取最高點，沿 x 合併成一排排方塊。"""
    cells = {}
    for node, m in world_meshes(model / "scene.glb"):
        if not SHELF.match(node):
            continue
        pts, _ = trimesh.sample.sample_surface_even(m, 200000)
        pts = pts[pts[:, 1] > floor_y + 0.045]
        for (i, j), y in zip(map(tuple, np.floor(pts[:, [0, 2]] / cell).astype(int)), pts[:, 1]):
            cells[(i, j)] = max(cells.get((i, j), -9), y)
    rows = {}
    for (i, j), y in cells.items():
        rows.setdefault(j, []).append((i, round(y * 4) / 4))
    boxes = []
    for j, lst in rows.items():
        lst.sort()
        start, prev, h = lst[0][0], lst[0][0], lst[0][1]
        for i, y in lst[1:] + [(None, None)]:
            if i is not None and i == prev + 1 and y == h:
                prev = i
                continue
            x0, x1, z0, z1 = start * cell, (prev + 1) * cell, j * cell, (j + 1) * cell
            p = to_roblox([(x0 + x1) / 2, (floor_y + h) / 2, (z0 + z1) / 2], origin)
            boxes.append([round(float(v), 3) for v in [*p, (x1 - x0) * S, (h - floor_y) * S, (z1 - z0) * S]])
            if i is not None:
                start, prev, h = i, i, y
    return boxes


# ---------- arena.rbxmx ----------

# 燈：照網頁走動模式 PointLight(0xfff2e0, 4, 7 m, decay 1.5)。網頁是點光源、四面八方都照、不算陰影，
# 所以用 PointLight（SurfaceLight 只往下照一個錐形，天花板和燈旁的牆會比網頁暗）。
# Range ≈ 7 m ÷ 0.28 = 25 stud，抽稀後補一點 → 26。Brightness 沒有一對一換算，Studio 實測 0.7。
# 燈位原本間距約 9 stud，range 25 時同一點最多 21 盞重疊，Future 光照會輪流丟燈造成閃爍：
# 照 (Z, X) 排序貪婪挑，跟已挑的燈距離都 ≥ LIGHT_MIN_SPACING 才留（74 → 15 盞），沒挑到的不輸出。
# Shadows 關：網頁本來就沒陰影，而且陰影燈很吃效能。代價是光會穿牆照到隔壁（網頁也一樣）。
LIGHT_CLASS = "PointLight"
LIGHT_RANGE = 26
LIGHT_BRIGHTNESS = 0.7
LIGHT_COLOR = (1.0, 0xF2 / 255, 0xE0 / 255)
LIGHT_SHADOWS = False
LIGHT_MIN_SPACING = 20  # stud


def thin_lights(lights, spacing=LIGHT_MIN_SPACING):
    keep = []
    for p in sorted(lights, key=lambda p: (p[2], p[0])):
        if all(np.linalg.norm(np.subtract(p, k)) >= spacing for k in keep):
            keep.append(p)
    return keep


def rbxmx(path, collider_rows, shelf_rows, light_rows, bounds):
    """Roblox XML model：Model Arena → Folder Colliders／Shelves／Lights／Bounds。"""
    ref = iter(range(1, 1 << 30))
    out = ['<roblox xmlns:xmime="http://www.w3.org/2005/05/xmlmime" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
           'xsi:noNamespaceSchemaLocation="http://www.roblox.com/roblox.xsd" version="4">',
           "<External>null</External>", "<External>nil</External>"]

    def num(v):
        return "%.6g" % float(v)

    def open_item(cls, name, props=""):
        out.append(f'<Item class="{cls}" referent="RBX{next(ref):08X}"><Properties>'
                   f'<string name="Name">{escape(name)}</string>{props}</Properties>')

    def part(name, pos, R, size, collide):
        cf = "".join(f"<{k}>{num(v)}</{k}>" for k, v in zip("XYZ", pos))
        cf += "".join(f"<R{i}{j}>{num(R[i][j])}</R{i}{j}>" for i in range(3) for j in range(3))
        flag = "true" if collide else "false"
        open_item("Part", name,
                  f'<bool name="Anchored">true</bool><bool name="CanCollide">{flag}</bool>'
                  f'<bool name="CanQuery">{flag}</bool><bool name="CanTouch">false</bool>'
                  f'<bool name="CastShadow">false</bool><float name="Transparency">1</float>'
                  f'<CoordinateFrame name="CFrame">{cf}</CoordinateFrame>'
                  f'<Vector3 name="size"><X>{num(size[0])}</X><Y>{num(size[1])}</Y><Z>{num(size[2])}</Z></Vector3>')

    I3 = np.eye(3)
    open_item("Model", "Arena", '<token name="ModelStreamingMode">2</token>')  # Enum.ModelStreamingMode.Persistent
    open_item("Folder", "Colliders")
    for p, R, size, node in collider_rows:
        part(node, p, R, size, True)
        out.append("</Item>")
    out.append("</Item>")
    open_item("Folder", "Shelves")
    for p, R, size, _ in shelf_rows:
        part("ShelfWall", p, R, size, True)
        out.append("</Item>")
    out.append("</Item>")
    open_item("Folder", "Lights")
    for p in light_rows:
        part("FixtureLight", p, I3, (0.6, 0.05, 0.6), False)
        extra = '<token name="Face">4</token><float name="Angle">150</float>' if LIGHT_CLASS == "SurfaceLight" else ""
        open_item(LIGHT_CLASS, LIGHT_CLASS,
                  f'{extra}<float name="Range">{num(LIGHT_RANGE)}</float><float name="Brightness">{num(LIGHT_BRIGHTNESS)}</float>'
                  f'<bool name="Shadows">{"true" if LIGHT_SHADOWS else "false"}</bool>'
                  '<Color3 name="Color"><R>%s</R><G>%s</G><B>%s</B></Color3>' % tuple(map(num, LIGHT_COLOR)))
        out.append("</Item></Item>")
    out.append("</Item>")
    open_item("Folder", "Bounds")
    for name, p, size in bounds:
        part(name, p, I3, size, True)
        out.append("</Item>")
    out.append("</Item>")
    out.append("</Item></roblox>")
    Path(path).write_text("\n".join(out), encoding="utf-8")


def bounds_boxes(sc, origin):
    """地板下的接底板（頂面 = 模型最低點）、屋頂板（底面 = 最高點上 0.05），四邊各多 10 stud。"""
    lo, hi = np.array(sc["bounds"]["min"]), np.array(sc["bounds"]["max"])
    corners = np.array([to_roblox([x, y, z], origin) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    a, b = corners.min(0), corners.max(0)
    cx, cz, sx, sz = (a[0] + b[0]) / 2, (a[2] + b[2]) / 2, b[0] - a[0] + 20, b[2] - a[2] + 20
    return [("CatchFloor", (cx, a[1] - 1, cz), (sx, 2, sz)), ("Roof", (cx, b[1] + 1.05, cz), (sx, 2, sz))]


def data(model, out, origin):
    sc = json.loads((model / "scene.json").read_text())
    floor_y = sc["bounds"]["min"][1] + 0.05
    cols = colliders(model, origin)
    (out / "colliders.json").write_text(json.dumps(collider_json(cols), ensure_ascii=False))
    shel = shelves(model, origin, floor_y)
    (out / "shelves.json").write_text(json.dumps(shel))
    lights = [[round(float(v), 2) for v in to_roblox(p, origin)] for p in sc["lights"]]
    (out / "lights.json").write_text(json.dumps(lights))
    mc = drop_contained(cols)
    ms = [(b[:3], np.eye(3), b[3:], "ShelfWall") for b in merge_boxes(shel)]
    ml = thin_lights(lights)
    bounds = bounds_boxes(sc, origin)
    rbxmx(out / "arena.rbxmx", mc, ms, ml, bounds)
    (out / "place_arena.luau").write_text(place_arena_luau(bounds[0][1]))
    print("colliders", len(cols), "→", len(mc), "shelves", len(shel), "→", len(ms), "lights", len(lights), "→", len(ml), "→", out / "arena.rbxmx")


def place_arena_luau(floor_pos):
    x, y, z = (float(v) for v in floor_pos)
    return f"""-- roblox.py data 產生。Import Roblox Model 插入 arena.rbxmx 後，整段貼進 Command Bar 按 Enter（可 Ctrl+Z 復原）。
-- Studio 插入模型會往上推到不跟現有東西重疊；這裡照 Bounds.CatchFloor 的設計位置把整個 Arena 搬回去。
local TARGET = Vector3.new({x:.4f}, {y:.4f}, {z:.4f}) -- CatchFloor 設計位置（stud）

local arena = workspace:FindFirstChild("Arena")
assert(arena and arena:IsA("Model"), "Workspace 裡找不到 Arena 模型")
local floor = arena:FindFirstChild("Bounds") and arena.Bounds:FindFirstChild("CatchFloor")
assert(floor, "Arena.Bounds.CatchFloor 不見了")
local CHS = game:GetService("ChangeHistoryService")
local rec = CHS:TryBeginRecording("PlaceArena")
local delta = TARGET - floor.Position
arena:PivotTo(arena:GetPivot() + delta)
arena.ModelStreamingMode = Enum.ModelStreamingMode.Persistent
if rec then
	CHS:FinishRecording(rec, Enum.FinishRecordingOperation.Commit)
end
print(string.format("Arena 移動 (%.3f, %.3f, %.3f) stud", delta.X, delta.Y, delta.Z))
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["split", "data"])
    ap.add_argument("model", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--origin", type=float, nargs=3, help="glb 原點在 Roblox 的座標（stud）；split 可省略")
    ap.add_argument("--cell", type=float, default=CELL, help="split 分組格子（m）")
    ap.add_argument("--vcolor", action="store_true", help="split 實驗：顏色寫頂點色，同格不同色併一塊（Studio 還沒驗證）")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.cmd == "split":
        split(a.model, a.out, a.cell, a.origin, a.vcolor)
        return
    if a.origin is None:
        ap.error("data 要 --origin")
    data(a.model, a.out, np.array(a.origin))


if __name__ == "__main__":
    main()
