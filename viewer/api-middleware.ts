import { execFile } from 'node:child_process';
import { createReadStream, existsSync, mkdirSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs';
import type { IncomingMessage, ServerResponse } from 'node:http';
import path from 'node:path';
import { type Eta, estimate, learn, type Model, PLAN, RateSampler, stepEstimate } from './eta.ts';
import { type Job, type JobKind, type JobRunner, type JobSpec, type LogInfo, outputKey } from './jobs.ts';
import { AiError, AiWatcher, gameAiInfo, listRuns, projectFile, promptText, resolveSource } from './ai.ts';
import { gameDir, loadDrawing, saveDrawing } from './drawing.ts';
import { addNote, notesDir, saveThumb, updateNote } from './notes.ts';
import { aiTemplate, PRESET_COMMANDS, parseSettings, readSettings, writeSettings } from './settings.ts';
import { runChecks } from './setup.ts';
import { type Exec, RecordApi, RecordError } from './record-api.ts';
import {
  createProject,
  type GameVersion,
  importCandidates,
  listGameVersions,
  inspectZip,
  listMergedScenes,
  listProjects,
  listSegments,
  type MergedScene,
  NAME_RULE,
  type PackMode,
  packSizes,
  type ProjectInfo,
  projectExists,
  readCurrent,
  readJson,
  readSegment,
  safeFolder,
  type SegmentInfo,
  segmentDir,
  validName,
  writeCurrent,
} from './projects.ts';

// 管理頁的 API，掛在 /api（Connect 會把前綴剝掉）。資料以專案為中心（data/projects/<專案>/，見 docs/資料結構.md）：
//   GET  /state                    專案列表、目前專案（段、場景、遊戲版）、工作（全部專案，含進度）
//   POST /projects                 建專案 { name, note? }，建好就切過去
//   POST /current                  切換目前專案 { name }（寫 data/projects/.current）
//   GET  /projects/<名>/size       每種打包各約多大
//   POST /jobs                     排工作：{ kind: 'build' | 'preview', project, segment }、{ kind: 'merge', project, name, segments }、
//                                  { kind: 'pack', project, mode: 'models' | 'results' | 'all' | 'remote' }、{ kind: 'import', zip, overwrite: [...] }、
//                                  { kind: 'tour', project, name }（遊戲版導覽影片，已經有了就換掉）、
//                                  { kind: 'gamebuild', project, name }（重建遊戲版 模型/；name＝遊戲版名，要有 instances.json；掃描來源：清單有 modules 用 場景/<name>，
//                                    否則用這個遊戲版參考的掃描、新空間用同名的段（有正式模型的最新一段）；跑 scripts/game-build.sh）、
//                                  { kind: 'ai', project, name, mode: 'new' | 'notes' }（AI 重建一輪：規劃→分工→建模→對照圖，輸出在 遊戲版/<name>/.ai/<時間>/；
//                                    要先在設定選 AI，沒選回 400「先在設定選一個 AI」；跑 scripts/game-ai.sh → scan game ai）、
//                                  { kind: 'roblox', project, name }（遊戲版 → Roblox Studio 檔，輸出 遊戲版/<name>/roblox/；跑 scripts/game-roblox.sh）
//   POST /game-merge               把場景裡各段已建好的空間遊戲版當模組合成一份 { project, scene }：寫 遊戲版/<scene>/instances.json（modules 照場景段的順序）再排 gamebuild；
//                                  已有同名遊戲版 409、有空間還沒建好 400（列出空間名）
//   POST /build-all                還沒有正式模型的段全部排進去 { project }
//   POST /rebuild                  刪掉成品再排一次：{ project, segment, kind: 'build' | 'preview' } 或 { project, scene }
//   POST /jobs/<id>/cancel         取消排隊或停止進行中
//   POST /jobs/<id>/redo           輸出已經存在而失敗：刪掉腳本印出的路徑再排一次
//   POST /jobs/<id>/reveal         在 Finder 顯示打包好的 zip
//   GET  /jobs/<id>/log            完整 log（純文字）
//   GET  /imports                  data/exports/ 與 ~/Downloads/ 裡的 .zip
//   POST /imports/inspect          看 zip 裡有什麼、和本地哪裡衝突 { zip }
//   POST /launch/<名>              開終端機跑 scripts/ 的 record／doctor.command（要 sudo 與鍵盤互動，不在伺服器裡跑）
//   POST /record/start            開始錄影 { name }：錄進目前專案；真相機經 osascript 跳密碼框（使用者取消回 409），SCAN_FAKE_CAMERA 有設就用假相機
//   POST /record/control          { cmd: 'toggle' | 'quit' }：這段結束／開始下一段、錄完了
//   GET  /record/status           行程狀態（status.json＋log 最後 30 行）；GET /record/preview.jpg 最新預覽
//   POST /doctor                  相機自檢（同樣經 osascript）；GET /doctor 回 log 與 PASS／FAIL 統計
//   POST /thumb                    遊戲版縮圖 { project, game, image（JPEG data URL，≤2 MB） } → 遊戲版/<名>/thumb.jpg
//   POST /notes                    遊戲版插旗回報 { project, game, text, camera, hit, items, version, image（JPEG data URL） }（見 notes.ts）
//   GET  /draw?project&game        遊戲版的畫佈局：{ drawing（沒有 drawing.json 回空白）, exists, plan（ref/plan.json，沒有底圖是 null） }（見 drawing.ts）
//   POST /draw                     存佈局 { project, game, drawing }（寫暫存再 rename；遊戲版資料夾不存在就建立）
//   POST /notes/update             { project, game, id, action: 'reply' | 'done' | 'reopen' | 'delete', text? }
//   GET  /settings                 { ai: { preset: 'claude'|'codex'|'opencode'|'gemini'|'cursor'|'custom'|'none', command, parallel }, presets }（data/settings.json，沒有用預設 none／3；presets＝各 preset 的指令範本）
//   POST /settings                 存 { ai: { preset, command?, parallel? } }；回存好的設定
//   GET  /setup                    設定檢查（setup.ts 的 runChecks）：[{ id, name, need, ok, detail, fix }]，含「AI」一項
//   GET  /ai/runs?project&name     這個遊戲版每一輪 AI 重建的 summary（新到舊）：{ id, dir, incomplete, mode, started, finished, ok, tasks, build_ok, items, compare, error }
//   GET  /file?project&p=<相對專案資料夾的路徑>  回檔案（jpg、png、md、json、log）；擋 ..、絕對路徑、跳出專案
//   GET  /ai/prompt?project&name&mode  { text }：沒有命令列 agent 的人貼到聊天 AI 的完整說明（規劃→自己做完每份任務；手動的輸出放 遊戲版/<name>/.ai/manual/）
//   POST /ai/watch                 { project, name, on }：盯 instances.json、parts/、專案的 家具/，安靜 15 秒後排一次 gamebuild（已有同一個建置在排或在跑就不重複）；狀態只在記憶體，/state 的遊戲版帶 watching
//   （錄影正常結束時，這次新出現的段會自動排正式模型）

export interface SegmentView extends SegmentInfo {
  /** 排工作的話預計要幾秒（照之前的工作按幀數比例；先做過預覽的話正式模型會沿用前 3 步） */
  estimate: { preview: number; build: number };
}

export interface SceneView extends MergedScene {
  /** segments 的段名（段被刪掉了就是資料夾名） */
  labels: string[];
}

export interface GameView extends GameVersion {
  /** 參考的掃描給人看的名字：段用段名、場景用場景名 */
  sourceLabel: string | null;
  /** 回報（回報/notes.json）：還沒處理的、agent 說修好了待確認的件數 */
  notes: { open: number; fixed: number };
  /** 縮圖（遊戲版/<名>/thumb.jpg）的修改時間（ISO）；沒有是 null */
  thumb: string | null;
  /** Roblox 輸出（roblox/school.glb）的修改時間（ISO）；沒有是 null */
  roblox: string | null;
  /** 最近一輪 AI 重建：結束時間（ISO）與是否全部成功；沒跑過是 null */
  ai: { lastRun: string | null; ok: boolean | null };
  /** 正在盯著檔案、有變動就自動重建 */
  watching: boolean;
}

export interface ProjectView {
  name: string;
  created: string | null;
  note: string;
  segments: SegmentView[];
  scenes: SceneView[];
  games: GameView[];
}

export interface JobView extends Job {
  /** 「生成「跨域-01」」這種給人看的標題 */
  title: string;
  /** 從哪來：段、合併哪幾段、zip 路徑 */
  from: string;
  /** 做完、成品還在的話，網頁漫遊的場景 ID */
  sceneId: string | null;
  /** 打包做完的 zip */
  output: { path: string; bytes: number } | null;
  log: LogInfo | null;
  /** 步驟、進度、預估完成時間；結束的工作只有步驟有意義 */
  eta: Eta;
}

export interface State {
  projects: ProjectInfo[];
  current: string | null;
  project: ProjectView | null;
  jobs: JobView[];
}

export const LAUNCHABLE: Record<string, string> = {
  record: 'scripts/record.command',
  doctor: 'scripts/doctor.command',
};

export const PACK_LABEL: Record<PackMode, string> = { models: '只帶模型', results: '傳回成品', all: '連原始錄影', remote: '給別台電腦算' };

export interface ApiOptions {
  runner: JobRunner;
  /** 開終端機；測試換掉 */
  launch?: (file: string) => Promise<void>;
  /** 跑錄影／自檢的 shell 指令（預設經 osascript 要 root）；測試換掉 */
  exec?: Exec;
  /** 假相機的 TUM 資料夾（預設讀環境變數 SCAN_FAKE_CAMERA） */
  fakeCamera?: string;
  /** 在 Finder 顯示；測試換掉 */
  reveal?: (file: string) => Promise<void>;
  /** 匯入候選的「下載」資料夾（預設 ~/Downloads）；測試換掉 */
  downloadsDir?: string;
  /** 盯檔安靜多久才重建（毫秒，預設 15 秒）；測試縮短 */
  watchQuietMs?: number;
}

const run = (cmd: string, args: string[]): Promise<void> =>
  new Promise((resolve, reject) => execFile(cmd, args, (err) => (err ? reject(err) : resolve())));
const openInTerminal = (file: string) => run('open', ['-a', 'Terminal', file]);
const revealInFinder = (file: string) => run('open', ['-R', file]);

class HttpError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}
const bad = (message: string) => new HttpError(400, message);

