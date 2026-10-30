import type { State } from '../api-middleware';
import './draw.css';
import {
  bounds,
  DOOR_HEIGHT,
  type Drawing,
  dist,
  draftKey,
  type EItem,
  type EState,
  FURNITURE,
  findLoop,
  fitBox,
  fmtLen,
  fromDrawing,
  GRID,
  History,
  lineRect,
  NUDGE,
  niceScale,
  normalizeDrawing,
  normRot,
  type PlanMeta,
  type Pt,
  round,
  segDist,
  snapPoint,
  spec,
  toDrawing,
  toScreen,
  toWorld,
  vertices,
  type View,
  zoomAt,
} from './drawcore';

// 畫佈局頁：在俯視底圖（ref/plan.png）上畫沒掃描的空間。操作方式沿用 tschool_gta 的五樓辦公室編輯器：
// 數字鍵切工具、線段工具點起點再點終點（或拖曳）、椅子點一下放、選取後拖端點、Shift 鎖 15°、右鍵平移。
// 存檔格式見 docs/資料結構.md（遊戲版/<名>/drawing.json）；伺服器端見 ../drawing.ts。

type Tool = string;
interface ToolDef {
  id: Tool;
  name: string;
  color: string;
}

const q = new URLSearchParams(location.search);
const project = q.get('project') ?? '';
const game = q.get('game') ?? '';
const enc = encodeURIComponent;

/** 數字鍵 1–9、0 對應前 10 個 */
const TOOLS: ToolDef[] = [
  { id: 'select', name: '選取', color: '#555' },
  { id: 'wall', name: '牆', color: '#c0392b' },
  { id: 'door', name: '木門', color: '#16a34a' },
  { id: 'table', name: '桌子', color: '#b07d48' },
  { id: 'partition', name: '隔板', color: '#2f6fd6' },
  { id: 'cabinet', name: '櫃子', color: '#6b7280' },
  { id: 'chair', name: '椅子', color: '#f59e0b' },
  { id: 'label', name: '標註', color: '#111' },
  { id: 'room', name: '房間外框', color: '#0f766e' },
  { id: 'glassdoor', name: '玻璃門', color: '#0ea5e9' },
  { id: 'desk', name: '辦公桌', color: '#a16207' },
  { id: 'round_table', name: '圓桌', color: '#c08457' },
  { id: 'sofa', name: '沙發', color: '#7c3aed' },
  { id: 'sink', name: '洗手台', color: '#64748b' },
  { id: 'bookshelf', name: '書櫃', color: '#92400e' },
  { id: 'fridge', name: '冰箱', color: '#94a3b8' },
  { id: 'printer', name: '影印機', color: '#475569' },
  { id: 'glass_wall', name: '玻璃隔間', color: '#38bdf8' },
  { id: 'whiteboard', name: '白板', color: '#9ca3af' },
  { id: 'plant', name: '盆栽', color: '#16a34a' },
];
const COLOR: Record<string, string> = Object.fromEntries(TOOLS.map((t) => [t.id, t.color]));
const DOOR_COLOR = { wood: '#16a34a', glass: '#0ea5e9' };
const WALL_DRAW = { wall: 0.12, partition: 0.05 };
const LINE_TOOLS = new Set(['wall', 'partition', 'door', 'glassdoor', ...FURNITURE.filter((f) => f.line).map((f) => f.kind)]);
const CONTINUOUS = new Set(['wall', 'partition']);
const POINT_TOOLS = new Set(FURNITURE.filter((f) => !f.line).map((f) => f.kind));
const HINTS: Record<string, string> = {
  select: '點物件選取；拖曳移動、拖端點或外框頂點；Delete 刪除；R 轉 90°',
  wall: '一直點連續畫牆；Enter／Esc／雙擊結束',
  partition: '一直點連續畫隔板；Enter／Esc／雙擊結束',
  door: '點起點、點終點（或拖曳）標出門；正面在畫線方向的右手邊',
  glassdoor: '點起點、點終點（或拖曳）標出玻璃門',
  label: '點一下輸入文字（只顯示，不進建置）',
  room: '連點成多邊形，點回起點閉合（只有一個外框，建置用它當地板範圍）；Esc 取消',
  whiteboard: '白板要貼牆（建置時會吸到最近的牆）。點起點、點終點',
};

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const cv = $<HTMLCanvasElement>('cv');
const ctx = cv.getContext('2d')!;
const coordEl = $('coord');
const hintEl = $('hint');
const statusEl = $('status');
const jobEl = $('job');
const depthIn = $<HTMLInputElement>('depth');
const snapBox = $<HTMLInputElement>('snap');
const propsEl = $('props');
const sceneEl = $('scene');

let st: EState = { room: [], items: [] };
const meta = { scene: game, yaw_deg: 0, colors: { wall: [0.92, 0.9, 0.85], floor: [0.62, 0.55, 0.48] } as Drawing['colors'] };
let history = new History('');
let savedSnap = '';
let tool: Tool = 'wall';
let selected = -1;
let selVertex = -1;
let view: View = { ox: -2, oy: -2, scale: 50 };
let fitted = false;
let plan: PlanMeta | null = null;
let img: HTMLImageElement | null = null;
const depths: Record<string, number> = Object.fromEntries(FURNITURE.map((f) => [f.kind, f.depth]));

let pending: Pt | null = null; // 線段工具的起點
let roomDraft: Pt[] = [];
let cursor: Pt | null = null;
let downAt: { sx: number; sy: number } | null = null;
let panning: { sx: number; sy: number; ox: number; oy: number } | null = null;
let dragging: { kind: 'move' | 'a' | 'b' | 'room'; start: Pt; orig: EItem | Pt } | null = null;
let spaceDown = false;

const snapshot = () => JSON.stringify({ room: st.room, items: st.items, meta });
const isDirty = () => history.current !== savedSnap;

