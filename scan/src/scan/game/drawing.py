"""網頁畫的佈局（遊戲版/<空間>/drawing.json）→ 模組清單（跟掃描空間的 instances.json 同格式，merge_modules 當模組讀）。
座標是合併場景的房間座標（u 右、v 下，公尺）。格式見 to_spec。"""

from __future__ import annotations

import numpy as np

from scan.game.props.draw_kit import DK_COLORS, KIND_DEFAULTS

# kind → (類別名, 尺寸 (寬 w, 深 d, 高 h) → 類別參數)；類別名對 room.KINDS
KIND_CLASS = {
    "table": ("DiningTable", lambda w, d, h: {"width": w, "depth": d, "height": h}),
    "desk": ("DrawDesk", lambda w, d, h: {"width": w, "depth": d, "height": h}),
    "round_table": ("RoundTable", lambda w, d, h: {"radius": w / 2, "height": h}),
    "chair": ("DrawOfficeChair", lambda w, d, h: {"width": w, "depth": d, "back_h": h}),
    "sofa": ("Banquette", lambda w, d, h: {"length": w, "depth": d, "back_h": h, "seat_h": min(0.45, h * 0.5)}),
    "sink": ("DrawSink", lambda w, d, h: {"width": w, "depth": d, "height": h}),
    "cabinet": ("DrawCabinet", lambda w, d, h: {"width": w, "depth": d, "height": h}),
    "bookshelf": ("DrawBookshelf", lambda w, d, h: {"width": w, "depth": d, "height": h}),
    "fridge": ("DrawFridge", lambda w, d, h: {"width": w, "depth": d, "height": h}),
    "printer": ("DrawPrinter", lambda w, d, h: {"width": w, "depth": d, "height": h}),
    "glass_wall": ("GlassWall", lambda w, d, h: {"length": w, "height": h}),
    "whiteboard": ("WallBoard", lambda w, d, h: {"width": w, "bottom": 1.18, "top": 1.18 + h}),
    "plant": ("DrawPlant", lambda w, d, h: {"width": w, "depth": d, "height": h}),
}


def partition_rect(p: dict) -> list[list[float]]:
    """隔間實牆：a→b 的線段加厚度 → 矩形四角（兩端不外推）。"""
    a, b = np.asarray(p["a"], float), np.asarray(p["b"], float)
    d = b - a
    n = np.array([-d[1], d[0]]) / max(np.hypot(*d), 1e-9) * p.get("thickness", 0.12) / 2
    return [[round(float(x), 4) for x in q] for q in (a + n, b + n, b - n, a - n)]


THINGS = ("mug", "papers", "pens", "books", "frame")


def on_table(table: dict, x: float, z: float, cls: str, rot: float, n: int, **params) -> tuple[dict, dict]:
    """(類型, 物件)：桌面局部座標 (x 沿寬、z 沿深) 的擺設。"""
    a = np.radians(table["rot"])
    u = table["u"] + x * np.cos(a) - z * np.sin(a)
    v = table["v"] + x * np.sin(a) + z * np.cos(a)
    return {"kind": cls, "y0": table.get("height", KIND_DEFAULTS[table["kind"]][2]), **params}, {
        "id": f"{table['id']}_{n}", "type": f"{table['id']}_{n}", "u": round(float(u), 4), "v": round(float(v), 4), "rot": round(float(rot), 2), "fixed": True, "from": "畫佈局：每張椅子配一台電腦"}


RISER_H = 0.1  # ㄇ形電腦架高度


def window_parts(d: dict) -> tuple[list, dict, list, list]:
    """d["windows"]：[{"id", "a": [u, v], "b": [u, v]（窗洞兩端，在牆線上）, "sill", "top"}] → (牆線要插入的頂點, types, items, no_walls)。
    牆段在窗洞那一段拿掉（no_walls，要兩端剛好是頂點才拿得掉），DrawWindow 補回窗台下、窗楣上、窗框、玻璃。"""
    from shapely.geometry import Point, Polygon

    room = Polygon(d["room"])
    verts, types, items, nowalls = [], {}, [], []
    for w in d.get("windows", []):
        a, b = np.asarray(w["a"], float), np.asarray(w["b"], float)
        mid, t = (a + b) / 2, (b - a) / max(np.hypot(*(b - a)), 1e-9)
        n = np.array([-t[1], t[0]])
        if not room.contains(Point(*(mid + n * 0.05))):
            n = -n  # n：朝房間裡
        types[w["id"]] = {"kind": "DrawWindow", "width": round(float(np.hypot(*(b - a))), 4), "sill": w.get("sill", 0.9), "top": w.get("top", 2.05)}
        items.append({"id": w["id"], "type": w["id"], "u": round(float(mid[0]), 4), "v": round(float(mid[1]), 4), "rot": round(float(np.degrees(np.arctan2(-n[0], n[1]))), 3), "fixed": True, "from": "畫佈局：窗"})
        verts += [a, b]
        nowalls.append([round(float(min(a[0], b[0]) - 0.1), 4), round(float(min(a[1], b[1]) - 0.1), 4), round(float(max(a[0], b[0]) + 0.1), 4), round(float(max(a[1], b[1]) + 0.1), 4)])
    return verts, types, items, nowalls