const MB = 1048576;
const sampler = new RateSampler();

/** 段的 raw/meta.json 名字與幀數（工作標題、預估用）；同一次 collectState 裡快取 */
function segmentMeta(runner: JobRunner, cache: Map<string, { name: string; frames: number | null }>, project: string, folder: string) {
  const key = `${project}/${folder}`;
  let v = cache.get(key);
  if (!v) {
    const meta = readJson(path.join(segmentDir(runner.projectsDir, project, folder), 'raw', 'meta.json')) ?? {};
    const summary = (meta.summary ?? {}) as Record<string, unknown>;
    v = {
      name: typeof meta.name === 'string' ? meta.name : folder.replace(/^\d{8}-\d{6}_/, ''),
      frames: typeof summary.frames === 'number' && summary.frames > 0 ? summary.frames : null,
    };
    cache.set(key, v);
  }
  return v;
}

/** build-raw.sh 會沿用的步驟：有 map.db（或排在前面的工作會做出它）前 3 步都沿用，否則看 work/ 裡的轉檔、raw.db */
function reusable(runner: JobRunner, kind: JobKind, project: string, segment: string | undefined, coming: Set<string>): Set<number> {
  if ((kind !== 'build' && kind !== 'preview') || !segment) return new Set();
  const dir = segmentDir(runner.projectsDir, project, segment);
  if (coming.has(dir) || existsSync(path.join(dir, 'map.db'))) return new Set([1, 2, 3]);
  const r = new Set<number>();
  if (existsSync(path.join(dir, 'work', 'rtabmap_in'))) r.add(1);
  if (existsSync(path.join(dir, 'work', 'raw.db'))) r.add(2);
  return r;
}

