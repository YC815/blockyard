import { execFileSync, spawn } from 'node:child_process';
import { appendFileSync, closeSync, existsSync, mkdirSync, openSync, readdirSync, readFileSync, realpathSync, rmSync, statSync } from 'node:fs';
import path from 'node:path';
import { type ImportInfo, type PackMode, packExcludes, stageRemote, writeJson } from './projects.ts';
import { aiTemplate, readSettings } from './settings.ts';

export { validName } from './projects.ts';

// 管理頁的背景工作：生成（scripts/build-raw.sh）、快速預覽（build-raw.sh --preview）、合併（scripts/merge-scenes.sh）、
// 打包（viewer/scripts/pack.sh）、匯入（viewer/scripts/import.sh）遊戲版導覽影片（scripts/game-tour.sh）、建遊戲版（scripts/game-build.sh）、AI 重建（scripts/game-ai.sh）與 Roblox 輸出（scripts/game-roblox.sh）。
// 狀態全部放在檔案裡（<專案>/工作紀錄/<id>.json、<id>.log、<id>.exit；匯入的放 data/projects/.工作紀錄/，因為專案可能還不存在），
// 伺服器關掉、Vite 重啟都不會錯亂：
// - 腳本用 detached 跑在自己的 session，輸出直接寫進 log 檔，dev server 關掉（或終端機視窗關掉）工作照跑。
// - 外面包一層 bash，腳本結束時把結束碼寫進 <id>.exit；伺服器回來看 .exit 就知道結果。
// - 沒有 .exit、行程也不在了 = 中斷（當機、重開機、被砍）。
// 佇列是全域的，同一時間只跑一個（很吃 CPU 與記憶體，打包、匯入也不能跟生成同時動同一個專案）；排隊中的要等管理頁開著才會開始。

export type JobKind = 'build' | 'preview' | 'merge' | 'pack' | 'import' | 'tour' | 'gamebuild' | 'ai' | 'roblox';
export type JobStatus = 'queued' | 'running' | 'done' | 'failed' | 'interrupted' | 'canceled';

export interface ImportPlan extends ImportInfo {
  /** 使用者選「用匯入的覆蓋」的衝突；其他衝突保留本地 */
  overwrite: string[];
}

export interface Job {
  id: string;
  kind: JobKind;
  /** data/projects/ 底下的專案名（匯入：要匯入成的專案） */
  project: string;
  /** build／preview：段/ 底下的資料夾名 */
  segment?: string;
  /** merge：新場景名（場景/<name>/）；tour：遊戲版名（遊戲版/<name>/）；gamebuild／ai／roblox：遊戲版名 */
  name?: string;
  /** gamebuild／ai：參考的掃描（相對專案：段/<資料夾> 或 場景/<名>）；舊的 gamebuild 沒有，用 場景/<name> */
  source?: string;
  /** ai：new＝新空間、notes＝處理回報 */
  mode?: 'new' | 'notes';
  /** merge：段資料夾名，第一個是座標原點 */
  segments?: string[];
  /** pack：模式、輸出的 zip（絕對路徑）、排入時估的大小（位元組） */
  pack?: { mode: PackMode; out: string; bytes: number };
  /** import：排入時看過的 zip 內容與要搬的東西 */
  import?: ImportPlan;
  status: JobStatus;
  created: string;
  started?: string;
  finished?: string;
  exitCode?: number;
  pid?: number;
}

export interface LogInfo {
  /** 「總步驟 N」；還沒印出來（或舊 log 沒有）是 null */
  total: number | null;
  /** 目前（最後開始的）步驟編號與名稱 */
  step: number | null;
  stepName: string | null;
  /** 已經印出「-- i」的步驟數 */
  stepsDone: number;
  /**
   * 目前這一步的子進度：轉檔「300/2594」（label frames）、寫資料庫每幀一行 Receiving rate（Receiving）、
   * 重算軌跡「Processed 31/2594 frames」（Processed）、匯出「Processed camera 1/118」「Textured 120/3296」
   */
  sub: { label: string; n: number; of: number } | null;
  /** 來源行「（5187 幀，30 fps）」的錄影幀數；合併沒有 */
  frames: number | null;
  /** 開始過的步驟：secs 是「-- i 名稱：N 秒」的耗時（還沒結束是 null），clock 是開始的「08:37」 */
  steps: { n: number; name: string; clock: string | null; reused: boolean; secs: number | null }[];
  /** 「失敗：」那一行（去掉前綴） */
  failure: string | null;
  /** 輸出已經存在時，腳本印出的 rm -rf 路徑 */
  existing: string[] | null;
  /** 最後一行開頭是「完成。」 */
  done: boolean;
  /** 「警告：」開頭的行（去掉前綴、不重複）：工作照樣成功，但模型可能有缺，要人看 */
  warnings: string[];
  /** 關鍵幀數、軌跡和 IMU 重力的偏差、補了幾條重力連線這類資訊行 */
  notes: string[];
  /** log 尾端幾行（\r 也當換行、去掉終端機顏色碼） */
  tail: string[];
}