// ---- 繪製 ----

function resize(): void {
  const r = cv.getBoundingClientRect();
  cv.width = r.width * devicePixelRatio;
  cv.height = r.height * devicePixelRatio;
}

function resetView(): void {
  const r = cv.getBoundingClientRect();
  if (!r.width || !r.height) return;
  fitted = true;
  const b = bounds(st);
  const box = img && plan ? { u0: plan.u0, v0: plan.v0, u1: plan.u0 + img.naturalWidth / plan.ppm, v1: plan.v0 + img.naturalHeight / plan.ppm } : (b ?? { u0: -1, v0: -1, u1: 9, v1: 6 });
  view = fitBox(box, r.width, r.height);
}

const S = (p: Pt) => toScreen(view, p);

function setPx(): void {
  ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
}

function poly(pts: Pt[], fill: string | null, stroke: string | null, lw = 1): void {
  ctx.beginPath();
  pts.forEach((p, i) => {
    const s = S(p);
    if (i === 0) ctx.moveTo(s[0], s[1]);
    else ctx.lineTo(s[0], s[1]);
  });
  ctx.closePath();
  if (fill) {
    ctx.fillStyle = fill;
    ctx.fill();
  }
  if (stroke) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = lw;
    ctx.stroke();
  }
}

function text(t: string, p: Pt, color: string, size: number, bold = true): void {
  const s = S(p);
  ctx.font = `${bold ? 'bold ' : ''}${size}px system-ui, "PingFang TC", sans-serif`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.lineWidth = 4;
  ctx.strokeStyle = 'rgba(255,255,255,.9)';
  ctx.strokeText(t, s[0], s[1]);
  ctx.fillStyle = color;
  ctx.fillText(t, s[0], s[1]);
}

function lenLabel(a: Pt, b: Pt): void {
  const m: Pt = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
  const s = S(m);
  ctx.font = 'bold 12px ui-monospace, monospace';
  ctx.fillStyle = '#111';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'alphabetic';
  ctx.fillText(fmtLen(dist(a, b)), s[0], s[1] - 12);
}

/** 進入「物件本地座標」：原點在中心，x＝寬方向，y＝深方向（+y 是正面），單位公尺 */
function withLocal(center: Pt, rot: number, fn: (px: number) => void): void {
  const s = S(center);
  const r = (rot * Math.PI) / 180;
  const k = view.scale * devicePixelRatio;
  ctx.save();
  ctx.setTransform(Math.cos(r) * k, Math.sin(r) * k, -Math.sin(r) * k, Math.cos(r) * k, s[0] * devicePixelRatio, s[1] * devicePixelRatio);
  fn(1 / view.scale);
  ctx.restore();
}

/** 家具俯視小圖（本地座標；背面在 −y，正面在 +y，沙發靠背在 −y） */
function icon(kind: string, w: number, d: number, c: string, px: number): void {
  const hw = w / 2;
  const hd = d / 2;
  const ink = '#3a2a1a';
  const lw = px * 1.2;
  const box = (x: number, y: number, ww: number, hh: number, fill: string | null, stroke: string | null = ink) => {
    ctx.beginPath();
    ctx.rect(x, y, ww, hh);
    if (fill) {
      ctx.fillStyle = fill;
      ctx.fill();
    }
    if (stroke) {
      ctx.strokeStyle = stroke;
      ctx.lineWidth = lw;
      ctx.stroke();
    }
  };
  const ell = (x: number, y: number, rx: number, ry: number, fill: string | null, stroke: string | null = ink) => {
    ctx.beginPath();
    ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2);
    if (fill) {
      ctx.fillStyle = fill;
      ctx.fill();
    }
    if (stroke) {
      ctx.strokeStyle = stroke;
      ctx.lineWidth = lw;
      ctx.stroke();
    }
  };
  const ln = (x1: number, y1: number, x2: number, y2: number, color = ink) => {
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.strokeStyle = color;
    ctx.lineWidth = lw;
    ctx.stroke();
  };
  const body = c + 'cc';
  switch (kind) {
    case 'table':
      box(-hw, -hd, w, d, body);
      for (const [x, y] of [[-hw, -hd], [hw - 0.06, -hd], [-hw, hd - 0.06], [hw - 0.06, hd - 0.06]]) box(x, y, 0.06, 0.06, ink, null);
      break;
    case 'desk':
      box(-hw, -hd, w, d, body);
      box(hw - w * 0.25, -hd, w * 0.25, d, 'rgba(0,0,0,.12)');
      ln(hw - w * 0.25, 0, hw, 0);
      break;
    case 'round_table':
      ell(0, 0, hw, hd, body);
      ell(0, 0, hw * 0.7, hd * 0.7, null);
      break;
    case 'chair':
      box(-hw, -hd, w, d, body);
      box(-hw, -hd, w, d * 0.22, ink, null);
      break;
    case 'sofa':
      box(-hw, -hd, w, d, body);
      box(-hw, -hd, w, d * 0.3, 'rgba(0,0,0,.28)');
      box(-hw, -hd, w * 0.08, d, 'rgba(0,0,0,.18)');
      box(hw - w * 0.08, -hd, w * 0.08, d, 'rgba(0,0,0,.18)');
      ln(0, -hd + d * 0.3, 0, hd);
      break;
    case 'sink':
      box(-hw, -hd, w, d, body);
      ell(0, d * 0.08, hw * 0.55, hd * 0.5, '#fff');
      ell(0, -hd * 0.72, 0.025, 0.025, ink, null);
      break;
    case 'cabinet':
      box(-hw, -hd, w, d, body);
      ln(0, -hd, 0, hd);
      ell(-w * 0.08, hd * 0.7, 0.015, 0.015, ink, null);
      ell(w * 0.08, hd * 0.7, 0.015, 0.015, ink, null);
      break;
    case 'bookshelf':
      box(-hw, -hd, w, d, body);
      for (let x = -hw + 0.1; x < hw - 0.02; x += 0.1) ln(x, -hd, x, hd, 'rgba(58,42,26,.5)');
      break;
    case 'fridge':
      box(-hw, -hd, w, d, body);
      ln(-hw, -hd + d * 0.35, hw, -hd + d * 0.35);
      box(hw - 0.1, hd - 0.2, 0.03, 0.15, ink, null);
      break;
    case 'printer':
      box(-hw, -hd, w, d, body);
      box(-hw * 0.7, -hd * 0.6, w * 0.7, d * 0.45, 'rgba(255,255,255,.7)');
      ell(hw * 0.6, hd * 0.55, 0.03, 0.03, '#ef4444', null);
      break;
    case 'glass_wall':
      box(-hw, -hd, w, d, 'rgba(120,200,230,.5)', '#0284c7');
      break;
    case 'whiteboard':
      box(-hw, -hd, w, d, '#fff', '#6b7280');
      ln(-hw, hd, hw, hd, '#6b7280');
      break;
    case 'plant':
      ell(0, 0, hw, hd, '#22c55ecc', '#166534');
      for (let i = 0; i < 6; i++) ln(0, 0, Math.cos((i * Math.PI) / 3) * hw, Math.sin((i * Math.PI) / 3) * hd, '#166534');
      break;
    default:
      box(-hw, -hd, w, d, body);
  }
  // 正面記號：正面邊外一個小三角
  const t = Math.min(0.1, Math.max(px * 5, 0.04));
  ctx.beginPath();
  ctx.moveTo(-t, hd + 0.005);
  ctx.lineTo(t, hd + 0.005);
  ctx.lineTo(0, hd + 0.005 + t);
  ctx.closePath();
  ctx.fillStyle = 'rgba(17,17,17,.65)';
  ctx.fill();
}

