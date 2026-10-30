import {
  closeSync,
  existsSync,
  fstatSync,
  lstatSync,
  mkdirSync,
  openSync,
  readdirSync,
  readFileSync,
  readSync,
  realpathSync,
  renameSync,
  statSync,
  symlinkSync,
  writeFileSync,
} from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { parseFit, scanSourceId, summarizeFit } from './src/game.ts';

// 讀寫 data/projects/ 的「專案＋段」結構（合約見 docs/資料結構.md）。jobs.ts 與 api-middleware.ts 共用。

/**
 * 專案名、場景名：字母（含中文）、數字、-、_、.，第一個字不能是 . 或 -，不能有 ..，最多 64 字。
 * 會變成資料夾名、網址與腳本參數，所以不給斜線、反斜線、逗號、分號、引號、空白。
 */
export function validName(name: string): boolean {
  return /^[\p{L}\p{N}_][\p{L}\p{N}_.-]{0,63}$/u.test(name) && !name.includes('..');
}

/** 專案名：同 validName，另外可以有空白（不能在頭尾），例如「TUM 測試」。只當資料夾名與加了引號的參數用。 */
export function validProject(name: string): boolean {
  return /^[\p{L}\p{N}_][\p{L}\p{N} _.-]{0,63}$/u.test(name) && !name.includes('..') && !name.endsWith(' ');
}

/** 段資料夾名（scan record 取的，例如 20261019-083015_跨域-01）：只擋會跳出資料夾或變成指令選項的名字。 */
export function safeFolder(name: unknown): name is string {
  return typeof name === 'string' && name !== '' && !/[/\\\0]/.test(name) && !name.startsWith('.') && !name.startsWith('-');
}

export function readJson(file: string): Record<string, unknown> | null {
  try {
    const v = JSON.parse(readFileSync(file, 'utf8')) as unknown;
    return v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

export function writeJson(file: string, value: unknown): void {
  const tmp = `${file}.tmp`;
  writeFileSync(tmp, JSON.stringify(value, null, 2) + '\n');
  renameSync(tmp, file); // 寫一半當掉也不會留下壞掉的 JSON
}

/** 底下的資料夾（不含 . 開頭），照名字排 */
export function dirs(root: string): string[] {
  try {
    return readdirSync(root, { withFileTypes: true })
      .filter((d) => d.isDirectory() && !d.name.startsWith('.'))
      .map((d) => d.name)
      .sort();
  } catch {
    return [];
  }
}

const str = (v: unknown): string | null => (typeof v === 'string' ? v : null);
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const obj = (v: unknown): Record<string, unknown> => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : {});
const strings = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : []);

/** 本地時間「2026-10-19T12:00:00」（project.json 的 created） */
export function localIso(d = new Date()): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

// ---- 專案 ----

export interface ProjectInfo {
  name: string;
  created: string | null;
  note: string;
  segments: number;
  scenes: number;
}

export function listProjects(projectsDir: string): ProjectInfo[] {
  return dirs(projectsDir).map((name) => {
    const meta = readJson(path.join(projectsDir, name, 'project.json')) ?? {};
    return {
      name,
      created: str(meta.created),
      note: str(meta.note) ?? '',
      segments: dirs(path.join(projectsDir, name, '段')).length,
      scenes: dirs(path.join(projectsDir, name, '場景')).length,
    };
  });
}

export const projectExists = (projectsDir: string, name: unknown): name is string =>
  typeof name === 'string' && validProject(name) && existsSync(path.join(projectsDir, name));

/** data/projects/.current：管理頁目前選的專案；檔案沒有或專案資料夾不在了回 null。 */
export function readCurrent(projectsDir: string): string | null {
  let name: string;
  try {
    name = readFileSync(path.join(projectsDir, '.current'), 'utf8').split('\n')[0].trim();
  } catch {
    return null;
  }
  return projectExists(projectsDir, name) ? name : null;
}

export function writeCurrent(projectsDir: string, name: string): void {
  mkdirSync(projectsDir, { recursive: true });
  const tmp = path.join(projectsDir, '.current.tmp');
  writeFileSync(tmp, `${name}\n`);
  renameSync(tmp, path.join(projectsDir, '.current'));
}