def insert_vertices(ring: list, pts: list) -> list:
    """多邊形的邊上插入頂點（不改形狀）：點落在某條邊上、還不是頂點才插。"""
    out = [list(map(float, p)) for p in ring]
    for p in pts:
        if any(np.hypot(*(np.asarray(q) - p)) < 1e-6 for q in out):
            continue
        for i in range(len(out)):
            a, b = np.asarray(out[i]), np.asarray(out[(i + 1) % len(out)])
            ab = b - a
            tt = float(np.dot(p - a, ab) / np.dot(ab, ab))
            if 0 < tt < 1 and np.hypot(*(a + ab * tt - p)) < 1e-6:
                out.insert(i + 1, [float(p[0]), float(p[1])])
                break
    return out


def desk_setup(d: dict) -> tuple[dict, list, list]:
    """每張椅子在最近的桌子上配一台電腦（座位的那一側、螢幕朝椅子），旁邊依序放小東西；沒人坐的桌子只放小東西。回傳 (types, items, 找不到桌子的椅子 id)。"""
    tables = [t for t in d.get("items", []) if t["kind"] in ("table", "desk")]
    types, items, alone = {}, [], []
    used = {t["id"]: [] for t in tables}
    n = 0

    def add(t, x, z, cls, rot, **params):
        nonlocal n
        n += 1
        ty, it = on_table(t, x, z, cls, rot, n, **params)
        types[it["type"]] = ty
        items.append(it)

    for c in d.get("items", []):
        if c["kind"] != "chair":
            continue
        best = None
        for t in tables:
            a = np.radians(t["rot"])
            du, dv = c["u"] - t["u"], c["v"] - t["v"]
            x, z = du * np.cos(a) + dv * np.sin(a), -du * np.sin(a) + dv * np.cos(a)
            w, dp = t.get("width", KIND_DEFAULTS[t["kind"]][0]), t.get("depth", KIND_DEFAULTS[t["kind"]][1])
            gap = max(abs(x) - w / 2, 0.0) + max(abs(z) - dp / 2, 0.0)
            if gap < 1.0 and (best is None or gap < best[0]):
                best = (gap, t, float(np.clip(x, -w / 2 + 0.3, w / 2 - 0.3)), z, w, dp)
        if best is None:
            alone.append(c["id"])
            continue
        _, t, x, z, w, dp = best
        side = 1.0 if z >= 0 else -1.0
        add(t, x, side * dp * 0.12, "DrawComputer", t["rot"] + (0.0 if side > 0 else 180.0), riser=RISER_H if n % 3 != 2 else 0.0)  # 約三分之二的座位墊ㄇ形架
        used[t["id"]].append(x)
        if x + 0.42 < w / 2 - 0.08:  # 放得下才放
            add(t, x + 0.42, side * dp * 0.1, "DrawDeskThing", t["rot"], thing=THINGS[n % len(THINGS)])
    for t in tables:
        if not used[t["id"]]:  # 靠牆沒人坐的長桌：每 0.7 m 放一樣
            w = t.get("width", KIND_DEFAULTS[t["kind"]][0])
            for x in np.arange(-w / 2 + 0.3, w / 2 - 0.2, 0.7):
                add(t, float(x), 0.0, "DrawDeskThing", t["rot"], thing=THINGS[n % len(THINGS)])
    return types, items, alone


def to_spec(d: dict) -> dict:
    """drawing.json 的 dict → 模組清單：frame.yaw_deg、region／walls＝room、wall_holes＝隔間矩形、doors、types（一件一型，名字＝id）、items（全部 fixed）、colors。"""
    types, items = {}, []
    for it in d.get("items", []):
        cls, mp = KIND_CLASS[it["kind"]]
        dw, dd, dh = KIND_DEFAULTS[it["kind"]]
        types[it["id"]] = {"kind": cls, **mp(it.get("width", dw), it.get("depth", dd), it.get("height", dh))}
        items.append({"id": it["id"], "type": it["id"], "u": it["u"], "v": it["v"], "rot": it.get("rot", 0.0), "fixed": True, "from": f"畫佈局：{it['kind']}"})
    extra_types, extra_items, _ = desk_setup(d)
    types.update(extra_types)
    items += extra_items
    win_verts, win_types, win_items, no_walls = window_parts(d)
    types.update(win_types)
    items += win_items
    doors = [{k: v for k, v in dr.items() if k != "style"} | {"style": dr.get("style", "wood")} for dr in d.get("doors", [])]
    colors = dict(DK_COLORS_SPEC)
    for k in ("wall", "floor"):
        if k in d.get("colors", {}):
            colors[k] = {"srgb": d["colors"][k], "from": "畫佈局"}
    colors["dk_wall"] = {"srgb": list(d.get("colors", {}).get("wall", DK_COLORS["dk_wall"])), "from": "跟牆同色（窗台下、窗楣補的牆）"}
    colors["dk_glass"] = {"srgb": [0.75, 0.88, 0.9], "alpha": 0.18, "from": "畫佈局預設"}
    spec = {"frame": {"yaw_deg": d.get("yaw_deg", 0.0)}, "region": d["room"], "walls": insert_vertices(d["room"], win_verts), "wall_holes": [partition_rect(p) for p in d.get("partitions", [])],
            "doors": doors, "types": types, "items": items, "colors": colors}
    if no_walls:
        spec["no_walls"] = no_walls
    return spec


DK_COLORS_SPEC = {k: {"srgb": list(v), "from": "畫佈局預設"} for k, v in DK_COLORS.items()}