const lineRot = (a: Pt, b: Pt) => (Math.atan2(b[1] - a[1], b[0] - a[0]) * 180) / Math.PI;
const mid = (a: Pt, b: Pt): Pt => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];

function drawItem(it: EItem, sel: boolean, ghost = false): void {
  ctx.globalAlpha = ghost ? 0.6 : 1;
  if (it.type === 'label') {
    text(it.text, it.p, sel ? '#2f6fd6' : '#111', 14);
  } else if (it.type === 'point') {
    withLocal(it.p, it.rot, (px) => icon(it.kind, it.width, it.depth, COLOR[it.kind] ?? '#888', px));
    if (sel) withLocal(it.p, it.rot, (px) => outline(it.width, it.depth, px));
  } else if (it.type === 'wall' || it.type === 'partition') {
    const r = lineRect(it.a, it.b, WALL_DRAW[it.type]);
    poly(r, COLOR[it.type], null);
    if (sel) poly(r, null, '#2f6fd6', 2);
  } else if (it.type === 'door') {
    const w = dist(it.a, it.b);
    const c = DOOR_COLOR[it.style];
    withLocal(mid(it.a, it.b), lineRot(it.a, it.b), (px) => {
      const hw = w / 2;
      ctx.fillStyle = '#fff';
      ctx.fillRect(-hw, -0.07, w, 0.14);
      ctx.strokeStyle = c;
      ctx.lineWidth = Math.max(4 * px, 0.06);
      ctx.beginPath();
      ctx.moveTo(-hw, 0);
      ctx.lineTo(hw, 0);
      ctx.stroke();
      const hx = it.hinge === 'left' ? -hw : hw;
      ctx.lineWidth = 1.5 * px;
      ctx.beginPath();
      ctx.moveTo(hx, 0);
      ctx.lineTo(hx, w);
      ctx.stroke();
      ctx.setLineDash([5 * px, 4 * px]);
      ctx.beginPath();
      if (it.hinge === 'left') ctx.arc(hx, 0, w, 0, Math.PI / 2);
      else ctx.arc(hx, 0, w, Math.PI / 2, Math.PI);
      ctx.stroke();
      ctx.setLineDash([]);
    });
    if (sel) poly(lineRect(it.a, it.b, 0.14), null, '#2f6fd6', 2);
  } else {
    const r = lineRect(it.a, it.b, it.depth);
    withLocal(mid(it.a, it.b), lineRot(it.a, it.b), (px) => icon(it.kind, dist(it.a, it.b), it.depth, COLOR[it.kind] ?? '#888', px));
    if (sel) poly(r, null, '#2f6fd6', 2);
  }
  if ('a' in it) {
    if (sel) {
      for (const e of [it.a, it.b]) {
        const s = S(e);
        ctx.fillStyle = '#fff';
        ctx.strokeStyle = '#2f6fd6';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(s[0], s[1], 6, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      }
    }
    if (sel || ghost) lenLabel(it.a, it.b);
  }
  ctx.globalAlpha = 1;
}

function outline(w: number, d: number, px: number): void {
  ctx.strokeStyle = '#2f6fd6';
  ctx.lineWidth = 2 * px;
  ctx.strokeRect(-w / 2, -d / 2, w, d);
}

function drawRoom(): void {
  const showV = tool === 'select' || tool === 'room';
  if (st.room.length >= 3) {
    poly(st.room, 'rgba(15,118,110,.07)', '#0f766e', 2.5);
    if (showV) {
      st.room.forEach((p, i) => {
        const s = S(p);
        ctx.fillStyle = i === selVertex ? '#2f6fd6' : '#fff';
        ctx.strokeStyle = '#0f766e';
        ctx.lineWidth = 2;
        ctx.fillRect(s[0] - 5, s[1] - 5, 10, 10);
        ctx.strokeRect(s[0] - 5, s[1] - 5, 10, 10);
      });
    }
  }
  if (roomDraft.length) {
    const pts = cursor ? [...roomDraft, cursor] : roomDraft;
    ctx.beginPath();
    pts.forEach((p, i) => {
      const s = S(p);
      if (i === 0) ctx.moveTo(s[0], s[1]);
      else ctx.lineTo(s[0], s[1]);
    });
    ctx.strokeStyle = '#0f766e';
    ctx.lineWidth = 2.5;
    ctx.setLineDash([8, 5]);
    ctx.stroke();
    ctx.setLineDash([]);
    for (const p of roomDraft) {
      const s = S(p);
      ctx.fillStyle = '#0f766e';
      ctx.beginPath();
      ctx.arc(s[0], s[1], 4, 0, Math.PI * 2);
      ctx.fill();
    }
    if (cursor) lenLabel(roomDraft[roomDraft.length - 1], cursor);
  }
}

function draw(): void {
  const r = cv.getBoundingClientRect();
  setPx();
  ctx.fillStyle = '#fbfaf8';
  ctx.fillRect(0, 0, r.width, r.height);
  if (img && plan) {
    const o = S([plan.u0, plan.v0]);
    ctx.drawImage(img, o[0], o[1], (img.naturalWidth / plan.ppm) * view.scale, (img.naturalHeight / plan.ppm) * view.scale);
  }
  // 格線：1 m 一條，5 m 一條深的（放大才畫）
  if (view.scale > 25) {
    const [u0, v0] = toWorld(view, [0, 0]);
    const [u1, v1] = toWorld(view, [r.width, r.height]);
    ctx.lineWidth = 1;
    for (let u = Math.ceil(u0); u <= u1; u++) {
      ctx.strokeStyle = u % 5 === 0 ? 'rgba(0,0,0,.16)' : 'rgba(0,0,0,.07)';
      const x = S([u, 0])[0];
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, r.height);
      ctx.stroke();
    }
    for (let v = Math.ceil(v0); v <= v1; v++) {
      ctx.strokeStyle = v % 5 === 0 ? 'rgba(0,0,0,.16)' : 'rgba(0,0,0,.07)';
      const y = S([0, v])[1];
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(r.width, y);
      ctx.stroke();
    }
  }
  drawRoom();
  st.items.forEach((it, i) => drawItem(it, i === selected));
  if (cursor && pending && LINE_TOOLS.has(tool)) drawItem(lineItem(tool, pending, cursor), false, true);
  if (cursor && POINT_TOOLS.has(tool)) drawItem(pointItem(tool, cursor), false, true);
  if (cursor && tool === 'label') text('標註', cursor, '#111', 14);
  // 比例尺
  const ns = niceScale(view.scale);
  const y = r.height - 44;
  ctx.strokeStyle = '#111';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(12, y - 4);
  ctx.lineTo(12, y);
  ctx.lineTo(12 + ns.px, y);
  ctx.lineTo(12 + ns.px, y - 4);
  ctx.stroke();
  ctx.fillStyle = '#111';
  ctx.font = '12px ui-monospace, monospace';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'alphabetic';
  ctx.fillText(fmtLen(ns.meters), 12, y - 8);
}