/** 建專案：<專案>/project.json、段/、場景/。名字不對或已經有了丟錯誤（訊息給使用者看）。 */
export function createProject(projectsDir: string, name: string, note = ''): void {
  if (!validProject(name)) throw new Error(`專案名${PROJECT_RULE}`);
  const dir = path.join(projectsDir, name);
  if (existsSync(dir)) throw new Error(`已經有專案「${name}」`);
  mkdirSync(path.join(dir, '段'), { recursive: true });
  mkdirSync(path.join(dir, '場景'), { recursive: true });
  writeJson(path.join(dir, 'project.json'), { name, created: localIso(), note });
}

export const NAME_RULE = '只能用中英文字、數字、- _ .（不能用 . 或 - 開頭、不能有 ..、空白、斜線、逗號、分號，最多 64 字）';
export const PROJECT_RULE = '只能用中英文字、數字、空白、- _ .（不能用 . 或 - 開頭、不能有 ..、斜線、逗號、分號，最多 64 字）';

// ---- 段 ----

export interface Output {
  /** 有 scene.json＝成品做好了 */
  exists: boolean;
  /** 資料夾在（可能是做到一半的） */
  dir: boolean;
  /** 網頁漫遊的場景 ID（從 data/projects 起算） */
  id: string;
  finished: string | null;
  seconds: number | null;
  warnings: string[];
}

export interface SegmentInfo {
  /** 段/ 底下的資料夾名 */
  folder: string;
  /** raw/meta.json 的 name */
  name: string;
  started: string | null;
  seconds: number | null;
  frames: number | null;
  fps: number | null;
  color: string | null;
  device: string | null;
  /** 錄影本身記下的錯誤（summary.error） */
  error: string | null;
  /** 有 raw/frames.csv 才是錄完的段，build-raw.sh 才吃 */
  valid: boolean;
  preview: Output;
  model: Output;
  /** 有 map.db：正式模型做過，合併要用 */
  hasMap: boolean;
  /** 能拿去合併：有 模型/scene.json 與 map.db */
  mergeable: boolean;
}

function output(projectsDir: string, rel: string, record: unknown): Output {
  const r = obj(record);
  const dir = path.join(projectsDir, rel);
  return {
    exists: existsSync(path.join(dir, 'scene.json')),
    dir: existsSync(dir),
    id: rel.split(path.sep).join('/'),
    finished: str(r.finished),
    seconds: num(r.seconds),
    warnings: strings(r.warnings),
  };
}

export function segmentDir(projectsDir: string, project: string, folder: string): string {
  return path.join(projectsDir, project, '段', folder);
}

export function readSegment(projectsDir: string, project: string, folder: string): SegmentInfo {
  const dir = segmentDir(projectsDir, project, folder);
  const meta = readJson(path.join(dir, 'raw', 'meta.json')) ?? {};
  const summary = obj(meta.summary);
  const settings = obj(meta.settings);
  const record = readJson(path.join(dir, '段.json')) ?? {};
  const color = str(settings.color);
  const frames = num(summary.frames);
  const seconds = num(summary.seconds);
  const fpsTag = color?.match(/@\s*(\d+)/);
  const fps = num(settings.fps) ?? (fpsTag ? Number(fpsTag[1]) : frames && seconds ? Math.round(frames / seconds) : null);
  const rel = path.join(project, '段', folder);
  const model = output(projectsDir, path.join(rel, '模型'), record.model);
  const hasMap = existsSync(path.join(dir, 'map.db'));
  return {
    folder,
    name: str(meta.name) ?? folder.replace(/^\d{8}-\d{6}_/, ''),
    started: str(meta.started),
    seconds,
    frames,
    fps,
    color,
    device: str(obj(meta.device).name),
    error: str(summary.error),
    valid: existsSync(path.join(dir, 'raw', 'frames.csv')),
    preview: output(projectsDir, path.join(rel, '預覽'), record.preview),
    model,
    hasMap,
    mergeable: model.exists && hasMap,
  };
}

export function listSegments(projectsDir: string, project: string): SegmentInfo[] {
  return dirs(path.join(projectsDir, project, '段')).map((f) => readSegment(projectsDir, project, f));
}

// ---- 場景（合併出來的） ----

export interface MergedScene {
  /** 場景/ 底下的資料夾名 */
  name: string;
  /** 場景.json 的 segments（段資料夾名），第一個是座標原點 */
  segments: string[];
  created: string | null;
  model: Output;
}