/** 新工作的預估秒數（沒開始、沒有 log） */
function plannedSecs(model: Model, kind: JobKind, units: number | null, reuse: Set<number>): number {
  return PLAN[kind].reduce((a, _, i) => a + (reuse.has(i + 1) ? 0 : stepEstimate(model, kind, i + 1, units)), 0);
}

function fileSize(p: string): number | null {
  try {
    return statSync(p).size;
  } catch {
    return null;
  }
}

function describeJob(runner: JobRunner, j: Job, meta: (p: string, f: string) => { name: string }): Pick<JobView, 'title' | 'from' | 'sceneId' | 'output'> {
  const seg = (f: string) => meta(j.project, f).name;
  const scene = (id: string) => (existsSync(path.join(runner.projectsDir, id, 'scene.json')) ? id : null);
  switch (j.kind) {
    case 'build':
    case 'preview':
      return {
        title: `${j.kind === 'build' ? '生成' : '快速預覽'}「${seg(j.segment ?? '')}」`,
        from: `${j.project}／段 ${j.segment}`,
        sceneId: j.status === 'done' ? scene(outputKey(j)) : null,
        output: null,
      };
    case 'merge':
      return {
        title: `合併「${j.name}」`,
        from: `${j.project}／` + (j.segments ?? []).map((s, i) => (i === 0 ? `${seg(s)}（原點）` : seg(s))).join(' → '),
        sceneId: j.status === 'done' ? scene(outputKey(j)) : null,
        output: null,
      };
    case 'pack': {
      const bytes = j.status === 'done' && j.pack ? fileSize(j.pack.out) : null;
      return {
        title: `打包「${j.project}」（${PACK_LABEL[j.pack?.mode ?? 'models']}）`,
        from: j.pack?.out ?? '',
        sceneId: null,
        output: bytes !== null ? { path: j.pack!.out, bytes } : null,
      };
    }
    case 'import':
      return { title: `匯入「${j.project}」`, from: j.import?.zip ?? '', sceneId: null, output: null };
    case 'tour':
      return { title: `導覽影片「${j.name}」`, from: `${j.project}／遊戲版 ${j.name}`, sceneId: null, output: null };
    case 'gamebuild':
      return { title: `建遊戲版「${j.name}」`, from: `${j.project}／${j.source ?? `場景/${j.name}`}`, sceneId: null, output: null };
    case 'ai':
      return { title: `AI ${j.mode === 'notes' ? '處理回報' : '重建'}「${j.name}」`, from: `${j.project}／${j.source ?? ''}`, sceneId: null, output: null };
    case 'roblox':
      return { title: `Roblox 檔「${j.name}」`, from: `${j.project}／遊戲版 ${j.name}`, sceneId: null, output: null };
  }
}