// ---- 物件 ----

function lineItem(t: Tool, a: Pt, b: Pt): EItem {
  if (t === 'wall' || t === 'partition') return { type: t, a, b };
  if (t === 'door' || t === 'glassdoor') return { type: 'door', a, b, style: t === 'door' ? 'wood' : 'glass', hinge: 'left', height: DOOR_HEIGHT };
  return { type: 'line', kind: t, a, b, depth: depths[t], height: spec(t)?.height ?? 1 };
}

function pointItem(t: Tool, p: Pt): EItem {
  const s = spec(t)!;
  return { type: 'point', kind: t, p, rot: 0, width: s.width, depth: s.depth, height: s.height };
}

function moveBy(it: EItem, dx: number, dy: number): void {
  if ('a' in it) {
    it.a = [round(it.a[0] + dx, 3), round(it.a[1] + dy, 3)];
    it.b = [round(it.b[0] + dx, 3), round(it.b[1] + dy, 3)];
  } else it.p = [round(it.p[0] + dx, 3), round(it.p[1] + dy, 3)];
}

/** 轉 90°：點放型轉 rot；線段型繞中點轉（a、b 轉 90°） */
function rotate90(it: EItem): void {
  if (it.type === 'point') it.rot = normRot(it.rot + 90);
  else if ('a' in it) {
    const m = mid(it.a, it.b);
    const rot = (p: Pt): Pt => [round(m[0] - (p[1] - m[1]), 3), round(m[1] + (p[0] - m[0]), 3)];
    it.a = rot(it.a);
    it.b = rot(it.b);
  }
}

/** 翻轉正面＝a、b 對調（正面在 a→b 的右手邊；門的鉸鏈留在原本的實際位置，所以一起換邊） */
function flip(it: EItem): void {
  if (it.type === 'point') it.rot = normRot(it.rot + 180);
  else if ('a' in it) {
    [it.a, it.b] = [it.b, it.a];
    if (it.type === 'door') it.hinge = it.hinge === 'left' ? 'right' : 'left';
  }
}

function pick(p: Pt): number {
  const tol = 10 / view.scale;
  let best = -1;
  let bd = Infinity;
  st.items.forEach((it, i) => {
    let d: number;
    if (it.type === 'point') d = Math.max(0, dist(p, it.p) - Math.max(it.width, it.depth) / 2);
    else if (it.type === 'label') d = Math.max(0, dist(p, it.p) - 0.3);
    else {
      const thick = it.type === 'wall' || it.type === 'partition' ? WALL_DRAW[it.type] : it.type === 'door' ? 0.14 : it.depth;
      d = Math.max(0, segDist(p, it.a, it.b) - thick / 2);
    }
    if (d < tol && d <= bd) {
      bd = d;
      best = i;
    }
  });
  return best;
}