export function listMergedScenes(projectsDir: string, project: string): MergedScene[] {
  return dirs(path.join(projectsDir, project, '場景')).map((name) => {
    const rel = path.join(project, '場景', name);
    const rec = readJson(path.join(projectsDir, rel, '場景.json')) ?? {};
    return { name, segments: strings(rec.segments), created: str(rec.created), model: output(projectsDir, path.join(rel, '模型'), rec.model) };
  });
}

// ---- 遊戲版（掃描當參考重建的輕量模型） ----

export interface GameVersion {
  /** 遊戲版/ 底下的資料夾名 */
  name: string;
  /** 模型/ 的狀態；成品在不在以 模型/scene.json 為準 */
  model: Output;
  /** 模型/scene.json 最後修改時間（ISO） */
  updated: string | null;
  /** 沒有成品，而且被合併的遊戲版當模組用，或只有 instances.json（沒有 模型/、instances.fit.json、modules）：不能單獨開 */
  module: boolean;
  /** 把這份當模組的遊戲版 */
  usedBy: string[];
  /** 這份合併了哪些模組 */
  modules: string[];
  /** scene.json 的 stats.renderFaces */
  faces: number | null;
  /** 家具件數：instances.fit.json 的 items，沒有就用 scene.json 的 stats.items */
  items: number | null;
  /** sure: false（推測的）件數 */
  unsure: number;
  /** 推測但掃描裡找不到、被拿掉的件數 */
  removed: number;
  /** 參考的掃描（「段/<段>」「場景/<場景>」）：scene.json 的 source，舊的沒有就用 instances.fit.json 記的段 */
  source: string | null;
  /** 參考的掃描模型的場景 ID；它的 scene.json 不在就是 null */
  sourceId: string | null;
  /** 導覽影片 導覽/tour.mp4 的最後修改時間（ISO）；還沒做是 null */
  tour: string | null;
  /** 有畫佈局（遊戲版/<名>/drawing.json）：管理頁給「畫佈局」連結；沒掃描的空間只有這個也算遊戲版 */
  hasDrawing: boolean;
}

/** 模組：instances.json 的 modules[].spec（相對那份清單）指到的資料夾名，沒有 spec 用 name */
function moduleNames(spec: Record<string, unknown>): string[] {
  if (!Array.isArray(spec.modules)) return [];
  return spec.modules
    .map((m) => obj(m))
    .map((m) => (typeof m.spec === 'string' ? path.basename(path.dirname(path.posix.normalize(`x/${m.spec}`))) : str(m.name)))
    .filter((n): n is string => Boolean(n));
}

export function listGameVersions(projectsDir: string, project: string): GameVersion[] {
  const root = path.join(projectsDir, project, '遊戲版');
  const names = dirs(root).filter((n) => existsSync(path.join(root, n, 'instances.json')) || existsSync(path.join(root, n, '模型')) || existsSync(path.join(root, n, 'drawing.json')));
  const specs = new Map(names.map((n) => [n, readJson(path.join(root, n, 'instances.json')) ?? {}]));
  const usedBy = new Map<string, string[]>();
  for (const [n, spec] of specs) for (const m of moduleNames(spec)) usedBy.set(m, [...(usedBy.get(m) ?? []), n]);
  return names.map((name) => {
    const rel = path.join(project, '遊戲版', name);
    const model = output(projectsDir, path.join(rel, '模型'), {});
    const scene = model.exists ? (readJson(path.join(projectsDir, rel, '模型', 'scene.json')) ?? {}) : {};
    const fitFile = path.join(projectsDir, rel, 'instances.fit.json');
    const hasFit = existsSync(fitFile);
    const fitRaw = readJson(fitFile); // 建置中可能寫到一半：讀不到就當沒有
    const fit = parseFit(fitRaw);
    const sum = summarizeFit(fit);
    const spec = specs.get(name) ?? {};
    const segment = fit.segment ?? (str(spec.segment) || null);
    const source = str(scene.source) || (segment ? `段/${segment}` : null);
    const sourceId = scanSourceId(project, str(scene.source) || null, segment);
    let updated: string | null = null;
    try {
      if (model.exists) updated = statSync(path.join(projectsDir, rel, '模型', 'scene.json')).mtime.toISOString();
    } catch {
      // 剛好被換掉
    }
    let tour: string | null = null;
    try {
      tour = statSync(path.join(projectsDir, rel, '導覽', 'tour.mp4')).mtime.toISOString();
    } catch {
      // 還沒做
    }
    const hasDrawing = existsSync(path.join(projectsDir, rel, 'drawing.json'));
    const users = usedBy.get(name) ?? [];
    const modules = moduleNames(spec);
    return {
      name,
      model,
      updated,
      // 合併模組的清單（有 modules）還沒建也不是模組，是「還沒建好」
      module: !model.exists && (users.length > 0 || (!model.dir && !hasFit && !hasDrawing && modules.length === 0)),
      usedBy: users,
      modules,
      faces: num(obj(scene.stats).renderFaces),
      items: fitRaw ? sum.items : num(obj(scene.stats).items),
      unsure: sum.unsure,
      removed: sum.removed,
      source,
      sourceId: sourceId && existsSync(path.join(projectsDir, sourceId, 'scene.json')) ? sourceId : null,
      tour,
      hasDrawing,
    };
  });
}