export function collectState(runner: JobRunner, now = Date.now(), watching: (project: string, name: string) => boolean = () => false): State {
  const dir = runner.projectsDir;
  const projects = listProjects(dir);
  const current = readCurrent(dir);
  const jobs = runner.list();
  const cache = new Map<string, { name: string; frames: number | null }>();
  const meta = (p: string, f: string) => segmentMeta(runner, cache, p, f);
  const logs = new Map(jobs.map((j) => [j.id, runner.logInfo(j)]));
  const mapMb = (j: Job) => {
    const mb = (j.segments ?? []).reduce((a, s) => a + (fileSize(path.join(segmentDir(dir, j.project, s), 'map.db')) ?? 0), 0) / MB;
    return mb > 0 ? mb : null;
  };
  const units = (j: Job): number | null => {
    switch (j.kind) {
      case 'merge':
        return mapMb(j);
      case 'pack':
        return j.pack ? j.pack.bytes / MB : null;
      case 'import':
        return j.import ? j.import.bytes / MB : null;
      default:
        return logs.get(j.id)?.frames ?? (j.segment ? meta(j.project, j.segment).frames : null);
    }
  };
  const model = learn(jobs.filter((j) => j.status === 'done').map((j) => ({ kind: j.kind, units: units(j), log: logs.get(j.id) ?? null })));

  let project: ProjectView | null = null;
  if (current) {
    const info = projects.find((p) => p.name === current);
    const segs = listSegments(dir, current);
    const names = new Map(segs.map((s) => [s.folder, s.name]));
    project = {
      name: current,
      created: info?.created ?? null,
      note: info?.note ?? '',
      segments: segs.map((s) => {
        const reuse = (kind: JobKind) => reusable(runner, kind, current, s.folder, new Set());
        return {
          ...s,
          estimate: { preview: plannedSecs(model, 'preview', s.frames, reuse('preview')), build: plannedSecs(model, 'build', s.frames, reuse('build')) },
        };
      }),
      scenes: listMergedScenes(dir, current).map((x) => ({ ...x, labels: x.segments.map((f) => names.get(f) ?? f) })),
      games: listGameVersions(dir, current).map((g) => {
        const m = g.source?.match(/^(段|場景)\/(.+)$/);
        return {
          ...g,
          sourceLabel: m ? (m[1] === '段' ? `段「${names.get(m[2]) ?? m[2]}」` : `場景「${m[2]}」`) : null,
          ...gameAiInfo(dir, current, g.name),
          watching: watching(current, g.name),
          thumb: mtimeIso(path.join(dir, current, '遊戲版', g.name, 'thumb.jpg')),
          roblox: mtimeIso(path.join(dir, current, '遊戲版', g.name, 'roblox', 'school.glb')),
        };
      }),
    };
  }

  // 照執行順序算：排隊中的接在前一個預計完成之後；前面的生成會做出 map.db，後面同一段的就會沿用前 3 步
  const etas = new Map<string, Eta>();
  const coming = new Set<string>();
  let nextStart = now;
  for (const j of jobs) {
    const isActive = j.status === 'queued' || j.status === 'running';
    const eta = estimate(j, logs.get(j.id) ?? null, {
      model,
      units: units(j),
      reuse: isActive ? reusable(runner, j.kind, j.project, j.segment, coming) : new Set(),
      sampler,
      now,
      startAt: nextStart,
    });
    if (isActive) {
      nextStart = Math.max(nextStart, eta.finishAt);
      if (j.kind === 'build' && j.segment) coming.add(segmentDir(dir, j.project, j.segment));
    }
    etas.set(j.id, eta);
  }
  sampler.retain(new Set(jobs.filter((j) => j.status === 'running').map((j) => j.id)));

  // 進行中、排隊中的全部給；結束的給最近 50 筆（目前專案的另外保證給到 50 筆）
  const newest = jobs.reverse();
  const keep = new Set<string>();
  let others = 0;
  let mine = 0;
  for (const j of newest) {
    if (j.status === 'queued' || j.status === 'running') keep.add(j.id);
    else if (j.project === current ? mine++ < 50 : others++ < 20) keep.add(j.id);
  }
  const views: JobView[] = newest
    .filter((j) => keep.has(j.id))
    .map((j) => ({ ...j, ...describeJob(runner, j, meta), log: logs.get(j.id) ?? null, eta: etas.get(j.id)! }));
  return { projects, current, project, jobs: views };
}

function send(res: ServerResponse, status: number, body: unknown): void {
  res.statusCode = status;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Cache-Control', 'no-store');
  res.end(JSON.stringify(body));
}

function mtimeIso(file: string): string | null {
  try {
    return statSync(file).mtime.toISOString();
  } catch {
    return null;
  }
}