const snapP = (raw: Pt, from: Pt | null, shift: boolean): Pt => snapPoint(raw, { vertices: vertices(st), from, lock15: shift, grid: snapBox.checked ? GRID : null });

// ---- 歷史／草稿／存檔 ----

function restore(s: string): void {
  const d = JSON.parse(s) as { room: Pt[]; items: EItem[]; meta: typeof meta };
  st = { room: d.room, items: d.items };
  Object.assign(meta, d.meta);
  selected = -1;
  selVertex = -1;
  refreshAll();
}

function commit(): void {
  history.push(snapshot());
  try {
    localStorage.setItem(draftKey(project, game), history.current);
  } catch {
    // 無痕視窗
  }
  refreshAll();
}

function undo(): void {
  const s = history.undo();
  if (s) restore(s);
}
function redo(): void {
  const s = history.redo();
  if (s) restore(s);
}

function refreshAll(): void {
  renderProps();
  renderScene();
  draw();
}

async function post<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const d = (await res.json().catch(() => ({}))) as T & { error?: string };
  if (!res.ok) throw new Error(d.error ?? `HTTP ${res.status}`);
  return d;
}

async function save(): Promise<boolean> {
  if (st.room.length < 3) {
    const loop = findLoop(st.items.flatMap((it) => (it.type === 'wall' ? [[it.a, it.b] as [Pt, Pt]] : [])));
    if (loop) {
      st.room = loop;
      commit();
      statusEl.textContent = '沒畫房間外框，已用牆線圍起來的範圍當外框（可用「房間外框」工具改）';
    } else if (!confirm('沒有房間外框，牆線也圍不成封閉範圍；建置會沒有地板。\n用「房間外框」工具連點畫一圈。\n\n仍要儲存嗎？')) {
      return false;
    }
  }
  if (!meta.scene.trim()) meta.scene = game;
  statusEl.textContent = '儲存中…';
  try {
    await post('/api/draw', { project, game, drawing: toDrawing(st, meta) });
    savedSnap = history.current;
    try {
      localStorage.removeItem(draftKey(project, game));
    } catch {
      // 無痕視窗
    }
    statusEl.textContent = `已存到 遊戲版/${game}/drawing.json（${new Date().toLocaleTimeString()}）`;
    return true;
  } catch (e) {
    statusEl.textContent = `儲存失敗：${e instanceof Error ? e.message : e}`;
    return false;
  }
}

// ---- 建遊戲版（排 gamebuild 工作） ----

let jobTimer = 0;
async function pollJob(): Promise<void> {
  let s: State;
  try {
    s = (await (await fetch('/api/state')).json()) as State;
  } catch {
    return;
  }
  const j = s.jobs.filter((x) => x.kind === 'gamebuild' && x.project === project && x.name === meta.scene).pop();
  jobEl.className = '';
  jobEl.replaceChildren();
  if (!j) return;
  const step = j.log?.stepName ? `（${j.log.stepName}）` : '';
  const last = j.log?.tail[j.log.tail.length - 1];
  if (j.status === 'queued') jobEl.textContent = '排隊中…';
  else if (j.status === 'running') jobEl.textContent = `建置中${step}${last ? `：${last}` : ''}`;
  else if (j.status === 'done') {
    const a = document.createElement('a');
    a.href = `/?scene=${enc(`${project}/遊戲版/${meta.scene}/模型`)}`; // 建出來的是合併場景，不是這個空間自己
    a.target = '_blank';
    a.textContent = '開啟遊戲版 ↗';
    jobEl.append('建置完成。', a);
  } else {
    jobEl.className = 'bad';
    jobEl.textContent = `${j.status === 'failed' ? '失敗' : '中斷'}：${j.log?.failure ?? last ?? '沒有輸出'}（log：/api/jobs/${j.id}/log）`;
  }
  window.clearTimeout(jobTimer);
  if (j.status === 'queued' || j.status === 'running') jobTimer = window.setTimeout(() => void pollJob(), 2000);
}

async function apply(): Promise<void> {
  const btn = $<HTMLButtonElement>('apply');
  btn.disabled = true;
  try {
    if (!(await save())) return;
    await post('/api/jobs', { kind: 'gamebuild', project, name: meta.scene });
    await pollJob();
  } catch (e) {
    jobEl.className = 'bad';
    jobEl.textContent = `排不進去：${e instanceof Error ? e.message : e}`;
  } finally {
    btn.disabled = false;
  }
}

// ---- 右側面板 ----

function el<K extends keyof HTMLElementTagNameMap>(tag: K, props: Partial<HTMLElementTagNameMap[K]> = {}, ...kids: (Node | string)[]): HTMLElementTagNameMap[K] {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids);
  return e;
}

function numRow(label: string, value: number, apply: (v: number) => void, opt: { step?: number; min?: number; readonly?: boolean } = {}): HTMLElement {
  const i = el('input', { type: 'number', value: String(round(value, 3)), step: String(opt.step ?? 0.05) });
  if (opt.min !== undefined) i.min = String(opt.min);
  i.readOnly = !!opt.readonly;
  i.onchange = () => {
    const v = Number(i.value);
    if (Number.isFinite(v)) {
      apply(v);
      commit();
    }
  };
  return el('label', { className: 'row' }, label, i);
}

function selRow<T extends string>(label: string, value: T, opts: [T, string][], apply: (v: T) => void): HTMLElement {
  const s = el('select', {}, ...opts.map(([v, n]) => el('option', { value: v, textContent: n, selected: v === value })));
  s.onchange = () => {
    apply(s.value as T);
    commit();
  };
  return el('label', { className: 'row' }, label, s);
}

