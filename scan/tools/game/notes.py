"""notes.py：使用者在網頁漫遊插旗的回報（遊戲版/<名>/回報/notes.json，檢視器按 M 產生）。
  notes.py <遊戲版資料夾> [--all]                 列出待處理（--all 連確認過的）：截圖、打到哪個模組的房間座標、附近家具定義在哪個檔
  notes.py <遊戲版資料夾> shot <編號>              用現在的模型、插旗時的視角渲染 → 回報/<編號>-after.jpg（左：插旗時｜右：現在）
  notes.py <遊戲版資料夾> reply <編號> <文字>       回覆（問問題；狀態不變）
  notes.py <遊戲版資料夾> fixed <編號> <文字>       說修好了：先 shot，對照圖附在回覆裡，狀態改成「待使用者確認」"""
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from scan.game.layout import to_room

STATUS = {"open": "待處理", "fixed": "說修好了，待使用者確認", "done": "使用者確認修好"}
B = "/Applications/Blender.app/Contents/MacOS/Blender"
CV2GL = np.diag([1.0, -1.0, -1.0, 1.0])


def load(sp: Path) -> dict:
    f = sp / "回報" / "notes.json"
    return json.loads(f.read_text()) if f.exists() else {"notes": []}


def save(sp: Path, d: dict) -> None:
    f = sp / "回報" / "notes.json"
    tmp = f.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(f)


def find(d: dict, nid: int) -> dict:
    for n in d["notes"]:
        if n["id"] == nid:
            return n
    sys.exit(f"沒有第 {nid} 則回報")


def items_in(spec_path: Path) -> dict[str, str]:
    """清單與它 includes 的片段裡每件物件的 id → 定義在哪個檔（相對清單資料夾）。"""
    out = {}
    spec = json.loads(spec_path.read_text())
    files = [spec_path] + sorted(f for pat in spec.get("includes", []) for f in spec_path.parent.glob(pat))
    for f in files:
        d = spec if f == spec_path else json.loads(f.read_text())
        for it in d.get("items", []):
            if "id" in it:
                out[it["id"]] = str(f.relative_to(spec_path.parent))
    return out


def modules(sp: Path, proj: Path) -> list[dict]:
    """遊戲版的每個模組：名稱、清單路徑、region、yaw、場景 → 段 的 4×4。單段做的遊戲版當成一個模組（自己）。"""
    spec = json.loads((sp / "instances.json").read_text())
    if "modules" not in spec:
        fit = json.loads((sp / "instances.fit.json").read_text())
        return [{"name": sp.name, "spec": sp / "instances.json", "dir": sp, "region": spec.get("region"), "yaw": fit["frame"]["yaw_deg"],
                 "inv": np.eye(4), "prefix": "", "segment": spec.get("segment")}]
    from scan.game.room import module_places
    from scan.share import segment_to_scene

    source = json.loads((sp / "模型" / "scene.json").read_text())["source"]  # 場景/<名>
    mats = segment_to_scene(proj / source, proj / "段")
    fit = json.loads((sp / "instances.fit.json").read_text())
    mats = {k: module_places(spec, fit["frame"]["yaw_deg"]).get(k, np.eye(4)) @ M for k, M in mats.items()}
    out = []
    for m in spec["modules"]:
        if "drawing" in m:  # 網頁畫的佈局：沒有段
            continue
        p = (sp / m["spec"]).resolve()
        if p.name == "instances.fit.json":
            p = p.with_name("instances.json")
        ms = json.loads(p.read_text())
        out.append({"name": m["name"], "spec": p, "dir": p.parent, "region": ms.get("region"), "yaw": ms["frame"]["yaw_deg"],
                    "inv": np.linalg.inv(mats[m["segment"]]), "prefix": f"{m['name']}-", "segment": m["segment"]})
    return out


def where(mods: list[dict], point, normal) -> tuple[dict | None, list, list]:
    """打到的點落在哪個模組的 region；回傳 (模組, 模組房間座標 [u, v], 法向量在模組房間座標 [nu, nv])。"""
    from shapely.geometry import Point, Polygon

    p = np.array([*point, 1.0])
    for m in mods:
        q = m["inv"] @ p
        uv = to_room(np.array([q[0], q[2]]), m["yaw"])
        if m["region"] is None or Polygon(m["region"]).buffer(0.3).contains(Point(*uv)):
            n = m["inv"][:3, :3] @ np.asarray(normal)
            return m, [round(float(c), 3) for c in uv], [round(float(c), 2) for c in to_room(np.array([n[0], n[2]]), m["yaw"])]
    return None, [], []


def hanging_ids(sp: Path) -> set[str]:
    """吊在天花板上的物件（類別 no_fit）的 id：附近家具只看平面，點地板、桌面也會列到頭頂的燈，要濾掉。"""
    try:
        from scan.game.room import KINDS
    except Exception:  # props 有檔案寫到一半就不濾
        return set()
    fit = json.loads((sp / "instances.fit.json").read_text())
    hang = {t for t, d in fit.get("types", {}).items() if getattr(KINDS.get(d.get("kind")), "no_fit", False)}
    return {it["id"] for it in fit["items"] if it.get("id") and it["type"] in hang}


def face(normal) -> str:
    y = normal[1]
    return "朝上的面（地板、桌面）" if y > 0.7 else "朝下的面（天花板、底面）" if y < -0.7 else "直立的面（牆、物件側面）"


