// 畫佈局頁的純邏輯（沒有 DOM）：座標轉換、吸附、線段 ↔ drawing.json 換算、牆線找閉合外框、復原重做。
// 操作方式沿用 tschool_gta 的五樓辦公室編輯器：編輯時門、牆、桌子等是「線段 a→b」，存檔才換算成 u,v,rot,width,depth。
// 座標：公尺，u 朝右、v 朝下（同底圖 ref/plan.png）。rot：0＝正面朝 +v，90＝朝 −u，-90＝朝 +u，180＝朝 −v。
// 線段換算：rot＝a→b 的角度（畫面上 u 朝右、v 朝下量），width＝長度，中心＝中點；正面＝a→b 的右手邊（畫面上順時針 90°）。

export type Pt = [number, number];

// ---- drawing.json ----

export interface Partition {
  id: string;
  a: Pt;
  b: Pt;
  thickness: number;
}
export interface Door {
  id: string;
  u: number;
  v: number;
  rot: number;
  width: number;
  height: number;
  /** left＝站在正面看門，鉸鏈在左手邊（本地 −x，也就是 a 端） */
  hinge: 'left' | 'right';
  style: 'wood' | 'glass';
}
export interface Item {
  id: string;
  kind: string;
  u: number;
  v: number;
  rot: number;
  width: number;
  depth: number;
  height: number;
}
export interface Label {
  p: Pt;
  text: string;
}
export interface Drawing {
  version: 1;
  scene: string;
  yaw_deg: number;
  room: Pt[];
  partitions: Partition[];
  doors: Door[];
  items: Item[];
  /** 只顯示，不進建置 */
  labels: Label[];
  colors: { wall: [number, number, number]; floor: [number, number, number] };
}

export interface PlanMeta {
  u0: number;
  v0: number;
  ppm: number;
  yaw_deg: number;
  scene: string;
}

// ---- 常數（之後對齊後端） ----

export const GRID = 0.1;
/** 牆（外牆、承重牆）與隔板的厚度；讀檔時 ≤ THIN_MAX 的當隔板 */
export const WALL_THICKNESS = 0.12;
export const PARTITION_THICKNESS = 0.05;
export const THIN_MAX = 0.08;
export const DOOR_HEIGHT = 2.1;
export const NUDGE = 0.05;

export interface FurnitureSpec {
  kind: string;
  label: string;
  /** 寬（公尺）；線段型的寬由畫的長度決定，這裡是點放型的預設，線段型只當參考 */
  width: number;
  /** 深（公尺） */
  depth: number;
  /** 高（公尺，表裡沒給，先估） */
  height: number;
  /** 線段型：點起點再點終點拉出來；否則點一下放（用 R 轉） */
  line: boolean;
}

export const FURNITURE: FurnitureSpec[] = [
  { kind: 'table', label: '桌子', width: 1.2, depth: 0.7, height: 0.74, line: true },
  { kind: 'desk', label: '辦公桌', width: 1.4, depth: 0.7, height: 0.74, line: true },
  { kind: 'round_table', label: '圓桌', width: 1.2, depth: 1.2, height: 0.74, line: false },
  { kind: 'chair', label: '椅子', width: 0.47, depth: 0.5, height: 0.88, line: false },
  { kind: 'sofa', label: '沙發', width: 1.8, depth: 0.85, height: 0.85, line: true },
  { kind: 'sink', label: '洗手台', width: 1.2, depth: 0.55, height: 0.9, line: false },
  { kind: 'cabinet', label: '矮櫃', width: 0.9, depth: 0.45, height: 0.85, line: true },
  { kind: 'bookshelf', label: '書櫃', width: 0.9, depth: 0.35, height: 1.8, line: true },
  { kind: 'fridge', label: '冰箱', width: 0.6, depth: 0.65, height: 1.7, line: false },
  { kind: 'printer', label: '影印機', width: 0.7, depth: 0.6, height: 1.0, line: false },
  { kind: 'glass_wall', label: '玻璃隔間', width: 2.0, depth: 0.05, height: 2.4, line: true },
  { kind: 'whiteboard', label: '白板', width: 1.7, depth: 0.03, height: 1.07, line: true },
  { kind: 'plant', label: '盆栽', width: 0.4, depth: 0.4, height: 1.0, line: false },
];