function btn(label: string, fn: () => void): HTMLButtonElement {
  return el('button', { textContent: label, onclick: fn });
}

const FLIP_NOTE = '正面在 a→b 的右手邊（有小三角）';

function renderProps(): void {
  propsEl.replaceChildren();
  const none = (t: string) => propsEl.append(el('div', { className: 'none', textContent: t }));
  if (selVertex >= 0 && st.room[selVertex]) {
    const p = st.room[selVertex];
    propsEl.append(
      el('div', {}, `外框頂點 ${selVertex + 1}／${st.room.length}`),
      numRow('u', p[0], (v) => (p[0] = v), { step: GRID }),
      numRow('v', p[1], (v) => (p[1] = v), { step: GRID }),
      btn('刪除頂點', deleteSelected),
    );
    return;
  }
  const it = st.items[selected];
  if (!it) return none('沒有選取。選取工具點物件。');
  const name = (() => {
    if (it.type === 'wall') return '牆';
    if (it.type === 'partition') return '隔板';
    if (it.type === 'door') return it.style === 'wood' ? '木門' : '玻璃門';
    if (it.type === 'label') return '標註';
    return spec(it.kind)?.label ?? it.kind;
  })();
  propsEl.append(el('div', {}, name));
  if (it.type === 'label') {
    const t = el('input', { type: 'text', value: it.text });
    t.onchange = () => {
      if (t.value.trim()) it.text = t.value.trim();
      commit();
    };
    propsEl.append(el('label', { className: 'row' }, '文字', t), btn('刪除', deleteSelected));
    return;
  }
  if ('a' in it) propsEl.append(numRow('長度', dist(it.a, it.b), () => {}, { readonly: true }));
  if (it.type === 'door') {
    propsEl.append(
      numRow('高', it.height, (v) => (it.height = v), { min: 0.5 }),
      selRow('鉸鏈', it.hinge, [['left', '左（a 端）'], ['right', '右（b 端）']], (v) => (it.hinge = v)),
      selRow('樣式', it.style, [['wood', '木門'], ['glass', '玻璃門']], (v) => (it.style = v)),
    );
  } else if (it.type === 'line') {
    propsEl.append(numRow('深', it.depth, (v) => (it.depth = v), { min: 0.02, step: 0.01 }), numRow('高', it.height, (v) => (it.height = v), { min: 0.1 }));
  } else if (it.type === 'point') {
    propsEl.append(
      numRow('寬', it.width, (v) => (it.width = v), { min: 0.05 }),
      numRow('深', it.depth, (v) => (it.depth = v), { min: 0.05 }),
      numRow('高', it.height, (v) => (it.height = v), { min: 0.1 }),
      numRow('角度', it.rot, (v) => (it.rot = normRot(v)), { step: 15 }),
    );
  }
  const row = el('div', { className: 'btns' });
  if (it.type === 'line' || it.type === 'door' || it.type === 'point') row.append(btn('翻轉正面', () => (flip(it), commit())));
  row.append(btn('轉 90°（R）', () => (rotate90(it), commit())), btn('複製（⌘D）', duplicate), btn('刪除', deleteSelected));
  propsEl.append(row);
  if (it.type === 'line' || it.type === 'door') propsEl.append(el('div', { className: 'none', textContent: FLIP_NOTE }));
  if (it.type === 'line' && it.kind === 'whiteboard') propsEl.append(el('div', { className: 'none', textContent: '白板要貼牆（建置時會吸到最近的牆）' }));
}

const toHex = (c: number[]) => `#${c.map((x) => Math.round(Math.min(1, Math.max(0, x)) * 255).toString(16).padStart(2, '0')).join('')}`;
const fromHex = (h: string): [number, number, number] => [1, 3, 5].map((i) => round(parseInt(h.slice(i, i + 2), 16) / 255, 3)) as [number, number, number];

function renderScene(): void {
  if (sceneEl.contains(document.activeElement) && document.activeElement?.tagName === 'INPUT') return;
  sceneEl.replaceChildren();
  const name = el('input', { type: 'text', value: meta.scene });
  name.onchange = () => {
    meta.scene = name.value.trim() || game;
    commit();
  };
  const yaw = el('input', { type: 'number', value: String(meta.yaw_deg), step: '1' });
  yaw.onchange = () => {
    meta.yaw_deg = Number(yaw.value) || 0;
    commit();
  };
  const color = (label: string, k: 'wall' | 'floor') => {
    const i = el('input', { type: 'color', value: toHex(meta.colors[k]) });
    i.onchange = () => {
      meta.colors[k] = fromHex(i.value);
      commit();
    };
    return el('label', { className: 'row' }, label, i);
  };
  sceneEl.append(el('label', { className: 'row' }, '場景名', name), el('label', { className: 'row' }, '方位角（度）', yaw), color('牆色', 'wall'), color('地板色', 'floor'));
}

// ---- 工具、互動 ----

function setTool(t: Tool): void {
  tool = t;
  pending = null;
  roomDraft = [];
  selected = -1;
  selVertex = -1;
  document.querySelectorAll<HTMLButtonElement>('#tools button').forEach((b) => b.classList.toggle('on', b.dataset.tool === t));
  const f = spec(t);
  hintEl.textContent = HINTS[t] ?? (f?.line ? `點起點、點終點（或拖曳）畫${f.label}的長邊中線；深度在右邊調` : f ? `點一下放${f.label}；R 轉 90°` : '');
  depthIn.disabled = !f?.line;
  depthIn.value = f?.line ? String(depths[t]) : '';
  renderProps();
  draw();
}

const tb = $('tools');
TOOLS.forEach((t, i) => {
  const b = document.createElement('button');
  b.dataset.tool = t.id;
  b.innerHTML = `<span class="sw" style="background:${t.color}"></span>${t.name}${i < 10 ? `<kbd>${(i + 1) % 10}</kbd>` : ''}`;
  b.onclick = () => setTool(t.id);
  tb.appendChild(b);
});