// ---- 打包 ----

export type PackMode = 'models' | 'results' | 'all' | 'remote';

/** 「只帶模型」不帶的：各段的原始錄影、中間檔、軌跡，與工作紀錄（相對專案資料夾的路徑片段）；「傳回成品」多帶軌跡（map.db，合併要用） */
function modelsSkip(parts: string[], keepMap = false): boolean {
  if (parts[0] === '工作紀錄') return true;
  return parts[0] === '段' && parts.length >= 3 && (parts[2] === 'raw' || parts[2] === 'work' || (!keepMap && parts[2] === 'map.db'));
}

/** zip -x 的樣式（在 data/projects/ 執行，路徑從 <專案>/ 開始）；要和 modelsSkip 一致 */
export function packExcludes(project: string, mode: 'models' | 'results' | 'all', jobId: string): string[] {
  const noRaw = [`${project}/段/*/raw/*`, `${project}/段/*/work/*`, `${project}/工作紀錄/*`, '*.DS_Store'];
  if (mode === 'models') return [...noRaw, `${project}/段/*/map.db`];
  if (mode === 'results') return noRaw;
  // 連原始錄影：全帶，只排除打包工作自己正在寫的紀錄
  return [`${project}/工作紀錄/${jobId}.*`, '*.DS_Store'];
}

/** 給別台電腦算：程式不帶的（任何一層的這些名字、最上層的這些、viewer/dist） */
const PROGRAM_SKIP_ANY = new Set(['.venv', 'node_modules', '__pycache__', '.pytest_cache', '.ruff_cache', '.mypy_cache', '.DS_Store']);
const PROGRAM_SKIP_TOP = new Set(['data', '.git', '.claude', '.superpowers', 'Log']);
const PROGRAM_SKIP_PATH = new Set(['viewer/dist']);

/** repo 裡要帶去別台電腦的程式檔（相對路徑）；捷徑只收指到檔案的 */
export function programFiles(root: string): string[] {
  const out: string[] = [];
  const walk = (rel: string) => {
    let entries;
    try {
      entries = readdirSync(path.join(root, rel), { withFileTypes: true });
    } catch {
      return; // 讀不到（例如 root 擁有的 Log/）就不帶
    }
    for (const d of entries) {
      const r = rel ? `${rel}/${d.name}` : d.name;
      if (PROGRAM_SKIP_ANY.has(d.name) || d.name.endsWith('.egg-info') || PROGRAM_SKIP_PATH.has(r) || (!rel && PROGRAM_SKIP_TOP.has(d.name))) continue;
      if (d.isDirectory()) walk(r);
      else if (d.isFile()) out.push(r);
      else if (d.isSymbolicLink()) {
        try {
          if (statSync(path.join(root, r)).isFile()) out.push(r);
        } catch {
          // 壞掉的捷徑
        }
      }
    }
  };
  walk('');
  return out.sort();
}