export const spec = (kind: string): FurnitureSpec | undefined => FURNITURE.find((f) => f.kind === kind);

// ---- 基本運算 ----

export const round = (x: number, d = 4) => Math.round(x * 10 ** d) / 10 ** d;
export const dist = (a: readonly number[], b: readonly number[]) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const rad = (deg: number) => (deg * Math.PI) / 180;
const mid = (a: Pt, b: Pt): Pt => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];

/** 角度正規化到 (−180, 180]，順便去掉浮點雜訊 */
export function normRot(deg: number): number {
  let r = ((((deg + 180) % 360) + 360) % 360) - 180;
  if (r === -180) r = 180;
  return round(r, 3);
}

export interface View {
  /** 畫布左上角對應的世界座標 */
  ox: number;
  oy: number;
  /** 每公尺幾個畫面像素 */
  scale: number;
}

export const toScreen = (v: View, p: readonly number[]): Pt => [(p[0] - v.ox) * v.scale, (p[1] - v.oy) * v.scale];
export const toWorld = (v: View, s: readonly number[]): Pt => [s[0] / v.scale + v.ox, s[1] / v.scale + v.oy];

/** 以畫面上 anchor 點為中心縮放（該點對應的世界座標不動）；縮放比限制在 [min, max] */
export function zoomAt(v: View, anchor: readonly number[], factor: number, min = 8, max = 400): View {
  const scale = Math.min(max, Math.max(min, v.scale * factor));
  const w = toWorld(v, anchor);
  return { scale, ox: w[0] - anchor[0] / scale, oy: w[1] - anchor[1] / scale };
}

/** 把一個範圍（公尺）置中放進 w×h 畫面，留 5% 邊 */
export function fitBox(box: { u0: number; v0: number; u1: number; v1: number }, w: number, h: number): View {
  const bw = Math.max(box.u1 - box.u0, 0.5);
  const bh = Math.max(box.v1 - box.v0, 0.5);
  const scale = Math.min(400, Math.max(8, Math.min(w / bw, h / bh) * 0.95));
  return { scale, ox: (box.u0 + box.u1) / 2 - w / 2 / scale, oy: (box.v0 + box.v1) / 2 - h / 2 / scale };
}

export function polygonArea(poly: readonly Pt[]): number {
  let a = 0;
  for (let i = 0; i < poly.length; i++) {
    const [x1, y1] = poly[i];
    const [x2, y2] = poly[(i + 1) % poly.length];
    a += x1 * y2 - x2 * y1;
  }
  return Math.abs(a) / 2;
}

/** 點到線段的距離 */
export function segDist(p: readonly number[], a: Pt, b: Pt): number {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const l2 = dx * dx + dy * dy || 1;
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2));
  return dist(p, [a[0] + t * dx, a[1] + t * dy]);
}

/** 線段 a→b 畫成厚度 thick 的長方形四角 */
export function lineRect(a: Pt, b: Pt, thick: number): Pt[] {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const len = Math.hypot(dx, dy) || 1;
  const nx = ((-dy / len) * thick) / 2;
  const ny = ((dx / len) * thick) / 2;
  return [
    [a[0] + nx, a[1] + ny],
    [b[0] + nx, b[1] + ny],
    [b[0] - nx, b[1] - ny],
    [a[0] - nx, a[1] - ny],
  ];
}

/** 比例尺挑一個 1／2／5×10^n 公尺，畫出來約 target 像素長 */
export function niceScale(scale: number, target = 120): { meters: number; px: number } {
  const raw = target / scale;
  const pow = 10 ** Math.floor(Math.log10(raw));
  const meters = [1, 2, 5, 10].map((m) => m * pow).find((m) => m >= raw * 0.7) ?? 10 * pow;
  return { meters, px: meters * scale };
}

export const fmtLen = (m: number) => (m < 1 ? `${Math.round(m * 100)} cm` : `${round(m, 2)} m`);

// ---- 吸附 ----