depthIn.onchange = () => {
  const v = Number(depthIn.value);
  if (v > 0 && spec(tool)?.line) depths[tool] = v;
};

function deleteSelected(): void {
  if (selVertex >= 0) {
    if (st.room.length <= 3) st.room = [];
    else st.room.splice(selVertex, 1);
    selVertex = -1;
    commit();
  } else if (selected >= 0) {
    st.items.splice(selected, 1);
    selected = -1;
    commit();
  }
}

function duplicate(): void {
  const it = st.items[selected];
  if (!it) return;
  const c = structuredClone(it);
  moveBy(c, 0.2, 0.2);
  st.items.push(c);
  selected = st.items.length - 1;
  commit();
}

function finishLine(b: Pt): void {
  if (!pending || dist(pending, b) < 0.1) return;
  st.items.push(lineItem(tool, pending, b));
  pending = CONTINUOUS.has(tool) ? b : null;
  commit();
}

function closeRoom(): void {
  if (roomDraft.length >= 3) {
    st.room = roomDraft;
    roomDraft = [];
    commit();
  }
}

const evPos = (e: MouseEvent): Pt => {
  const r = cv.getBoundingClientRect();
  return [e.clientX - r.left, e.clientY - r.top];
};

cv.addEventListener('contextmenu', (e) => e.preventDefault());
cv.addEventListener('pointerdown', (e) => {
  cv.setPointerCapture(e.pointerId);
  const [sx, sy] = evPos(e);
  if (e.button === 2 || e.button === 1 || spaceDown) {
    panning = { sx, sy, ox: view.ox, oy: view.oy };
    return;
  }
  const raw = toWorld(view, [sx, sy]);
  downAt = { sx, sy };
  if (tool === 'select') {
    const it = st.items[selected];
    if (it && 'a' in it) {
      for (const k of ['a', 'b'] as const) {
        const s = S(it[k]);
        if (Math.hypot(s[0] - sx, s[1] - sy) < 9) {
          dragging = { kind: k, start: raw, orig: structuredClone(it) };
          return;
        }
      }
    }
    const vi = st.room.findIndex((p) => Math.hypot(S(p)[0] - sx, S(p)[1] - sy) < 9);
    if (vi >= 0) {
      selVertex = vi;
      selected = -1;
      dragging = { kind: 'room', start: raw, orig: [...st.room[vi]] as Pt };
      renderProps();
      draw();
      return;
    }
    selVertex = -1;
    selected = pick(raw);
    if (selected >= 0) dragging = { kind: 'move', start: raw, orig: structuredClone(st.items[selected]) };
    renderProps();
    draw();
    return;
  }
  if (tool === 'room') {
    const p = snapP(raw, roomDraft[roomDraft.length - 1] ?? null, e.shiftKey);
    if (!roomDraft.length && st.room.length >= 3 && !confirm('已經有房間外框了（只能有一個）。重畫會取代它，確定嗎？')) return;
    if (roomDraft.length >= 3 && dist(p, roomDraft[0]) < 0.2) closeRoom();
    else roomDraft.push(p);
    draw();
    return;
  }
  const p = snapP(raw, pending, e.shiftKey);
  if (POINT_TOOLS.has(tool)) {
    st.items.push(pointItem(tool, p));
    commit();
    return;
  }
  if (tool === 'label') {
    const t = prompt('標註文字');
    if (t?.trim()) {
      st.items.push({ type: 'label', p, text: t.trim() });
      commit();
    }
    return;
  }
  if (pending) finishLine(p);
  else pending = p;
  draw();
});

cv.addEventListener('pointermove', (e) => {
  const [sx, sy] = evPos(e);
  if (panning) {
    view = { ...view, ox: panning.ox - (sx - panning.sx) / view.scale, oy: panning.oy - (sy - panning.sy) / view.scale };
    draw();
    return;
  }
  const raw = toWorld(view, [sx, sy]);
  coordEl.textContent = `u ${raw[0].toFixed(2)}　v ${raw[1].toFixed(2)}`;
  if (dragging) {
    const o = dragging.orig;
    if (dragging.kind === 'room') {
      st.room[selVertex] = snapP(raw, null, false);
    } else {
      const it = st.items[selected];
      if (dragging.kind === 'move') {
        let dx = raw[0] - dragging.start[0];
        let dy = raw[1] - dragging.start[1];
        if (snapBox.checked) {
          dx = Math.round(dx / GRID) * GRID;
          dy = Math.round(dy / GRID) * GRID;
        }
        const oi = o as EItem;
        if ('a' in oi && 'a' in it) {
          it.a = [round(oi.a[0] + dx, 3), round(oi.a[1] + dy, 3)];
          it.b = [round(oi.b[0] + dx, 3), round(oi.b[1] + dy, 3)];
        } else if ('p' in oi && 'p' in it) it.p = [round(oi.p[0] + dx, 3), round(oi.p[1] + dy, 3)];
      } else if ('a' in it) {
        const oi = o as Extract<EItem, { a: Pt }>;
        const other = dragging.kind === 'a' ? oi.b : oi.a;
        it[dragging.kind] = snapP(raw, other, e.shiftKey);
      }
    }
    draw();
    return;
  }
  const from = tool === 'room' ? (roomDraft[roomDraft.length - 1] ?? null) : pending;
  cursor = tool === 'select' ? null : snapP(raw, from, e.shiftKey);
  draw();
});