/** 資料夾（或檔案）總大小；skip 拿相對路徑片段判斷要不要算 */
export function sizeOf(p: string, skip: (parts: string[]) => boolean = () => false, parts: string[] = []): number {
  let st;
  try {
    st = lstatSync(p);
  } catch {
    return 0;
  }
  if (st.isFile()) return st.size;
  if (!st.isDirectory()) return 0;
  let total = 0;
  let names: string[] = [];
  try {
    names = readdirSync(p);
  } catch {
    return 0;
  }
  for (const n of names) {
    const next = [...parts, n];
    if (n === '.DS_Store' || skip(next)) continue;
    total += sizeOf(path.join(p, n), skip, next);
  }
  return total;
}

/** 每種打包各約多大（zip 前的位元組數；貼圖、深度圖本來就壓過，zip 不會小多少） */
export function packSizes(root: string, projectsDir: string, project: string): Record<PackMode, number> {
  const dir = path.join(projectsDir, project);
  const raw = dirs(path.join(dir, '段')).reduce((a, f) => a + sizeOf(path.join(dir, '段', f, 'raw')), 0);
  const program = programFiles(root).reduce((a, f) => a + sizeOf(path.join(root, f)), 0);
  return { models: sizeOf(dir, (p) => modelsSkip(p)), results: sizeOf(dir, (p) => modelsSkip(p, true)), all: sizeOf(dir), remote: program + raw + sizeOf(path.join(dir, 'project.json')) };
}

/** 給別台電腦算的 zip 最上層資料夾名：scaner_school-<專案> */
export const remoteTop = (root: string, project: string) => `${path.basename(root)}-${project}`;

export function remoteReadme(project: string, segs: SegmentInfo[]): string {
  const withRaw = segs.filter((s) => s.valid);
  const secs = withRaw.reduce((a, s) => a + (s.seconds ?? 0), 0);
  const min = (s: number) => Math.max(1, Math.round(s / 60));
  return `校園掃描：幫忙把專案「${project}」做成模型

這包是程式＋專案「${project}」的原始錄影（${withRaw.length} 段，錄影共約 ${min(secs)} 分鐘）。
請在你的 Mac 上把每一段做成正式模型，打包傳回來。

需求
- Apple Silicon 的 Mac，macOS Tahoe
- Homebrew，裝好後在終端機執行：brew install uv pnpm node

步驟
1. 解壓縮（就是這個資料夾），打開「終端機」，cd 到這個資料夾。
2. 安裝 RTAB-Map：bash scripts/fetch-deps.sh --rtabmap-only
3. 在 Finder 雙擊「開始.command」，瀏覽器會打開管理頁（第一次會先安裝套件，要等幾分鐘）。
4. 管理頁上方選專案「${project}」。
5. 按「全部生成」，每一段會排進佇列，一次跑一段。
6. 全部完成後按「打包」，選「傳回成品」（模型＋合併要用的軌跡，不含原始錄影）。
7. 把做出來的 zip（在 data/exports/ 裡，管理頁有按鈕可以在 Finder 顯示）傳回去。

預估時間
- 每段約錄影長度的 2.5 倍，這包合計約 ${min(secs * 2.5)} 分鐘；一次跑一段。
- 記憶體高峰約 5.5 GB。
- 跑的時候 Mac 不會自己睡著，但筆電不要闔上蓋子。
`;
}

/**
 * 給別台電腦算：在 staging 底下擺出 zip 的樣子（都是捷徑，zip 會跟著捷徑讀真的檔案），回傳最上層資料夾名。
 *   <scaner_school-專案>/  程式檔、給處理的人看.txt、data/projects/.current、data/projects/<專案>/project.json、段/<段>/raw
 */
export function stageRemote(root: string, projectsDir: string, project: string, staging: string): string {
  const top = remoteTop(root, project);
  const base = path.join(staging, top);
  const link = (target: string, at: string) => {
    mkdirSync(path.dirname(at), { recursive: true });
    symlinkSync(target, at);
  };
  for (const f of programFiles(root)) link(realpathSync(path.join(root, f)), path.join(base, f));
  const src = path.join(projectsDir, project);
  const dest = path.join(base, 'data', 'projects', project);
  mkdirSync(path.join(dest, '段'), { recursive: true });
  if (existsSync(path.join(src, 'project.json'))) link(path.join(src, 'project.json'), path.join(dest, 'project.json'));
  for (const f of dirs(path.join(src, '段'))) {
    const raw = path.join(src, '段', f, 'raw');
    if (existsSync(raw)) link(raw, path.join(dest, '段', f, 'raw'));
  }
  writeFileSync(path.join(base, 'data', 'projects', '.current'), `${project}\n`); // 那邊打開管理頁就選好這個專案
  writeFileSync(path.join(base, '給處理的人看.txt'), remoteReadme(project, listSegments(projectsDir, project)));
  return top;
}