export interface SnapOptions {
  /** 其他物件的端點（0.2 m 內吸過去） */
  vertices: readonly Pt[];
  /** 正在畫的線的起點；Shift 鎖角度時用 */
  from?: Pt | null;
  /** 按住 Shift：相對 from 鎖 15° */
  lock15?: boolean;
  /** 格線大小（公尺）；null＝不吸格線 */
  grid: number | null;
  radius?: number;
}

/** 同參考編輯器：Shift 鎖角度 15°；否則先吸端點，再吸格線 */
export function snapPoint(p: Pt, o: SnapOptions): Pt {
  const r2 = (q: Pt): Pt => [round(q[0], 2), round(q[1], 2)];
  if (o.from && o.lock15) {
    const d = dist(o.from, p);
    const step = Math.PI / 12;
    const ang = Math.round(Math.atan2(p[1] - o.from[1], p[0] - o.from[0]) / step) * step;
    return r2([o.from[0] + Math.cos(ang) * d, o.from[1] + Math.sin(ang) * d]);
  }
  let best: Pt | null = null;
  let bd = o.radius ?? 0.2;
  for (const e of o.vertices) {
    const d = dist(e, p);
    if (d < bd) {
      bd = d;
      best = e;
    }
  }
  if (best) return [best[0], best[1]];
  if (o.grid) return [round(Math.round(p[0] / o.grid) * o.grid), round(Math.round(p[1] / o.grid) * o.grid)];
  return r2(p);
}

// ---- 編輯器裡的物件（線段型） ----

export type EItem =
  | { type: 'wall'; a: Pt; b: Pt }
  | { type: 'partition'; a: Pt; b: Pt }
  | { type: 'door'; a: Pt; b: Pt; style: 'wood' | 'glass'; hinge: 'left' | 'right'; height: number }
  | { type: 'line'; kind: string; a: Pt; b: Pt; depth: number; height: number }
  | { type: 'point'; kind: string; p: Pt; rot: number; width: number; depth: number; height: number }
  | { type: 'label'; p: Pt; text: string };

export interface EState {
  room: Pt[];
  items: EItem[];
}

/** 線段 a→b ↔ 中心、角度、長度 */
export function lineToPlacement(a: Pt, b: Pt): { u: number; v: number; rot: number; width: number } {
  const m = mid(a, b);
  return { u: round(m[0]), v: round(m[1]), rot: normRot((Math.atan2(b[1] - a[1], b[0] - a[0]) * 180) / Math.PI), width: round(dist(a, b)) };
}
export function placementToLine(u: number, v: number, rot: number, width: number): [Pt, Pt] {
  const dx = (Math.cos(rad(rot)) * width) / 2;
  const dy = (Math.sin(rad(rot)) * width) / 2;
  return [
    [round(u - dx), round(v - dy)],
    [round(u + dx), round(v + dy)],
  ];
}

/** 正面方向（單位向量）：rot 0 朝 +v、90 朝 −u */
export const facing = (rot: number): Pt => [-Math.sin(rad(rot)), Math.cos(rad(rot))];

const P2 = (p: Pt): Pt => [round(p[0]), round(p[1])];

/** 編輯狀態 → drawing.json；meta 是不在畫面上編輯的欄位。id 依序編號，所以同樣的畫面存出同樣的檔。 */
export function toDrawing(s: EState, meta: Pick<Drawing, 'scene' | 'yaw_deg' | 'colors'>): Drawing {
  const d: Drawing = { version: 1, scene: meta.scene, yaw_deg: round(meta.yaw_deg), room: s.room.map(P2), partitions: [], doors: [], items: [], labels: [], colors: meta.colors };
  const count: Record<string, number> = {};
  const id = (prefix: string) => `${prefix}${(count[prefix] = (count[prefix] ?? 0) + 1)}`;
  for (const it of s.items) {
    if (it.type === 'wall' || it.type === 'partition') {
      d.partitions.push({ id: id('wall'), a: P2(it.a), b: P2(it.b), thickness: it.type === 'wall' ? WALL_THICKNESS : PARTITION_THICKNESS });
    } else if (it.type === 'door') {
      const pl = lineToPlacement(it.a, it.b);
      d.doors.push({ id: id(it.style === 'glass' ? 'glassdoor' : 'door'), u: pl.u, v: pl.v, rot: pl.rot, width: pl.width, height: round(it.height), hinge: it.hinge, style: it.style });
    } else if (it.type === 'line') {
      const pl = lineToPlacement(it.a, it.b);
      d.items.push({ id: id(`${it.kind}_`), kind: it.kind, u: pl.u, v: pl.v, rot: pl.rot, width: pl.width, depth: round(it.depth), height: round(it.height) });
    } else if (it.type === 'point') {
      d.items.push({ id: id(`${it.kind}_`), kind: it.kind, u: round(it.p[0]), v: round(it.p[1]), rot: normRot(it.rot), width: round(it.width), depth: round(it.depth), height: round(it.height) });
    } else if (it.type === 'label') d.labels.push({ p: P2(it.p), text: it.text });
  }
  return d;
}