function readBody(req: IncomingMessage, limit = 65536): Promise<Record<string, unknown>> {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks: Buffer[] = [];
    req.on('data', (c: Buffer) => {
      size += c.length;
      if (size > limit) {
        reject(bad('內容太大'));
        req.destroy();
        return;
      }
      chunks.push(c);
    });
    req.on('end', () => {
      try {
        const v = chunks.length ? (JSON.parse(Buffer.concat(chunks).toString('utf8')) as unknown) : {};
        resolve(v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : {});
      } catch {
        reject(bad('不是 JSON'));
      }
    });
    req.on('error', reject);
  });
}

function needProject(runner: JobRunner, name: unknown): string {
  if (!projectExists(runner.projectsDir, name)) throw bad(`沒有這個專案：${String(name)}`);
  return name;
}

function needSegment(runner: JobRunner, project: string, folder: unknown): SegmentInfo {
  if (!safeFolder(folder) || !existsSync(segmentDir(runner.projectsDir, project, folder))) throw bad(`專案「${project}」沒有這一段：${String(folder)}`);
  return readSegment(runner.projectsDir, project, folder);
}

/**
 * 檢查要排的工作，回傳給 runner.enqueue 的內容；有問題丟 HttpError（訊息給使用者看）。
 * replacing：「刪掉重做」先檢查、還沒刪，成品已經存在不算錯。
 */
export function jobSpec(runner: JobRunner, body: Record<string, unknown>, replacing = false): JobSpec {
  const kind = body.kind;
  if (kind === 'import') {
    if (typeof body.zip !== 'string') throw bad('要給 zip 的路徑');
    let info;
    try {
      info = inspectZip(runner.projectsDir, body.zip.trim());
    } catch (e) {
      throw bad((e as Error).message);
    }
    const want = new Set(Array.isArray(body.overwrite) ? body.overwrite.filter((x): x is string => typeof x === 'string') : []);
    return { kind, project: info.project, import: { ...info, overwrite: info.conflicts.filter((c) => want.has(c)) } };
  }
  const project = needProject(runner, body.project);
  if (kind === 'build' || kind === 'preview') {
    const seg = needSegment(runner, project, body.segment);
    if (!seg.valid) throw bad(`「${seg.name}」沒有 raw/frames.csv：錄影沒有正常結束，不能生成`);
    const out = kind === 'build' ? seg.model : seg.preview;
    if (out.exists && !replacing) throw bad(`「${seg.name}」已經有${kind === 'build' ? '正式模型' : '預覽'}了；要重做請按「刪掉重做」`);
    return { kind, project, segment: seg.folder };
  }
  if (kind === 'merge') {
    const name = body.name;
    if (typeof name !== 'string' || !validName(name)) throw bad(`場景名${NAME_RULE}`);
    const segments = body.segments;
    if (!Array.isArray(segments) || segments.length < 2) throw bad('合併至少要選兩段');
    if (new Set(segments).size !== segments.length) throw bad('同一段不能選兩次');
    for (const s of segments) {
      const seg = needSegment(runner, project, s);
      if (!seg.mergeable) throw bad(`「${seg.name}」還沒有正式模型（模型/scene.json 與 map.db），不能合併`);
    }
    if (!replacing && existsSync(path.join(runner.projectsDir, project, '場景', name, '模型', 'scene.json'))) {
      throw bad(`已經有場景「${name}」；換個名字，或在場景清單按「刪掉重做」`);
    }
    return { kind, project, name, segments: segments as string[] };
  }
  if (kind === 'tour') {
    const name = body.name;
    if (!safeFolder(name)) throw bad('遊戲版名不對');
    const game = path.join(runner.projectsDir, project, '遊戲版', name);
    if (!existsSync(path.join(game, '模型', 'scene.json')) || !existsSync(path.join(game, 'instances.fit.json'))) throw bad(`遊戲版「${name}」還沒建好，不能做導覽影片`);
    return { kind, project, name };
  }
  if (kind === 'gamebuild' || kind === 'ai' || kind === 'roblox') {
    const name = body.name;
    if (!safeFolder(name)) throw bad('遊戲版名不對');
    const game = path.join(runner.projectsDir, project, '遊戲版', name);
    if (kind === 'roblox') {
      if (!existsSync(path.join(game, '模型', 'scene.glb'))) throw bad(`遊戲版「${name}」還沒建好，不能輸出 Roblox 檔`);
      return { kind, project, name };
    }
    const mode: unknown = body.mode ?? 'new';
    if (kind === 'ai') {
      if (mode !== 'new' && mode !== 'notes') throw bad('mode 只能是 new 或 notes');
      if (!aiTemplate(readSettings(runner.root).ai)) throw bad('先在設定選一個 AI');
    }
    if ((kind === 'gamebuild' || mode === 'notes') && !existsSync(path.join(game, 'instances.json'))) throw bad(`遊戲版「${name}」還沒有 instances.json`);
    let source: string;
    try {
      source = resolveSource(runner.projectsDir, project, name);
    } catch (e) {
      throw bad((e as Error).message);
    }
    return kind === 'ai' ? { kind, project, name, mode: mode as 'new' | 'notes', source } : { kind, project, name, source };
  }
  if (kind === 'pack') {
    const mode = body.mode;
    if (mode !== 'models' && mode !== 'results' && mode !== 'all' && mode !== 'remote') throw bad('打包方式不對');
    return { kind, project, pack: { mode, out: runner.packOut(project, mode), bytes: packSizes(runner.root, runner.projectsDir, project)[mode] } };
  }
  throw bad('不認得的工作種類');
}