// ---- 匯入 ----

/** 已存在的段：這些項目逐項合併；raw/ 一律沿用本地 */
const SEGMENT_ITEMS = ['raw', '模型', '預覽', 'map.db', '段.json'];

export interface ImportInfo {
  zip: string;
  bytes: number;
  project: string;
  /** zip 裡到 <專案>/ 之前的路徑：專案包是 ''，給別台電腦算的是 scaner_school-<專案>/data/projects/ */
  prefix: string;
  /** models：只帶模型；all：連原始錄影 */
  kind: 'models' | 'all';
  /** 本地沒有這個專案：整個建立 */
  fresh: boolean;
  segments: string[];
  scenes: string[];
  /** 本地沒有、會搬進去的（相對專案資料夾）；fresh 時是空的 */
  adds: string[];
  /** 本地已經有、要使用者選保留或覆蓋的 */
  conflicts: string[];
  /** 不搬的（本地已有原始錄影，沿用本地） */
  skips: string[];
}

function readAt(fd: number, len: number, pos: number): Buffer {
  const buf = Buffer.alloc(len);
  let got = 0;
  while (got < len) {
    const n = readSync(fd, buf, got, len - got, pos + got);
    if (n === 0) throw new Error('zip 被截斷了');
    got += n;
  }
  return buf;
}

/**
 * zip 裡的檔名（讀 central directory，不解壓；支援 4 GB 以上的 Zip64）。
 * 不用 unzip -Z1：macOS 的 unzip 列檔名時會把部分中文字的位元組當成不能印的字換成 ?（「模型」變「模�??」），解壓倒是正常。
 */
export function zipEntries(file: string): string[] {
  const fd = openSync(file, 'r');
  try {
    const size = fstatSync(fd).size;
    const tailLen = Math.min(size, 65535 + 22 + 20);
    const tail = readAt(fd, tailLen, size - tailLen);
    let eocd = -1;
    for (let i = tailLen - 22; i >= 0; i--) {
      if (tail.readUInt32LE(i) === 0x06054b50) {
        eocd = i;
        break;
      }
    }
    if (eocd < 0) throw new Error('不是 zip');
    let count = tail.readUInt16LE(eocd + 10);
    let cdSize = tail.readUInt32LE(eocd + 12);
    let cdOff = tail.readUInt32LE(eocd + 16);
    if (count === 0xffff || cdSize === 0xffffffff || cdOff === 0xffffffff) {
      const loc = eocd - 20;
      if (loc < 0 || tail.readUInt32LE(loc) !== 0x07064b50) throw new Error('Zip64 結尾壞掉');
      const rec = readAt(fd, 56, Number(tail.readBigUInt64LE(loc + 8)));
      if (rec.readUInt32LE(0) !== 0x06064b50) throw new Error('Zip64 結尾壞掉');
      count = Number(rec.readBigUInt64LE(32));
      cdSize = Number(rec.readBigUInt64LE(40));
      cdOff = Number(rec.readBigUInt64LE(48));
    }
    const cd = readAt(fd, cdSize, cdOff);
    const names: string[] = [];
    let p = 0;
    for (let i = 0; i < count; i++) {
      if (p + 46 > cd.length || cd.readUInt32LE(p) !== 0x02014b50) throw new Error('檔案清單壞掉');
      const n = cd.readUInt16LE(p + 28);
      names.push(cd.toString('utf8', p + 46, p + 46 + n));
      p += 46 + n + cd.readUInt16LE(p + 30) + cd.readUInt16LE(p + 32);
    }
    return names;
  } finally {
    closeSync(fd);
  }
}