const num = (v: unknown, d: number) => (typeof v === 'number' && Number.isFinite(v) ? v : d);
const pt = (v: unknown): Pt | null => (Array.isArray(v) && v.length >= 2 && typeof v[0] === 'number' && typeof v[1] === 'number' ? [v[0], v[1]] : null);
const rgb = (v: unknown, d: [number, number, number]): [number, number, number] =>
  Array.isArray(v) && v.length === 3 && v.every((x) => typeof x === 'number') ? [v[0], v[1], v[2]] : d;
const objs = (v: unknown): Record<string, unknown>[] => (Array.isArray(v) ? v.filter((x): x is Record<string, unknown> => !!x && typeof x === 'object') : []);

export function blankDrawing(scene = ''): Drawing {
  return { version: 1, scene, yaw_deg: 0, room: [], partitions: [], doors: [], items: [], labels: [], colors: { wall: [0.92, 0.9, 0.85], floor: [0.62, 0.55, 0.48] } };
}

/** 讀任意 JSON：缺的補預設、壞的丟掉。給讀檔與還原草稿用。 */
export function normalizeDrawing(raw: unknown): Drawing {
  const r = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>;
  const base = blankDrawing(typeof r.scene === 'string' ? r.scene : '');
  const colors = (r.colors ?? {}) as Record<string, unknown>;
  return {
    version: 1,
    scene: base.scene,
    yaw_deg: num(r.yaw_deg, 0),
    room: (Array.isArray(r.room) ? r.room : []).map(pt).filter((p): p is Pt => p !== null),
    partitions: objs(r.partitions).flatMap((p, i) => {
      const a = pt(p.a);
      const b = pt(p.b);
      return a && b ? [{ id: typeof p.id === 'string' ? p.id : `wall${i + 1}`, a, b, thickness: num(p.thickness, WALL_THICKNESS) }] : [];
    }),
    doors: objs(r.doors).map((d, i) => ({
      id: typeof d.id === 'string' ? d.id : `door${i + 1}`,
      u: num(d.u, 0),
      v: num(d.v, 0),
      rot: num(d.rot, 0),
      width: num(d.width, 0.9),
      height: num(d.height, DOOR_HEIGHT),
      hinge: d.hinge === 'right' ? 'right' : 'left',
      style: d.style === 'glass' ? 'glass' : 'wood',
    })),
    items: objs(r.items).flatMap((it, i) => {
      if (typeof it.kind !== 'string') return [];
      const s = spec(it.kind);
      return [
        {
          id: typeof it.id === 'string' ? it.id : `${it.kind}_${i + 1}`,
          kind: it.kind,
          u: num(it.u, 0),
          v: num(it.v, 0),
          rot: num(it.rot, 0),
          width: num(it.width, s?.width ?? 1),
          depth: num(it.depth, s?.depth ?? 1),
          height: num(it.height, s?.height ?? 1),
        },
      ];
    }),
    labels: objs(r.labels).flatMap((l) => {
      const p = pt(l.p);
      return p && typeof l.text === 'string' ? [{ p, text: l.text }] : [];
    }),
    colors: { wall: rgb(colors.wall, base.colors.wall), floor: rgb(colors.floor, base.colors.floor) },
  };
}