const ANSI = /\x1b\[[0-9;?]*[A-Za-z]/g;
// 開始或沿用：「== 1 轉檔（08:37 開始）」、「== 1 轉檔（沿用）」（前 3 步輸出已經存在，例如先跑過預覽）
const STEP_START = /^== (\d+) (.+?)（(?:(\d{1,2}:\d{2}) 開始|沿用)）\s*$/;
const STEP_END = /^-- (\d+) .*?：(?:(\d+) 秒)?/;
const SUB = /(Processed camera|Textured)\D*?(\d+)\s*\/\s*(\d+)/;
const SUB_PROCESSED = /^(?:\[[\d.]+\]\s*)?Processed (\d+)\/(\d+) (?:frames|nodes)/; // reprocess（重算軌跡、合併地圖）
const SUB_FRAMES = /^(\d+)\/(\d+)$/; // scan convert
const RECEIVING = /Receiving rate/; // rtabmap-dataRecorder 每寫一幀一行，總數看 CameraImages 的 images=N
const NOTE = /^(關鍵幀 \d+ 個|軌跡和 IMU 重力的偏差：|補了 \d+ 條重力連線)/;

/** 照 scripts/*.sh 的輸出合約讀 log：總步驟、== 開始、-- 結束、失敗：、完成。、輸出已經存在。 */
export function parseLog(text: string, tailLines = 12): LogInfo {
  const lines = text.replace(ANSI, '').split(/\r\n|\r|\n/);
  const info: LogInfo = {
    total: null,
    step: null,
    stepName: null,
    stepsDone: 0,
    sub: null,
    failure: null,
    existing: null,
    done: false,
    frames: null,
    steps: [],
    warnings: [],
    notes: [],
    tail: [],
  };
  let wantRm = false;
  let received = 0;
  let images = 0;
  for (const raw of lines) {
    const line = raw.trimEnd();
    let m: RegExpMatchArray | null;
    if ((m = line.match(/^總步驟 (\d+)/))) info.total = Number(m[1]);
    else if (info.frames === null && (m = line.match(/^來源 .*（(\d+) 幀/))) info.frames = Number(m[1]);
    else if ((m = line.match(STEP_START))) {
      info.step = Number(m[1]);
      info.stepName = m[2];
      info.sub = null; // 子進度只算目前這一步的
      received = images = 0;
      info.steps = info.steps.filter((s) => s.n !== info.step);
      info.steps.push({ n: info.step, name: m[2], clock: m[3] ?? null, reused: !m[3], secs: m[3] ? null : 0 });
    } else if ((m = line.match(STEP_END))) {
      const n = Number(m[1]);
      info.stepsDone = Math.max(info.stepsDone, n);
      const s = info.steps.find((x) => x.n === n);
      if (s && m[2] !== undefined) s.secs = Number(m[2]);
    } else if (RECEIVING.test(line)) {
      received++;
      if (images) info.sub = { label: 'Receiving', n: received, of: images };
    } else if ((m = line.match(SUB_PROCESSED))) info.sub = { label: 'Processed', n: Number(m[1]), of: Number(m[2]) };
    else if ((m = line.match(SUB_FRAMES))) info.sub = { label: 'frames', n: Number(m[1]), of: Number(m[2]) };
    else if (line.startsWith('失敗：')) info.failure = line.slice('失敗：'.length);
    else if (line.startsWith('警告：')) {
      const w = line.slice('警告：'.length);
      if (!info.warnings.includes(w)) info.warnings.push(w);
    } else if (NOTE.test(line)) info.notes.push(line);
    else if (line.includes('輸出已經存在，要重做先刪掉：')) wantRm = true;
    else if (wantRm && (m = line.match(/^\s*rm -rf (.*)$/))) {
      info.existing = [...m[1].matchAll(/'([^']*)'/g)].map((x) => x[1]);
      wantRm = false;
    } else if ((m = line.match(SUB))) info.sub = { label: m[1], n: Number(m[2]), of: Number(m[3]) };
    else if ((m = line.match(/CameraImages.*images=(\d+)/))) images = Number(m[1]);
  }
  const nonEmpty = lines.map((l) => l.trimEnd()).filter((l) => l !== '');
  info.done = nonEmpty.length > 0 && nonEmpty[nonEmpty.length - 1].startsWith('完成。');
  info.tail = nonEmpty.slice(-tailLines);
  return info;
}

/** 比對路徑用：上一層換成真實路徑（/var → /private/var 這種捷徑），最後一段不解析，本身是捷徑也不會被追過去。 */
function canonical(p: string): string {
  const abs = path.resolve(p);
  try {
    return path.join(realpathSync(path.dirname(abs)), path.basename(abs));
  } catch {
    return abs;
  }
}

export function stamp(d: Date, seconds = true): string {
  const p = (n: number) => String(n).padStart(2, '0');
  const s = `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}`;
  return seconds ? `${s}${p(d.getSeconds())}` : s;
}

const active = (j: Job) => j.status === 'queued' || j.status === 'running';

/** 工作做出來的東西：同一個 key 同時只能有一個工作在排或在跑 */
export function outputKey(j: Pick<Job, 'kind' | 'project' | 'segment' | 'name'>): string {
  switch (j.kind) {
    case 'build':
      return `${j.project}/段/${j.segment}/模型`;
    case 'preview':
      return `${j.project}/段/${j.segment}/預覽`;
    case 'merge':
      return `${j.project}/場景/${j.name}/模型`;
    case 'tour':
      return `${j.project}/遊戲版/${j.name}/導覽`;
    case 'gamebuild':
    case 'ai': // AI 重建最後也會建模，跟 gamebuild 寫同一個 模型/，不能同時跑
      return `${j.project}/遊戲版/${j.name}/建置`;
    case 'roblox':
      return `${j.project}/遊戲版/${j.name}/roblox`;
    default:
      return `${j.kind}:${j.project}`;
  }
}

export interface RunnerOptions {
  /** repo 最上層：scripts/ 在這裡，腳本也在這裡執行 */
  root: string;
  /** 專案資料夾（預設 <root>/data/projects） */
  projectsDir?: string;
  /** 打包輸出（預設 <root>/data/exports） */
  exportsDir?: string;
  /** pack.sh、import.sh 所在（預設 <root>/viewer/scripts） */
  helperDir?: string;
  /** 前面加 caffeinate -i（Mac 沒人碰會睡著，匯出停在半路）；測試關掉 */
  caffeinate?: boolean;
  /** 排程檢查間隔 */
  pollMs?: number;
}

export type JobSpec = Omit<Job, 'id' | 'status' | 'created'>;

export class JobRunner {
  readonly root: string;
  readonly projectsDir: string;
  readonly exportsDir: string;
  readonly helperDir: string;
  private readonly caffeinate: boolean;
  private readonly pollMs: number;
  private timer: NodeJS.Timeout | null = null;
  private logCache = new Map<string, { size: number; mtimeMs: number; info: LogInfo }>();

  constructor(opts: RunnerOptions) {
    this.root = path.resolve(opts.root);
    this.projectsDir = path.resolve(opts.projectsDir ?? path.join(this.root, 'data', 'projects'));
    this.exportsDir = path.resolve(opts.exportsDir ?? path.join(this.root, 'data', 'exports'));
    this.helperDir = path.resolve(opts.helperDir ?? path.join(this.root, 'viewer', 'scripts'));
    this.caffeinate = opts.caffeinate ?? true;
    this.pollMs = opts.pollMs ?? 1000;
  }

  start(): void {
    if (this.timer) return;
    this.tick();
    this.timer = setInterval(() => this.tick(), this.pollMs);
  }

  stop(): void {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
  }

  /** 匯入的工作紀錄（專案可能還不存在） */
  get globalJobsDir(): string {
    return path.join(this.projectsDir, '.工作紀錄');
  }

  jobsDir(job: Pick<Job, 'kind' | 'project'>): string {
    return job.kind === 'import' ? this.globalJobsDir : path.join(this.projectsDir, job.project, '工作紀錄');
  }

  private file(job: Pick<Job, 'id' | 'kind' | 'project'>, ext: 'json' | 'log' | 'exit'): string {
    return path.join(this.jobsDir(job), `${job.id}.${ext}`);
  }

  private save(job: Job): void {
    mkdirSync(this.jobsDir(job), { recursive: true });
    writeJson(this.file(job, 'json'), job);
  }

  /** 全部專案的工作，舊的在前；順便把「進行中」的實際狀態對一遍。 */
  list(): Job[] {
    const folders = [this.globalJobsDir];
    try {
      for (const d of readdirSync(this.projectsDir, { withFileTypes: true })) {
        if (d.isDirectory() && !d.name.startsWith('.')) folders.push(path.join(this.projectsDir, d.name, '工作紀錄'));
      }
    } catch {
      return [];
    }
    const jobs: Job[] = [];
    for (const dir of folders) {
      let names: string[];
      try {
        names = readdirSync(dir);
      } catch {
        continue;
      }
      for (const f of names) {
        if (!f.endsWith('.json')) continue;
        try {
          const job = JSON.parse(readFileSync(path.join(dir, f), 'utf8')) as Job;
          if (path.resolve(this.jobsDir(job)) !== path.resolve(dir)) continue; // 不是這裡的（例如整包搬過來的紀錄被改過）
          jobs.push(this.refresh(job));
        } catch {
          // 壞掉的紀錄跳過，不要讓整個管理頁掛掉
        }
      }
    }
    return jobs.sort((a, b) => a.id.localeCompare(b.id));
  }

  get(id: string): Job | null {
    return this.list().find((j) => j.id === id) ?? null;
  }

  /** 行程還在、而且真的是這個工作（pid 可能被別的程式重用）：外層 bash 的參數裡有 job-<id>。 */
  private alive(job: Job): boolean {
    if (!job.pid) return false;
    try {
      process.kill(job.pid, 0);
    } catch (e) {
      if ((e as NodeJS.ErrnoException).code !== 'EPERM') return false;
    }
    try {
      return execFileSync('ps', ['-p', String(job.pid), '-o', 'command='], { encoding: 'utf8' }).includes(`job-${job.id}`);
    } catch {
      return false;
    }
  }

  /** 進行中的工作：有 .exit 就是結束了；沒有 .exit、行程也不在 = 中斷。先看行程再看 .exit，不會在兩者之間漏掉。 */
  private refresh(job: Job): Job {
    if (job.status !== 'running') return job;
    const alive = this.alive(job);
    const exitFile = this.file(job, 'exit');
    let code: number | null = null;
    try {
      const t = readFileSync(exitFile, 'utf8').trim();
      if (t !== '') code = Number(t);
    } catch {
      // 還沒結束
    }
    if (code !== null) {
      job.status = code === 0 ? 'done' : 'failed';
      job.exitCode = code;
      job.finished = statSync(exitFile).mtime.toISOString();
    } else if (!alive) {
      job.status = 'interrupted';
      job.finished = new Date().toISOString();
    } else {
      return job;
    }
    this.save(job);
    return job;
  }

  logInfo(job: Job): LogInfo | null {
    const file = this.file(job, 'log');
    let st;
    try {
      st = statSync(file);
    } catch {
      return null;
    }
    const hit = this.logCache.get(job.id);
    if (hit && hit.size === st.size && hit.mtimeMs === st.mtimeMs) return hit.info;
    const info = parseLog(readFileSync(file, 'utf8'));
    this.logCache.set(job.id, { size: st.size, mtimeMs: st.mtimeMs, info });
    return info;
  }

  readLog(job: Job): string | null {
    try {
      return readFileSync(this.file(job, 'log'), 'utf8');
    } catch {
      return null;
    }
  }

  /** 排一個新工作。檢查交給呼叫的人（api-middleware）；這裡只擋「做出同一個東西的工作已經在排或在跑」。 */
  enqueue(spec: JobSpec): Job {
    const jobs = this.list();
    const key = outputKey(spec);
    if (jobs.some((j) => active(j) && outputKey(j) === key)) {
      throw new Error(spec.kind === 'pack' || spec.kind === 'import' ? `專案「${spec.project}」已經有一個${spec.kind === 'pack' ? '打包' : '匯入'}在排隊或進行中` : `${key} 已經有工作在排隊或進行中`);
    }
    const ids = new Set(jobs.map((j) => j.id));
    let id = stamp(new Date());
    for (let i = 2; ids.has(id) || existsSync(this.file({ ...spec, id }, 'json')); i++) id = `${stamp(new Date())}-${i}`;
    const job: Job = { id, ...spec, status: 'queued', created: new Date().toISOString() };
    this.save(job);
    if (this.timer) this.tick(); // 沒 start() 的 runner 只看不跑（測試、只讀用途）
    return job;
  }

  /** 打包輸出的檔名：data/exports/<專案>-<YYYYMMDD-HHMM>.zip（給別台電腦算的加「-給別台」）；同一分鐘打兩次加 -2 */
  packOut(project: string, mode: PackMode, now = new Date()): string {
    const taken = new Set(this.list().flatMap((j) => (j.pack ? [j.pack.out] : [])));
    const base = `${project}${mode === 'remote' ? '-給別台' : ''}-${stamp(now, false)}`;
    let out = path.join(this.exportsDir, `${base}.zip`);
    for (let i = 2; taken.has(out) || existsSync(out); i++) out = path.join(this.exportsDir, `${base}-${i}.zip`);
    return out;
  }

  /** 排隊中：直接取消。進行中：砍掉整個行程群組（腳本、scan、RTAB-Map 工具）。 */
  cancel(id: string): Job {
    const job = this.get(id);
    if (!job) throw new Error('找不到這個工作');
    if (!active(job)) throw new Error('這個工作已經結束了');
    if (job.status === 'running' && job.pid) {
      try {
        process.kill(-job.pid, 'SIGTERM');
      } catch {
        // 剛好自己結束了
      }
      appendFileSync(this.file(job, 'log'), '\n（已在管理頁停止）\n');
    }
    job.status = 'canceled';
    job.finished = new Date().toISOString();
    this.save(job);
    if (this.timer) this.tick();
    return job;
  }

  /**
   * 「輸出已經存在」而失敗的工作：刪掉腳本印出的那些路徑，再排一次同樣的工作。
   * 只刪這個工作自己的輸出（那一段的 預覽/、模型/，或那個場景的 模型/），log 被亂改也刪不到別的東西。
   */
  redo(id: string): Job {
    const job = this.get(id);
    if (!job) throw new Error('找不到這個工作');
    const paths = job.status === 'failed' ? this.logInfo(job)?.existing : null;
    if (!paths?.length) throw new Error('這個工作不是因為輸出已經存在而失敗');
    const allowed = new Set(this.outputs(job).map(canonical));
    for (const p of paths) {
      const abs = path.resolve(this.root, p);
      if (!allowed.has(canonical(abs))) throw new Error(`不認得的路徑，不刪：${p}`);
    }
    for (const p of paths) rmSync(path.resolve(this.root, p), { recursive: true, force: true });
    return this.enqueue(this.specOf(job));
  }

  /** 再排一次同樣的工作要的內容 */
  specOf(job: Job): JobSpec {
    const { id: _id, status: _s, created: _c, started: _st, finished: _f, exitCode: _e, pid: _p, ...spec } = job;
    return spec;
  }

  /** 腳本「輸出已經存在」時可能叫你刪的路徑 */
  outputs(job: Pick<Job, 'kind' | 'project' | 'segment' | 'name'>): string[] {
    if (job.kind === 'build' || job.kind === 'preview' || job.kind === 'merge') return [path.join(this.projectsDir, outputKey(job))];
    return [];
  }

  /** 沒有進行中的工作就開始最早排隊的那個。 */
  tick(): void {
    let jobs: Job[];
    try {
      jobs = this.list();
    } catch {
      return;
    }
    if (jobs.some((j) => j.status === 'running')) return;
    const next = jobs.find((j) => j.status === 'queued');
    if (next) this.launch(next);
  }

  /** 在 root 底下就給相對路徑（跟文件裡的指令一樣：data/projects/…），不然給絕對路徑 */
  private arg(p: string): string {
    const rel = path.relative(this.root, p);
    return rel && !rel.startsWith('..') && !path.isAbsolute(rel) ? rel : p;
  }

  /** 要跑的指令（第一個是程式）；打包「給別台電腦算」會先擺好暫存資料夾 */
  private command(job: Job): string[] {
    const proj = path.join(this.projectsDir, job.project);
    switch (job.kind) {
      case 'build':
      case 'preview':
        return ['bash', 'scripts/build-raw.sh', ...(job.kind === 'preview' ? ['--preview'] : []), this.arg(path.join(proj, '段', job.segment!))];
      case 'merge':
        return ['bash', 'scripts/merge-scenes.sh', this.arg(proj), job.name!, ...(job.segments ?? [])];
      case 'tour':
        return ['bash', 'scripts/game-tour.sh', this.arg(proj), job.name!];
      case 'gamebuild':
        return ['bash', 'scripts/game-build.sh', this.arg(proj), job.name!, job.source ?? `場景/${job.name}`];
      case 'roblox':
        return ['bash', 'scripts/game-roblox.sh', this.arg(proj), job.name!];
      case 'ai': {
        const ai = readSettings(this.root).ai;
        const template = aiTemplate(ai);
        if (!template) throw new Error('先在設定選一個 AI');
        return ['bash', 'scripts/game-ai.sh', path.join(proj, '遊戲版', job.name!), path.join(proj, job.source!), job.mode ?? 'new', String(ai.parallel), template];
      }
      case 'pack': {
        const { mode, out } = job.pack!;
        const script = path.join(this.helperDir, 'pack.sh');
        if (mode !== 'remote') return ['bash', script, out, this.projectsDir, job.project, '', ...packExcludes(job.project, mode, job.id)];
        const staging = path.join(this.exportsDir, `.staging-${job.id}`);
        rmSync(staging, { recursive: true, force: true });
        const top = stageRemote(this.root, this.projectsDir, job.project, staging);
        return ['bash', script, out, staging, top, staging, '*.DS_Store'];
      }
      case 'import': {
        const plan = job.import!;
        const tmp = path.join(this.projectsDir, `.import-${job.id}`);
        const moves = plan.fresh
          ? []
          : [
              ...plan.adds.map((r) => `add:${r}`),
              ...plan.conflicts.map((r) => (plan.overwrite.includes(r) ? `overwrite:${r}` : `keep:${r}`)),
              ...plan.skips.map((r) => `keep:${r}`),
            ];
        return ['bash', path.join(this.helperDir, 'import.sh'), plan.zip, tmp, `${plan.prefix}${plan.project}`, proj, plan.fresh ? 'new' : 'merge', ...moves];
      }
    }
  }

  private launch(job: Job): void {
    mkdirSync(this.jobsDir(job), { recursive: true });
    const logFile = this.file(job, 'log');
    let args: string[];
    try {
      args = this.command(job);
    } catch (e) {
      appendFileSync(logFile, `失敗：準備不起來（${(e as Error).message}）\n`);
      job.status = 'failed';
      job.started = job.finished = new Date().toISOString();
      this.save(job);
      return;
    }
    // $0 = job-<id>：讓 alive() 認得出這個行程。結束碼先寫暫存檔再改名，讀的人不會讀到寫一半的檔。
    const wrapper = `${this.caffeinate ? 'caffeinate -i ' : ''}"$@"; code=$?; echo "$code" > "$JOB_EXIT.tmp" && mv "$JOB_EXIT.tmp" "$JOB_EXIT"`;
    const log = openSync(logFile, 'a');
    try {
      const child = spawn('/bin/bash', ['-c', wrapper, `job-${job.id}`, ...args], {
        cwd: this.root,
        env: { ...process.env, PWD: this.root, JOB_EXIT: this.file(job, 'exit') },
        detached: true, // 自己的 session：dev server 被 Ctrl+C、終端機視窗被關掉，工作照跑
        stdio: ['ignore', log, log],
      });
      child.on('error', (e) => appendFileSync(logFile, `\n失敗：無法執行（${e.message}）\n`));
      child.unref();
      job.pid = child.pid;
    } finally {
      closeSync(log);
    }
    job.started = new Date().toISOString();
    if (job.pid) {
      job.status = 'running';
    } else {
      job.status = 'failed';
      job.finished = job.started;
    }
    this.save(job);
  }
}