cv.addEventListener('pointerup', (e) => {
  const [sx, sy] = evPos(e);
  if (panning) {
    panning = null;
    return;
  }
  if (dragging) {
    const now = dragging.kind === 'room' ? st.room[selVertex] : st.items[selected];
    const moved = JSON.stringify(now) !== JSON.stringify(dragging.orig);
    dragging = null;
    if (moved) commit();
    return;
  }
  // 拖曳畫線：放開的位置當終點
  if (pending && downAt && Math.hypot(sx - downAt.sx, sy - downAt.sy) > 8) finishLine(snapP(toWorld(view, [sx, sy]), pending, e.shiftKey));
  downAt = null;
  draw();
});

cv.addEventListener('dblclick', () => {
  pending = null;
  draw();
});

cv.addEventListener(
  'wheel',
  (e) => {
    e.preventDefault();
    view = zoomAt(view, evPos(e), Math.exp(-e.deltaY * 0.0015));
    draw();
  },
  { passive: false },
);

addEventListener('keydown', (e) => {
  const tag = (e.target as HTMLElement).tagName;
  if (tag === 'INPUT' || tag === 'SELECT') return;
  const mod = e.metaKey || e.ctrlKey;
  if (mod && e.key.toLowerCase() === 'z') {
    e.preventDefault();
    if (e.shiftKey) redo();
    else undo();
    return;
  }
  if (mod && e.key.toLowerCase() === 's') {
    e.preventDefault();
    void save();
    return;
  }
  if (mod && e.key.toLowerCase() === 'd') {
    e.preventDefault();
    duplicate();
    return;
  }
  if (e.code === 'Space') {
    spaceDown = true;
    e.preventDefault();
    return;
  }
  if (e.key === 'Enter' && tool === 'room') {
    closeRoom();
    return;
  }
  if (e.key === 'Escape' || e.key === 'Enter') {
    pending = null;
    roomDraft = [];
    selected = -1;
    selVertex = -1;
    renderProps();
    draw();
    return;
  }
  if (e.key === 'Delete' || e.key === 'Backspace') {
    deleteSelected();
    return;
  }
  if (e.key.toLowerCase() === 'g') {
    snapBox.checked = !snapBox.checked;
    return;
  }
  if (e.key.toLowerCase() === 'r' && st.items[selected]) {
    rotate90(st.items[selected]);
    commit();
    return;
  }
  const arrows: Record<string, Pt> = { ArrowLeft: [-NUDGE, 0], ArrowRight: [NUDGE, 0], ArrowUp: [0, -NUDGE], ArrowDown: [0, NUDGE] };
  if (arrows[e.key] && (selected >= 0 || selVertex >= 0)) {
    e.preventDefault();
    const [dx, dy] = arrows[e.key];
    if (selVertex >= 0) st.room[selVertex] = [round(st.room[selVertex][0] + dx, 3), round(st.room[selVertex][1] + dy, 3)];
    else moveBy(st.items[selected], dx, dy);
    commit();
    return;
  }
  if (/^[0-9]$/.test(e.key) && !mod) {
    const i = (Number(e.key) + 9) % 10;
    if (TOOLS[i]) setTool(TOOLS[i].id);
  }
});
addEventListener('keyup', (e) => {
  if (e.code === 'Space') spaceDown = false;
});
addEventListener('resize', () => {
  resize();
  if (!fitted) resetView();
  draw();
});
addEventListener('beforeunload', (e) => {
  if (isDirty()) e.preventDefault();
});

$('save').onclick = () => void save();
$('undo').onclick = undo;
$('redo').onclick = redo;
$('apply').onclick = () => void apply();
$('clear').onclick = () => {
  if (!(st.items.length || st.room.length) || !confirm('清除全部物件？（存檔前都能復原）')) return;
  st = { room: [], items: [] };
  selected = -1;
  commit();
};

// ---- 啟動：讀伺服器存檔與底圖；有沒存檔的草稿問要不要還原 ----

async function main(): Promise<void> {
  $('title').textContent = `畫佈局：${game || '（沒給 game）'}`;
  if (!project || !game) {
    statusEl.textContent = '網址要帶 ?project=專案&game=遊戲版名';
    resize();
    setTool('wall');
    return;
  }
  let server: Drawing | null = null;
  try {
    const res = await fetch(`/api/draw?project=${enc(project)}&game=${enc(game)}`);
    const d = (await res.json()) as { drawing?: unknown; exists?: boolean; plan?: PlanMeta | null; error?: string };
    if (!res.ok) throw new Error(d.error ?? `HTTP ${res.status}`);
    server = normalizeDrawing(d.drawing);
    plan = d.plan ?? null;
    if (!d.exists && plan?.yaw_deg) server.yaw_deg = plan.yaw_deg;
  } catch (e) {
    statusEl.textContent = `讀檔失敗：${e instanceof Error ? e.message : e}`;
  }
  if (plan) {
    const im = new Image();
    // 不用 decode()：分頁在背景時它可能一直不 resolve
    await new Promise<void>((res) => {
      im.onload = () => res();
      im.onerror = () => res();
      im.src = `/scenes/${[project, '遊戲版', game, 'ref', 'plan.png'].map(enc).join('/')}`;
    });
    if (im.naturalWidth) img = im;
  }
  if (server) {
    st = fromDrawing(server);
    meta.scene = server.scene || game;
    meta.yaw_deg = server.yaw_deg;
    meta.colors = server.colors;
  }
  savedSnap = snapshot();
  history = new History(savedSnap);
  try {
    const draft = localStorage.getItem(draftKey(project, game));
    if (draft && draft !== savedSnap && confirm('找到沒存檔的草稿，要還原嗎？（取消＝丟掉草稿）')) {
      restore(draft);
      history.push(draft);
      statusEl.textContent = '已載入瀏覽器裡沒存檔的草稿';
    } else if (draft && draft !== savedSnap) localStorage.removeItem(draftKey(project, game));
  } catch {
    // 無痕視窗
  }
  resize();
  resetView();
  setTool('wall');
  refreshAll();
  void pollJob();
}

void main();
