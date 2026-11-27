import { createHash } from 'node:crypto';
import { type FSWatcher, existsSync, mkdirSync, readdirSync, realpathSync, statSync, watch } from 'node:fs';
import path from 'node:path';
import type { JobRunner, JobSpec } from './jobs.ts';
import { outputKey } from './jobs.ts';
import { dirs, listGameVersions, listSegments, readJson, safeFolder } from './projects.ts';

// AI 重建的後端輔助：掃描來源怎麼決定、每輪的 summary、給聊天 AI 貼的說明、安靜幾秒就重建的盯檔、讀專案裡的檔案。
// 一輪的產物在 遊戲版/<名>/.ai/<YYYYMMDD-HHMMSS>/（scan game ai 寫，格式見 scan/src/scan/game/ai.py）。

export class AiError extends Error {}

/** 遊戲版要用哪個掃描當參考（相對專案資料夾：場景/<名> 或 段/<資料夾>）；找不到丟 AiError */
export function resolveSource(projectsDir: string, project: string, name: string): string {
  const proj = path.join(projectsDir, project);
  const game = path.join(proj, '遊戲版', name);
  const spec = readJson(path.join(game, 'instances.json'));
  if (spec && Array.isArray(spec.modules)) {
    if (!existsSync(path.join(proj, '場景', name))) throw new AiError(`遊戲版「${name}」是合併的，但沒有場景「${name}」`);
    return `場景/${name}`;
  }
  // 已經建過的遊戲版：沿用它參考的掃描
  const known = listGameVersions(projectsDir, project).find((g) => g.name === name)?.source;
  if (known && existsSync(path.join(proj, known))) return known;
  // 新空間：同名的段（段名 = 空間名，或「空間名-01」這種編號），取有正式模型的最新一段
  const own = new RegExp(`^${name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}([-_]\\d+)?$`);
  const hits = listSegments(projectsDir, project).filter((s) => own.test(s.name) && s.model.exists);
  if (!hits.length) throw new AiError(`找不到空間「${name}」的掃描：要有名字是「${name}」、而且做好正式模型的段`);
  return `段/${hits.map((s) => s.folder).sort().pop()}`;
}

/** 空間代號：同 scan/src/scan/game/ai.py 的 prefix_of（小寫英數；全是中文就用名字雜湊前 4 碼） */
export function prefixOf(name: string): string {
  return name.toLowerCase().replace(/[^a-z0-9]/g, '').slice(0, 12) || `s${createHash('md5').update(name).digest('hex').slice(0, 4)}`;
}

export interface AiRun {
  /** 資料夾名（時間） */
  id: string;
  /** 相對專案資料夾；GET /api/file 的 p 從這裡接檔名 */
  dir: string;
  /** 還沒寫 summary.json（進行中、或中途被砍） */
  incomplete: boolean;
  mode: string | null;
  started: string | null;
  finished: string | null;
  ok: boolean | null;
  tasks: unknown[];
  build_ok: boolean | null;
  items: number | null;
  compare: string | null;
  error: string | null;
}

/** 每輪的 summary，新到舊 */
export function listRuns(projectsDir: string, project: string, name: string): AiRun[] {
  const root = path.join(projectsDir, project, '遊戲版', name, '.ai');
  return dirs(root)
    .sort()
    .reverse()
    .map((id) => {
      const s = readJson(path.join(root, id, 'summary.json'));
      const str = (v: unknown) => (typeof v === 'string' ? v : null);
      return {
        id,
        dir: path.posix.join('遊戲版', name, '.ai', id),
        incomplete: !s,
        mode: str(s?.mode),
        started: str(s?.started),
        finished: str(s?.finished),
        ok: typeof s?.ok === 'boolean' ? s.ok : null,
        tasks: Array.isArray(s?.tasks) ? s.tasks : [],
        build_ok: typeof s?.build_ok === 'boolean' ? s.build_ok : null,
        items: typeof s?.items === 'number' ? s.items : null,
        compare: str(s?.compare),
        error: str(s?.error),
      };
    });
}

/** 遊戲版列表用：回報的 open／fixed 件數、最近一輪 AI */
export function gameAiInfo(projectsDir: string, project: string, name: string): { notes: { open: number; fixed: number }; ai: { lastRun: string | null; ok: boolean | null } } {
  const game = path.join(projectsDir, project, '遊戲版', name);
  const list = readJson(path.join(game, '回報', 'notes.json'))?.notes;
  const status = (Array.isArray(list) ? list : []).map((n) => (n as { status?: unknown } | null)?.status);
  const last = listRuns(projectsDir, project, name).find((r) => !r.incomplete);
  return {
    notes: { open: status.filter((s) => s === 'open').length, fixed: status.filter((s) => s === 'fixed').length },
    ai: { lastRun: last ? (last.finished ?? last.started ?? last.id) : null, ok: last?.ok ?? null },
  };
}

const MIME: Record<string, string> = {
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.png': 'image/png',
  '.md': 'text/plain; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.log': 'text/plain; charset=utf-8',
};

