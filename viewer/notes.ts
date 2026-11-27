import { existsSync, mkdirSync, rmSync, statSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { readJson, safeFolder, validProject, writeJson } from './projects.ts';

// 遊戲版的「回報」：使用者在網頁漫遊裡對準問題按 M，插旗＋截圖＋一句話；agent 讀完修好再回覆。
// 存在 data/projects/<專案>/遊戲版/<名>/回報/：notes.json（全部回報）、<編號>.jpg（插旗那一刻的畫面）。
// agent 那邊用 scan/tools/game/notes.py 讀、回覆（寫同一份 notes.json）。

export type NoteStatus = 'open' | 'fixed' | 'done';

export interface NoteMessage {
  from: 'user' | 'agent';
  text: string;
  at: string;
  /** 回報資料夾裡的圖（agent 回覆附的修好後對照圖） */
  image?: string;
}

export interface Note {
  id: number;
  /** open＝待處理、fixed＝agent 說修好了（等使用者確認）、done＝使用者確認 */
  status: NoteStatus;
  created: string;
  /** 插旗時畫面是遊戲版還是掃描版 */
  version: string;
  /** three.js 相機（世界座標，看 −Z、上 +Y）；fov 是垂直視角（度） */
  camera: { position: number[]; quaternion: number[]; fov: number; aspect: number };
  /** 準星打到的點；打不到（看向天空）是 null */
  hit: { point: number[]; normal: number[]; room: number[] | null; height: number | null } | null;
  /** 打到的點附近的家具（清單 id），近的在前 */
  items: { id: string; label: string; dist: number }[];
  image: string;
  thread: NoteMessage[];
}

export interface NotesFile {
  notes: Note[];
}

const nums = (v: unknown, n: number): number[] | null =>
  Array.isArray(v) && v.length === n && v.every((x) => typeof x === 'number' && Number.isFinite(x)) ? (v as number[]) : null;
const round = (xs: number[], d = 4) => xs.map((x) => +x.toFixed(d));

export function notesDir(projectsDir: string, project: unknown, game: unknown): string {
  if (typeof project !== 'string' || !validProject(project)) throw new Error('專案名不對');
  if (!safeFolder(game)) throw new Error('遊戲版名不對');
  const dir = path.join(projectsDir, project, '遊戲版', game);
  if (!existsSync(dir) || !statSync(dir).isDirectory()) throw new Error(`沒有遊戲版「${game}」`);
  return path.join(dir, '回報');
}

export function readNotes(dir: string): NotesFile {
  const d = readJson(path.join(dir, 'notes.json'));
  return { notes: Array.isArray(d?.notes) ? (d.notes as Note[]) : [] };
}

/** data:image/jpeg;base64,… → Buffer；不是 JPEG 丟錯誤 */
function jpeg(dataUrl: unknown): Buffer {
  const m = typeof dataUrl === 'string' ? dataUrl.match(/^data:image\/jpeg;base64,([A-Za-z0-9+/=]+)$/) : null;
  if (!m) throw new Error('截圖要是 JPEG data URL');
  return Buffer.from(m[1], 'base64');
}

/** 遊戲版縮圖：寫到 遊戲版/<名>/thumb.jpg（JPEG、≤2 MB；名字照回報的規則檢查） */
export function saveThumb(projectsDir: string, project: unknown, game: unknown, image: unknown): void {
  const gameDir = path.dirname(notesDir(projectsDir, project, game));
  const img = jpeg(image);
  if (img.length > 2 << 20) throw new Error('縮圖不能超過 2 MB');
  writeFileSync(path.join(gameDir, 'thumb.jpg'), img);
}

/** 新增一則回報：檢查格式、編號接在最大的後面、截圖存成 <編號>.jpg。 */
export function addNote(dir: string, body: Record<string, unknown>, now = new Date()): Note {
  const text = typeof body.text === 'string' ? body.text.trim() : '';
  if (!text) throw new Error('要寫這裡怎麼了');
  const cam = (body.camera ?? {}) as Record<string, unknown>;
  const position = nums(cam.position, 3);
  const quaternion = nums(cam.quaternion, 4);
  if (!position || !quaternion || typeof cam.fov !== 'number' || typeof cam.aspect !== 'number') throw new Error('相機資料不對');
  const h = body.hit as Record<string, unknown> | null | undefined;
  const point = h ? nums(h.point, 3) : null;
  const normal = h ? nums(h.normal, 3) : null;
  const hit = point && normal ? { point: round(point), normal: round(normal, 3), room: h?.room ? round(nums(h.room, 2) ?? []) : null, height: typeof h?.height === 'number' ? +h.height.toFixed(3) : null } : null;
  const items = Array.isArray(body.items)
    ? (body.items as Record<string, unknown>[])
        .filter((it) => typeof it?.id === 'string')
        .slice(0, 5)
        .map((it) => ({ id: it.id as string, label: typeof it.label === 'string' ? it.label : '', dist: typeof it.dist === 'number' ? +it.dist.toFixed(3) : 0 }))
    : [];
  const img = jpeg(body.image);
  const file = readNotes(dir);
  const id = Math.max(0, ...file.notes.map((n) => n.id)) + 1;
  const name = `${String(id).padStart(3, '0')}.jpg`;
  const at = now.toISOString();
  const note: Note = {
    id,
    status: 'open',
    created: at,
    version: typeof body.version === 'string' ? body.version : '遊戲版',
    camera: { position: round(position), quaternion: round(quaternion, 6), fov: cam.fov, aspect: +cam.aspect.toFixed(4) },
    hit,
    items,
    image: name,
    thread: [{ from: 'user', text, at }],
  };
  mkdirSync(dir, { recursive: true });
  writeFileSync(path.join(dir, name), img);
  file.notes.push(note);
  writeJson(path.join(dir, 'notes.json'), file);
  return note;
}

/**
 * 使用者對一則回報的動作：
 *   { action: 'reply', text }   補充說明（已經 fixed／done 的會回到 open：還沒好）
 *   { action: 'done' }          確認修好
 *   { action: 'reopen', text? } 還沒好
 *   { action: 'delete' }        刪掉（連截圖）
 */
export function updateNote(dir: string, body: Record<string, unknown>, now = new Date()): Note | null {
  const file = readNotes(dir);
  const note = file.notes.find((n) => n.id === body.id);
  if (!note) throw new Error(`沒有第 ${String(body.id)} 則回報`);
  const text = typeof body.text === 'string' ? body.text.trim() : '';
  if (body.action === 'delete') {
    file.notes = file.notes.filter((n) => n !== note);
    for (const f of [note.image, ...note.thread.map((m) => m.image)]) if (f && safeFolder(f)) rmSync(path.join(dir, f), { force: true });
    writeJson(path.join(dir, 'notes.json'), file);
    return null;
  }
  if (body.action === 'done') note.status = 'done';
  else if (body.action === 'reopen' || body.action === 'reply') {
    if (body.action === 'reply' && !text) throw new Error('要寫內容');
    note.status = 'open';
  } else throw new Error('不知道要做什麼');
  if (text) note.thread.push({ from: 'user', text, at: now.toISOString() });
  writeJson(path.join(dir, 'notes.json'), file);
  return note;
}
