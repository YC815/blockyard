import { existsSync, mkdirSync, readdirSync } from 'node:fs';
import path from 'node:path';
import { readJson, safeFolder, validProject, writeJson } from './projects.ts';

// 遊戲版的「畫佈局」：沒掃描的空間（教師辦公室）由使用者在俯視圖上畫，存在 遊戲版/<名>/drawing.json（格式見 docs/資料結構.md）。
// 底圖是 ref/plan.png＋ref/plan.json（{u0, v0, ppm, yaw_deg, scene}），沒有就是空白格線。

export interface Drawing {
  version: 1;
  scene: string;
  yaw_deg: number;
  room: number[][];
  partitions: unknown[];
  doors: unknown[];
  items: unknown[];
  /** 只顯示，不進建置 */
  labels: unknown[];
  colors: { wall: number[]; floor: number[] };
}

export function blankDrawing(scene = ''): Drawing {
  return { version: 1, scene, yaw_deg: 0, room: [], partitions: [], doors: [], items: [], labels: [], colors: { wall: [0.92, 0.9, 0.85], floor: [0.62, 0.55, 0.48] } };
}

/** 遊戲版資料夾；專案或遊戲版名不合法丟錯誤（不准跳出資料夾）。create＝不存在就建立。 */
export function gameDir(projectsDir: string, project: unknown, game: unknown, create = false): string {
  if (typeof project !== 'string' || !validProject(project)) throw new Error('專案名不對');
  if (!safeFolder(game)) throw new Error('遊戲版名不對');
  if (!existsSync(path.join(projectsDir, project))) throw new Error(`沒有專案「${project}」`);
  const dir = path.join(projectsDir, project, '遊戲版', game);
  if (create) mkdirSync(dir, { recursive: true });
  return dir;
}

const isPt = (v: unknown): v is number[] => Array.isArray(v) && v.length === 2 && v.every((x) => typeof x === 'number' && Number.isFinite(x));
const isRgb = (v: unknown): v is number[] => Array.isArray(v) && v.length === 3 && v.every((x) => typeof x === 'number' && Number.isFinite(x));
const isObjs = (v: unknown): v is Record<string, unknown>[] => Array.isArray(v) && v.every((x) => x && typeof x === 'object' && !Array.isArray(x));

/** 檢查格式；不對丟錯誤。通過的原樣回傳（只留已知欄位）。 */
export function checkDrawing(body: unknown): Drawing {
  const d = body as Record<string, unknown> | null;
  if (!d || typeof d !== 'object') throw new Error('佈局格式不對');
  if (d.version !== 1) throw new Error('佈局 version 要是 1');
  if (typeof d.scene !== 'string') throw new Error('scene 要是字串');
  if (typeof d.yaw_deg !== 'number' || !Number.isFinite(d.yaw_deg)) throw new Error('yaw_deg 要是數字');
  if (!Array.isArray(d.room) || !d.room.every(isPt)) throw new Error('room 要是 [u,v] 的清單');
  if (!isObjs(d.partitions) || !d.partitions.every((p) => isPt(p.a) && isPt(p.b) && typeof p.id === 'string')) throw new Error('partitions 格式不對');
  if (!isObjs(d.doors) || !d.doors.every((x) => typeof x.id === 'string' && typeof x.u === 'number' && typeof x.v === 'number')) throw new Error('doors 格式不對');
  if (!isObjs(d.items) || !d.items.every((x) => typeof x.id === 'string' && typeof x.kind === 'string' && typeof x.u === 'number' && typeof x.v === 'number')) {
    throw new Error('items 格式不對');
  }
  const c = (d.colors ?? {}) as Record<string, unknown>;
  const blank = blankDrawing();
  return {
    version: 1,
    scene: d.scene,
    yaw_deg: d.yaw_deg,
    room: d.room,
    partitions: d.partitions,
    doors: d.doors,
    items: d.items,
    labels: Array.isArray(d.labels) ? d.labels.filter((l) => isObjs([l]) && isPt((l as Record<string, unknown>).p) && typeof (l as Record<string, unknown>).text === 'string') : [],
    colors: { wall: isRgb(c.wall) ? c.wall : blank.colors.wall, floor: isRgb(c.floor) ? c.floor : blank.colors.floor },
  };
}

export interface PlanMeta {
  u0: number;
  v0: number;
  ppm: number;
  yaw_deg: number;
  scene: string;
}

/** ref/plan.json＋ref/plan.png 都在才算有底圖 */
export function readPlan(dir: string): PlanMeta | null {
  const j = readJson(path.join(dir, 'ref', 'plan.json'));
  if (!j || !existsSync(path.join(dir, 'ref', 'plan.png'))) return null;
  const n = (v: unknown, d: number) => (typeof v === 'number' && Number.isFinite(v) ? v : d);
  const ppm = n(j.ppm, 0);
  if (ppm <= 0) return null;
  return { u0: n(j.u0, 0), v0: n(j.v0, 0), ppm, yaw_deg: n(j.yaw_deg, 0), scene: typeof j.scene === 'string' ? j.scene : '' };
}

/** GET：drawing.json（沒有或壞掉回空白，scene 預設用 plan 的或遊戲版名）＋底圖 */
export function loadDrawing(dir: string, game: string): { drawing: Drawing; exists: boolean; plan: PlanMeta | null } {
  const plan = readPlan(dir);
  const raw = readJson(path.join(dir, 'drawing.json'));
  if (raw) {
    try {
      return { drawing: checkDrawing(raw), exists: true, plan };
    } catch {
      // 壞掉的當沒有，回空白（不動檔案）
    }
  }
  const blank = blankDrawing(plan?.scene || game);
  blank.yaw_deg = plan?.yaw_deg ?? 0;
  return { drawing: blank, exists: false, plan };
}

/** POST：存檔（writeJson＝寫暫存再 rename）；game 資料夾不存在就建立 */
export function saveDrawing(projectsDir: string, project: unknown, game: unknown, body: unknown): Drawing {
  const drawing = checkDrawing(body);
  const dir = gameDir(projectsDir, project, game, true);
  writeJson(path.join(dir, 'drawing.json'), drawing);
  return drawing;
}

/** 有沒有哪個遊戲版的 drawing.json 的 scene 是這個名字（排 gamebuild 前檢查） */
export function hasDrawingScene(projectsDir: string, project: string, scene: string): boolean {
  const root = path.join(projectsDir, project, '遊戲版');
  let names: string[];
  try {
    names = readdirSync(root);
  } catch {
    return false;
  }
  return names.some((n) => !n.startsWith('.') && readJson(path.join(root, n, 'drawing.json'))?.scene === scene);
}