/** drawing.json → 編輯狀態（線段型換算回線段） */
export function fromDrawing(d: Drawing): EState {
  const items: EItem[] = [];
  for (const p of d.partitions) items.push({ type: p.thickness <= THIN_MAX ? 'partition' : 'wall', a: p.a, b: p.b });
  for (const x of d.doors) {
    const [a, b] = placementToLine(x.u, x.v, x.rot, x.width);
    items.push({ type: 'door', a, b, style: x.style, hinge: x.hinge, height: x.height });
  }
  for (const x of d.items) {
    if (spec(x.kind)?.line ?? true) {
      const [a, b] = placementToLine(x.u, x.v, x.rot, x.width);
      items.push({ type: 'line', kind: x.kind, a, b, depth: x.depth, height: x.height });
    } else items.push({ type: 'point', kind: x.kind, p: [x.u, x.v], rot: x.rot, width: x.width, depth: x.depth, height: x.height });
  }
  for (const l of d.labels) items.push({ type: 'label', p: l.p, text: l.text });
  return { room: d.room, items };
}

export const serializeDrawing = (d: Drawing): string => JSON.stringify(d, null, 2);

/** 全部端點（吸附用）：牆、線段型物件、外框頂點 */
export function vertices(s: EState): Pt[] {
  return [...s.room, ...s.items.flatMap((it) => ('a' in it ? [it.a, it.b] : []))];
}

/** 範圍：外框＋所有物件的端點／位置（沒有底圖時用來決定初始視野） */
export function bounds(s: EState): { u0: number; v0: number; u1: number; v1: number } | null {
  const pts = [...s.room, ...s.items.flatMap((it) => ('a' in it ? [it.a, it.b] : [it.p]))];
  if (!pts.length) return null;
  return { u0: Math.min(...pts.map((p) => p[0])), v0: Math.min(...pts.map((p) => p[1])), u1: Math.max(...pts.map((p) => p[0])), v1: Math.max(...pts.map((p) => p[1])) };
}

/**
 * 牆線找閉合外框：把牆（端點 tol 內算同一點）連起來，回傳面積最大的封閉環；沒有回 null。
 * 沒畫房間外框時存檔用它補（建置需要地板範圍）。
 */
export function findLoop(segs: readonly [Pt, Pt][], tol = 0.05): Pt[] | null {
  const key = (p: Pt) => `${Math.round(p[0] / tol)},${Math.round(p[1] / tol)}`;
  const nodes = new Map<string, { p: Pt; adj: Set<string> }>();
  const node = (p: Pt) => {
    const k = key(p);
    if (!nodes.has(k)) nodes.set(k, { p, adj: new Set() });
    return k;
  };
  for (const [a, b] of segs) {
    const ka = node(a);
    const kb = node(b);
    if (ka === kb) continue;
    nodes.get(ka)!.adj.add(kb);
    nodes.get(kb)!.adj.add(ka);
  }
  let best: string[] | null = null;
  let bestArea = 0;
  let steps = 0;
  const dfs = (start: string, cur: string, path: string[]) => {
    if (++steps > 50000) return;
    for (const nx of nodes.get(cur)!.adj) {
      if (nx === start && path.length >= 3) {
        const area = polygonArea(path.map((k) => nodes.get(k)!.p));
        if (area > bestArea) {
          bestArea = area;
          best = [...path];
        }
      } else if (!path.includes(nx)) {
        path.push(nx);
        dfs(start, nx, path);
        path.pop();
      }
    }
  };
  for (const k of nodes.keys()) dfs(k, k, [k]);
  return best ? (best as string[]).map((k) => P2(nodes.get(k)!.p)) : null;
}

export const draftKey = (project: string, game: string) => `draw-draft:${project}/${game}`;

// ---- 復原／重做 ----

/** 存整份快照（JSON 字串）；push 同樣內容不會多一筆 */
export class History {
  private stack: string[];
  private i = 0;
  constructor(initial: string) {
    this.stack = [initial];
  }
  get current(): string {
    return this.stack[this.i];
  }
  push(s: string): boolean {
    if (s === this.current) return false;
    this.stack = this.stack.slice(0, this.i + 1);
    this.stack.push(s);
    if (this.stack.length > 200) this.stack.shift();
    this.i = this.stack.length - 1;
    return true;
  }
  undo(): string | null {
    return this.i > 0 ? this.stack[--this.i] : null;
  }
  redo(): string | null {
    return this.i < this.stack.length - 1 ? this.stack[++this.i] : null;
  }
}