function enqueue(runner: JobRunner, spec: JobSpec): Job {
  try {
    return runner.enqueue(spec);
  } catch (e) {
    throw new HttpError(409, (e as Error).message);
  }
}

const isActive = (j: Job) => j.status === 'queued' || j.status === 'running';

/** 場景裡各段對應的空間遊戲版（模型已建好）合成一份清單，寫好再排 gamebuild。 */
function gameMerge(runner: JobRunner, body: Record<string, unknown>): Job {
  const project = needProject(runner, body.project);
  const scene = body.scene;
  if (!safeFolder(scene)) throw bad('場景名不對');
  const sceneDir = path.join(runner.projectsDir, project, '場景', scene);
  const rec = readJson(path.join(sceneDir, '場景.json'));
  if (!existsSync(path.join(sceneDir, '模型', 'scene.json')) || !rec || !Array.isArray(rec.segments)) throw bad(`場景「${scene}」還沒接好，不能合成遊戲版`);
  const gameDir = path.join(runner.projectsDir, project, '遊戲版', scene);
  if (existsSync(path.join(gameDir, 'instances.json'))) throw new HttpError(409, `已經有遊戲版「${scene}」`);
  const games = listGameVersions(runner.projectsDir, project).filter((g) => g.model.exists && g.modules.length === 0);
  const modules: { name: string; segment: string; spec: string }[] = [];
  const missing: string[] = [];
  for (const seg of rec.segments) {
    if (!safeFolder(seg)) throw bad('場景的段名不對');
    const g = games.find((x) => x.source === `段/${seg}`);
    if (!g) {
      const label = seg.replace(/^\d+-\d+_/, '').replace(/-\d+$/, '') || seg;
      if (!missing.includes(label)) missing.push(label);
      continue;
    }
    const fit = existsSync(path.join(runner.projectsDir, project, '遊戲版', g.name, 'instances.fit.json'));
    modules.push({ name: g.name, segment: seg, spec: `../${g.name}/${fit ? 'instances.fit.json' : 'instances.json'}` });
  }
  if (missing.length) throw bad(`還沒重建好：${missing.join('、')}。先在空間頁按 AI 重建`);
  mkdirSync(gameDir, { recursive: true });
  const file = path.join(gameDir, 'instances.json');
  writeFileSync(`${file}.tmp`, `${JSON.stringify({ name: scene, modules, types: {}, items: [] }, null, 2)}\n`);
  renameSync(`${file}.tmp`, file);
  try {
    return enqueue(runner, jobSpec(runner, { kind: 'gamebuild', project, name: scene }));
  } catch (e) {
    rmSync(file, { force: true }); // 排不進去就當沒做過，不然下次按會卡在「已經有遊戲版」
    throw e;
  }
}

/** 「刪掉重做」：先確定能排（沒有同一個成品的工作在跑），刪掉那一段的 預覽/、模型/ 或那個場景的 模型/，再排一次。 */
function rebuild(runner: JobRunner, body: Record<string, unknown>): Job {
  const project = needProject(runner, body.project);
  let spec: JobSpec;
  if (body.scene !== undefined) {
    const name = body.scene;
    if (typeof name !== 'string' || !validName(name)) throw bad('場景名不對');
    const rec = readJson(path.join(runner.projectsDir, project, '場景', name, '場景.json'));
    if (!rec || !Array.isArray(rec.segments)) throw bad(`場景「${name}」沒有 場景.json（不知道用了哪幾段），不能重做`);
    spec = jobSpec(runner, { kind: 'merge', project, name, segments: rec.segments }, true);
  } else {
    if (body.kind !== 'build' && body.kind !== 'preview') throw bad('要重做的是預覽還是模型？');
    spec = jobSpec(runner, { kind: body.kind, project, segment: body.segment }, true);
  }
  const key = outputKey(spec);
  if (runner.list().some((j) => isActive(j) && outputKey(j) === key)) throw new HttpError(409, `${key} 已經有工作在排隊或進行中`);
  rmSync(path.join(runner.projectsDir, key), { recursive: true, force: true });
  return enqueue(runner, spec);
}