/** 專案裡的檔（相對專案資料夾）：副檔名白名單，擋掉 ..、絕對路徑、捷徑跳出專案；不合格丟 AiError */
export function projectFile(projectsDir: string, project: string, rel: string): { file: string; type: string } {
  const type = MIME[path.extname(rel).toLowerCase()];
  if (!rel || path.isAbsolute(rel) || rel.includes('\0') || rel.split(/[\\/]/).includes('..')) throw new AiError('路徑不對');
  if (!type) throw new AiError('只給 jpg、png、md、json、log');
  const base = realpathSync(path.join(projectsDir, project));
  const file = path.join(base, rel);
  let real: string;
  try {
    real = realpathSync(file);
  } catch {
    throw new AiError('找不到檔案');
  }
  if (!real.startsWith(base + path.sep) || !statSync(real).isFile()) throw new AiError('找不到檔案');
  return { file: real, type };
}

/** 給「沒有命令列 agent」的人貼進聊天 AI 的完整說明（一段話） */
export function promptText(root: string, projectsDir: string, project: string, name: string, mode: 'new' | 'notes'): string {
  const source = resolveSource(projectsDir, project, name);
  const proj = path.join(projectsDir, project);
  const sp = path.join(proj, '遊戲版', name);
  const work = path.join(sp, '.ai', 'manual');
  const seg = path.join(proj, source);
  const props = path.join(proj, '家具');
  const brief = mode === 'new' ? `新空間「${name}」：${sp}/instances.json 還不存在，從掃描重建` : `處理回報：使用者在遊戲版「${name}」插了旗，用 notes.py 列出來處理`;
  return (
    `你是 Blockyard 的 AI 重建助手，要在這台電腦的資料夾裡改檔案（會跑 shell 指令、看得到圖片）。` +
    `先讀 ${root}/agent/共用.md，再讀 ${root}/agent/規劃.md 照做（你是 plan 角色）：` +
    `repo=${root}，seg=${seg}，sp=${sp}，props=${props}，prefix=${prefixOf(name)}，brief=${brief}，` +
    `規劃的 report 與 tasks.json 都寫在 ${work}/（先建資料夾）。` +
    `規劃做完後，你自己依序把 tasks.json 的每一份做完：role 是 props 就讀 ${root}/agent/家具.md、walls 就讀 ${root}/agent/牆線.md，` +
    `用該份的 code 當你的代號、同一組 repo／seg／sp／props／prefix，report 寫到 ${work}/<code>.md；` +
    `一份做完再做下一份，不要 git commit，不要跑不會結束的指令。` +
    `全部做完後回報每份做了什麼；Blockyard 會盯著 ${sp}/instances.json、${sp}/parts/、${props}/，檔案一變就自動重建模型。`
  );
}

export interface WatcherOptions {
  /** 檔案安靜多久才重建（毫秒，預設 15 秒） */
  quietMs?: number;
  /** 測試換掉：排工作 */
  enqueue: (spec: JobSpec) => void;
}

/** 盯著空間資料夾：instances.json、parts/、專案的 家具/ 有變動，安靜 quietMs 後排一次 gamebuild（佇列裡已有同一個建置就不重複）。狀態只放記憶體。 */
export class AiWatcher {
  private readonly quietMs: number;
  private readonly entries = new Map<string, { watchers: FSWatcher[]; timer: NodeJS.Timeout | null }>();

  constructor(
    private readonly runner: JobRunner,
    private readonly opts: WatcherOptions,
  ) {
    this.quietMs = opts.quietMs ?? 15_000;
  }

  private static key = (project: string, name: string) => `${project}/${name}`;

  isOn(project: string, name: string): boolean {
    return this.entries.has(AiWatcher.key(project, name));
  }

  set(project: string, name: string, on: boolean): void {
    const k = AiWatcher.key(project, name);
    const cur = this.entries.get(k);
    if (!on) {
      if (cur?.timer) clearTimeout(cur.timer);
      for (const w of cur?.watchers ?? []) w.close();
      this.entries.delete(k);
      return;
    }
    if (cur) return;
    const sp = path.join(this.runner.projectsDir, project, '遊戲版', name);
    const props = path.join(this.runner.projectsDir, project, '家具');
    mkdirSync(sp, { recursive: true });
    mkdirSync(props, { recursive: true });
    const entry = { watchers: [] as FSWatcher[], timer: null as NodeJS.Timeout | null };
    const bump = () => {
      if (entry.timer) clearTimeout(entry.timer);
      entry.timer = setTimeout(() => this.fire(project, name), this.quietMs);
    };
    // 空間資料夾只看 instances.json 與 parts/（建模會寫 instances.fit.json、模型/，那些不算）
    const mine = (f: string | null) => f === 'instances.json' || (f !== null && (f === 'parts' || f.startsWith(`parts${path.sep}`)));
    entry.watchers.push(watch(sp, { recursive: true }, (_e, f) => mine(f ? String(f) : null) && bump()));
    entry.watchers.push(watch(props, { recursive: true }, () => bump()));
    for (const w of entry.watchers) w.on('error', () => undefined);
    this.entries.set(k, entry);
  }

  private fire(project: string, name: string): void {
    const e = this.entries.get(AiWatcher.key(project, name));
    if (e) e.timer = null;
    const spec: JobSpec = { kind: 'gamebuild', project, name };
    const key = outputKey(spec);
    if (this.runner.list().some((j) => (j.status === 'queued' || j.status === 'running') && outputKey(j) === key)) return;
    try {
      this.opts.enqueue(spec);
    } catch {
      // 還沒有 instances.json、找不到掃描：下次檔案變了再試
    }
  }

  closeAll(): void {
    for (const k of [...this.entries.keys()]) {
      const [project, ...rest] = k.split('/');
      this.set(project, rest.join('/'), false);
    }
  }
}