def show(sp: Path, everything: bool) -> None:
    d = load(sp)
    notes = [n for n in d["notes"] if everything or n["status"] != "done"]
    if not notes:
        print("沒有待處理的回報")
        return
    proj = sp.parent.parent
    mods = modules(sp, proj)
    owners = {m["name"]: items_in(m["spec"]) for m in mods}
    hanging = hanging_ids(sp)
    for n in notes:
        at = datetime.fromisoformat(n["created"].replace("Z", "+00:00")).astimezone().strftime("%m-%d %H:%M")
        print(f"\n#{n['id']}［{STATUS[n['status']]}］{at}（插旗時看的是{n['version']}）")
        for msg in n["thread"]:
            print(f"  {'使用者' if msg['from'] == 'user' else '你'}：{msg['text']}" + (f"（圖 {msg['image']}）" if msg.get("image") else ""))
        print(f"  截圖：{sp / '回報' / n['image']}")
        h = n.get("hit")
        if not h:
            print("  準星沒打到東西：只有視角，看截圖判斷")
            continue
        print(f"  打到：世界 {h['point']}、{face(h['normal'])}" + (f"、離地 {h['height']} m" if h.get("height") is not None else ""))
        m, uv, nuv = where(mods, h["point"], h["normal"])
        if m:
            print(f"  模組「{m['name']}」（{m['dir'].relative_to(proj)}）房間座標 u={uv[0]}, v={uv[1]}" + (f"，面朝 ({nuv[0]}, {nuv[1]})" if abs(h['normal'][1]) <= 0.7 else ""))
            if m["segment"] and h.get("height") is not None:
                print(f"  看照片：look.py data/projects/{proj.name}/段/{m['segment']} {m['dir'].relative_to(proj.parent.parent.parent)}/ref/layout.pkl out.jpg n{n['id']}:{uv[0]},{uv[1]},{h['height']}")
        else:
            print("  不在任何模組的 region 裡（場景自己的項目或格局）")
        for it in n.get("items", []):
            if it["id"] in hanging and (h.get("height") or 0) < 1.8:
                continue
            mod = next((x for x in mods if x["prefix"] and it["id"].startswith(x["prefix"])), mods[0] if not mods[0]["prefix"] else None)
            local = it["id"][len(mod["prefix"]):] if mod else it["id"]
            src = owners.get(mod["name"], {}).get(local) if mod else None
            print(f"  附近：{it['label']} 離 {it['dist']} m → " + (f"模組「{mod['name']}」id「{local}」在 {src}" if src else f"id「{it['id']}」（清單裡找不到，可能是自動補的椅子）"))


def shot(sp: Path, nid: int) -> Path:
    """插旗時的視角、現在的模型 → 回報/<編號>-after.jpg（左右並排）。"""
    d = load(sp)
    n = find(d, nid)
    c = n["camera"]
    before = cv2.imread(str(sp / "回報" / n["image"]))
    H0, W0 = before.shape[:2]
    W = 960
    H = round(W / c["aspect"])
    fy = (H / 2) / np.tan(np.radians(c["fov"]) / 2)
    T = np.eye(4)
    x, y, z, w = c["quaternion"]
    T[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                 [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                 [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    T[:3, 3] = c["position"]
    cams = {"width": W, "height": H, "fx": fy, "cx": W / 2, "cy": H / 2, "frames": [{"name": "after", "c2w": (T @ CV2GL).tolist()}]}  # three 相機（看 −Z）→ OpenCV 相機
    model = sp / "模型"
    with tempfile.TemporaryDirectory() as tmp:
        cj = Path(tmp) / "cams.json"
        cj.write_text(json.dumps(cams))
        r = subprocess.run([B, "-b", "-P", str(Path(__file__).parent / "bl_lit.py"), "--", str(model / "scene.glb"), str(model / "scene.json"), str(cj), tmp],
                           capture_output=True, text=True)
        after = cv2.imread(f"{tmp}/after.png")
        if after is None:
            sys.exit("Blender 渲染失敗：\n" + r.stdout[-2000:] + r.stderr[-2000:])
    before = cv2.resize(before, (W, round(W * H0 / W0)))
    after = cv2.resize(after, (W, before.shape[0]))
    for im, t in ((before, "before"), (after, "after")):
        cv2.putText(im, t, (12, 32), 0, 0.9, (0, 0, 0), 4)
        cv2.putText(im, t, (12, 32), 0, 0.9, (0, 255, 255), 2)
    out = sp / "回報" / f"{nid:03d}-after.jpg"
    cv2.imwrite(str(out), np.hstack([before, after]), [cv2.IMWRITE_JPEG_QUALITY, 85])
    print("寫出", out)
    return out


def reply(sp: Path, nid: int, text: str, fixed: bool) -> None:
    img = shot(sp, nid).name if fixed else None
    d = load(sp)
    n = find(d, nid)
    msg = {"from": "agent", "text": text, "at": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")}
    if img:
        msg["image"] = img
        n["status"] = "fixed"
    n["thread"].append(msg)
    save(sp, d)
    print(f"#{nid}：{STATUS[n['status']]}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    sp = Path(a[0]).resolve()
    if len(a) == 1 or a[1] == "--all":
        show(sp, "--all" in a)
    elif a[1] == "shot":
        shot(sp, int(a[2]))
    elif a[1] in ("reply", "fixed"):
        reply(sp, int(a[2]), " ".join(a[3:]), a[1] == "fixed")
    else:
        sys.exit(__doc__)