export function apiHandler(opts: ApiOptions) {
  const { runner } = opts;
  const launch = opts.launch ?? openInTerminal;
  const reveal = opts.reveal ?? revealInFinder;
  const recorder = new RecordApi({
    root: runner.root,
    projectsDir: runner.projectsDir,
    fakeCamera: opts.fakeCamera ?? (process.env.SCAN_FAKE_CAMERA || undefined),
    exec: opts.exec,
    onRecorded: (project, segments) => {
      // 錄完自動量尺寸：新出現的段排正式模型（已經有模型、已經在排的跳過）
      for (const segment of segments) {
        try {
          enqueue(runner, jobSpec(runner, { kind: 'build', project, segment }));
        } catch {
          // 重複、已有模型：不用管
        }
      }
    },
  });
  const watcher = new AiWatcher(runner, { quietMs: opts.watchQuietMs, enqueue: (spec) => void enqueue(runner, jobSpec(runner, { ...spec })) });
  return async (req: IncomingMessage, res: ServerResponse): Promise<void> => {
    const url = (req.url ?? '/').split('?')[0];
    const method = req.method ?? 'GET';
    try {
      if (method === 'GET' && url === '/state') return send(res, 200, collectState(runner, Date.now(), (p, n) => watcher.isOn(p, n)));
      if (method === 'GET' && url === '/settings') return send(res, 200, { ...readSettings(runner.root), presets: PRESET_COMMANDS });
      if (method === 'GET' && url === '/setup') {
        return send(res, 200, runChecks({ root: runner.root, projectsDir: runner.projectsDir, ai: readSettings(runner.root).ai }));
      }
      if (method === 'GET' && (url === '/ai/runs' || url === '/ai/prompt' || url === '/file')) {
        const q = new URL(req.url ?? '/', 'http://x').searchParams;
        const project = needProject(runner, q.get('project'));
        try {
          if (url === '/file') {
            const { file, type } = projectFile(runner.projectsDir, project, q.get('p') ?? '');
            res.statusCode = 200;
            res.setHeader('Content-Type', type);
            res.setHeader('Cache-Control', 'no-store');
            return void createReadStream(file).on('error', () => res.end()).pipe(res);
          }
          const name = q.get('name');
          if (!safeFolder(name)) throw bad('遊戲版名不對');
          if (url === '/ai/runs') return send(res, 200, listRuns(runner.projectsDir, project, name));
          const mode = q.get('mode') ?? 'new';
          if (mode !== 'new' && mode !== 'notes') throw bad('mode 只能是 new 或 notes');
          return send(res, 200, { text: promptText(runner.root, runner.projectsDir, project, name, mode) });
        } catch (e) {
          if (e instanceof AiError) throw new HttpError(url === '/file' ? 404 : 400, e.message);
          throw e;
        }
      }
      if (method === 'GET' && url === '/record/status') return send(res, 200, recorder.getStatus());
      if (method === 'GET' && url === '/doctor') return send(res, 200, recorder.getDoctor());
      if (method === 'GET' && url === '/record/preview.jpg') {
        const f = recorder.previewFile();
        if (!f) return send(res, 404, { error: '還沒有預覽' });
        res.statusCode = 200;
        res.setHeader('Content-Type', 'image/jpeg');
        res.setHeader('Cache-Control', 'no-store');
        return void createReadStream(f).on('error', () => res.end()).pipe(res);
      }
      if (method === 'GET' && url === '/imports') return send(res, 200, importCandidates(runner.exportsDir, opts.downloadsDir));

      if (method === 'GET' && url === '/draw') {
        const q = new URL(req.url ?? '/', 'http://x').searchParams;
        try {
          const dir = gameDir(runner.projectsDir, q.get('project'), q.get('game'));
          return send(res, 200, loadDrawing(dir, q.get('game')!));
        } catch (e) {
          throw bad((e as Error).message);
        }
      }

      let m = url.match(/^\/projects\/([^/]+)\/size$/);
      if (m && method === 'GET') {
        const project = needProject(runner, decodeURIComponent(m[1]));
        return send(res, 200, packSizes(runner.root, runner.projectsDir, project));
      }

      if (method === 'POST') {
        if (url === '/projects') {
          const body = await readBody(req);
          const name = typeof body.name === 'string' ? body.name.trim() : '';
          try {
            createProject(runner.projectsDir, name, typeof body.note === 'string' ? body.note.trim() : '');
          } catch (e) {
            throw bad((e as Error).message);
          }
          writeCurrent(runner.projectsDir, name);
          return send(res, 201, { name });
        }
        if (url === '/current') {
          const name = needProject(runner, (await readBody(req)).name);
          writeCurrent(runner.projectsDir, name);
          return send(res, 200, { name });
        }
        if (url === '/jobs') return send(res, 201, enqueue(runner, jobSpec(runner, await readBody(req))));
        if (url === '/game-merge') return send(res, 201, gameMerge(runner, await readBody(req)));
        if (url === '/rebuild') return send(res, 201, rebuild(runner, await readBody(req)));
        if (url === '/build-all') {
          const project = needProject(runner, (await readBody(req)).project);
          const busy = new Set(runner.list().filter(isActive).map(outputKey));
          const queued: Job[] = [];
          for (const s of listSegments(runner.projectsDir, project)) {
            const spec: JobSpec = { kind: 'build', project, segment: s.folder };
            if (!s.valid || s.model.exists || busy.has(outputKey(spec))) continue;
            queued.push(enqueue(runner, spec));
          }
          return send(res, 201, { queued: queued.length });
        }
        if (url === '/draw') {
          const body = await readBody(req, 4 << 20);
          try {
            saveDrawing(runner.projectsDir, body.project, body.game, body.drawing);
          } catch (e) {
            throw bad((e as Error).message);
          }
          return send(res, 200, { ok: true });
        }
        if (url === '/thumb') {
          const body = await readBody(req, 4 << 20);
          try {
            saveThumb(runner.projectsDir, body.project, body.game, body.image);
          } catch (e) {
            throw bad((e as Error).message);
          }
          return send(res, 200, { ok: true });
        }
        if (url === '/notes' || url === '/notes/update') {
          const body = await readBody(req, 8 << 20); // 截圖
          try {
            const dir = notesDir(runner.projectsDir, body.project, body.game);
            return send(res, url === '/notes' ? 201 : 200, url === '/notes' ? addNote(dir, body) : { note: updateNote(dir, body) });
          } catch (e) {
            throw bad((e as Error).message);
          }
        }
        if (url === '/settings') {
          try {
            const s = parseSettings(await readBody(req));
            writeSettings(runner.root, s);
            return send(res, 200, { ...s, presets: PRESET_COMMANDS });
          } catch (e) {
            throw e instanceof HttpError ? e : bad((e as Error).message);
          }
        }
        if (url === '/ai/watch') {
          const body = await readBody(req);
          const project = needProject(runner, body.project);
          if (!safeFolder(body.name)) throw bad('遊戲版名不對');
          if (typeof body.on !== 'boolean') throw bad('on 要是 true 或 false');
          watcher.set(project, body.name, body.on);
          return send(res, 200, { watching: watcher.isOn(project, body.name) });
        }
        if (url === '/imports/inspect') {
          const body = await readBody(req);
          if (typeof body.zip !== 'string') throw bad('要給 zip 的路徑');
          try {
            return send(res, 200, inspectZip(runner.projectsDir, body.zip.trim()));
          } catch (e) {
            throw bad((e as Error).message);
          }
        }
      }

      m = url.match(/^\/jobs\/([\w-]+)\/(cancel|redo|log|reveal)$/);
      if (m) {
        const [, id, action] = m;
        if (action === 'log' && method === 'GET') {
          const job = runner.get(id);
          const text = job ? runner.readLog(job) : null;
          if (text === null) return send(res, 404, { error: '還沒有 log' });
          res.setHeader('Content-Type', 'text/plain; charset=utf-8');
          res.setHeader('Cache-Control', 'no-store');
          // \r 是同一行的進度更新，換成換行瀏覽器才看得到；顏色碼拿掉
          res.end(text.replace(/\x1b\[[0-9;?]*[A-Za-z]/g, '').replace(/\r\n?/g, '\n'));
          return;
        }
        if (method !== 'POST' || action === 'log') return send(res, 405, { error: '方法不對' });
        if (action === 'reveal') {
          const job = runner.get(id);
          if (!job?.pack || !existsSync(job.pack.out)) return send(res, 404, { error: '找不到打包好的檔案' });
          await reveal(job.pack.out);
          return send(res, 200, { ok: true });
        }
        try {
          return send(res, 200, action === 'cancel' ? runner.cancel(id) : runner.redo(id));
        } catch (e) {
          throw new HttpError(409, (e as Error).message);
        }
      }

      if (method === 'POST' && url === '/record/start') {
        const body = await readBody(req);
        const name = typeof body.name === 'string' ? body.name.trim() : '';
        if (!validName(name)) throw bad(`段名${NAME_RULE}`);
        const current = readCurrent(runner.projectsDir);
        if (!current) throw bad('還沒有選專案：先在上面建立或選擇專案，再開始錄影');
        await recorder.start(current, name);
        return send(res, 200, { ok: true });
      }
      if (method === 'POST' && url === '/record/control') {
        recorder.control((await readBody(req)).cmd);
        return send(res, 200, { ok: true });
      }
      if (method === 'POST' && url === '/doctor') {
        await recorder.startDoctor();
        return send(res, 200, { ok: true });
      }

      m = url.match(/^\/launch\/(\w+)$/);
      if (m && method === 'POST') {
        const file = LAUNCHABLE[m[1]];
        if (!file) return send(res, 404, { error: '沒有這個' });
        if (m[1] === 'record' && !readCurrent(runner.projectsDir)) throw bad('還沒有選專案：先在上面建立或選擇專案，再開始錄影');
        await launch(path.join(runner.root, file));
        return send(res, 200, { ok: true });
      }

      return send(res, 404, { error: 'not found' });
    } catch (e) {
      return send(res, e instanceof HttpError || e instanceof RecordError ? e.status : 500, { error: (e as Error).message });
    }
  };
}