/** 看 zip 裡有什麼、跟本地專案比；不是專案包丟錯誤。只讀檔名清單，不解壓。 */
export function inspectZip(projectsDir: string, zip: string): ImportInfo {
  if (!path.isAbsolute(zip)) throw new Error('要給完整路徑（/ 開頭）');
  if (!zip.toLowerCase().endsWith('.zip')) throw new Error('不是 .zip 檔');
  let st;
  try {
    st = statSync(zip);
  } catch {
    throw new Error(`找不到 ${zip}`);
  }
  if (!st.isFile()) throw new Error(`${zip} 不是檔案`);
  let entries: string[];
  try {
    entries = zipEntries(zip).map((e) => e.normalize('NFC'));
  } catch {
    throw new Error('打不開這個 zip（壞掉或不是 zip）');
  }
  for (const e of entries) {
    if (e.startsWith('/') || e.split('/').includes('..')) throw new Error(`zip 裡有可疑的路徑，不匯入：${e}`);
  }
  const roots = entries
    .map((e) => e.match(/^((?:[^/]+\/data\/projects\/)?)([^/]+)\/project\.json$/))
    .filter((m): m is RegExpMatchArray => m !== null);
  if (roots.length === 0) throw new Error('不是專案包：zip 裡找不到 <專案>/project.json');
  if (roots.length > 1) throw new Error('zip 裡有好幾個專案，一次只能匯入一個');
  const [, prefix, project] = roots[0];
  if (!validProject(project)) throw new Error(`專案名「${project}」不能用：${PROJECT_RULE}`);

  const base = `${prefix}${project}/`;
  const segItems = new Map<string, Set<string>>();
  const scenes = new Set<string>();
  for (const e of entries) {
    if (!e.startsWith(base)) continue;
    const parts = e.slice(base.length).split('/');
    if (parts[0] === '段' && parts[1] && parts.length >= 3 && parts[2] !== '') {
      if (!segItems.has(parts[1])) segItems.set(parts[1], new Set());
      segItems.get(parts[1])!.add(parts[2]);
    } else if (parts[0] === '段' && parts[1] && !segItems.has(parts[1])) segItems.set(parts[1], new Set());
    else if (parts[0] === '場景' && parts[1]) scenes.add(parts[1]);
  }
  for (const s of [...segItems.keys(), ...scenes]) if (!safeFolder(s)) throw new Error(`zip 裡的資料夾名不能用：${s}`);

  const local = path.join(projectsDir, project);
  const fresh = !existsSync(local);
  const info: ImportInfo = {
    zip,
    bytes: st.size,
    project,
    prefix,
    kind: [...segItems.values()].some((items) => items.has('raw')) ? 'all' : 'models',
    fresh,
    segments: [...segItems.keys()].sort(),
    scenes: [...scenes].sort(),
    adds: [],
    conflicts: [],
    skips: [],
  };
  if (fresh) return info;
  for (const seg of info.segments) {
    const rel = `段/${seg}`;
    if (!existsSync(path.join(local, rel))) {
      info.adds.push(rel);
      continue;
    }
    for (const item of SEGMENT_ITEMS) {
      if (!segItems.get(seg)!.has(item)) continue;
      const r = `${rel}/${item}`;
      if (!existsSync(path.join(local, r))) info.adds.push(r);
      else if (item === 'raw') info.skips.push(r);
      else info.conflicts.push(r);
    }
  }
  for (const sc of info.scenes) {
    const rel = `場景/${sc}`;
    (existsSync(path.join(local, rel)) ? info.conflicts : info.adds).push(rel);
  }
  return info;
}

export interface ZipCandidate {
  path: string;
  name: string;
  where: string;
  bytes: number;
  modified: string;
}

/** data/exports/ 與 ~/Downloads/ 裡的 .zip，新的在前 */
export function importCandidates(exportsDir: string, downloadsDir = path.join(os.homedir(), 'Downloads')): ZipCandidate[] {
  const out: ZipCandidate[] = [];
  for (const [dir, where] of [
    [exportsDir, 'data/exports'],
    [downloadsDir, '下載'],
  ] as const) {
    let names: string[] = [];
    try {
      names = readdirSync(dir);
    } catch {
      continue;
    }
    for (const n of names) {
      if (!n.toLowerCase().endsWith('.zip') || n.startsWith('.') || n.endsWith('.partial.zip')) continue;
      try {
        const st = statSync(path.join(dir, n));
        if (st.isFile()) out.push({ path: path.join(dir, n), name: n, where, bytes: st.size, modified: st.mtime.toISOString() });
      } catch {
        // 剛好被刪掉
      }
    }
  }
  return out.sort((a, b) => b.modified.localeCompare(a.modified)).slice(0, 30);
}
