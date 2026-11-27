import { spawn } from 'node:child_process';
import { appendFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import path from 'node:path';

// 錄影與相機自檢（管理頁用，取代開終端機）。相機要 root：經 osascript 跳 macOS 密碼框，背景起行程。
// 行程和管理頁用 data/run/record/ 裡的檔溝通：preview.jpg（預覽）、control（toggle|quit）、status.json、log。
// log 最後一行 [EXIT:<碼>] 由外層 shell 補上，代表行程已經結束（不管是正常結束還是被砍掉）。

export class RecordError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** 跑一條 shell 指令（背景、輸出已經在指令裡重導）。admin＝要 root（跳密碼框）；使用者按取消要丟 PasswordCanceled。 */
export type Exec = (shellCmd: string, opts: { admin: boolean; prompt: string }) => Promise<void>;

export class PasswordCanceled extends Error {}

const PROMPT = 'Blockyard 要開相機，需要電腦密碼';
const EXIT_MARK = /^\[EXIT:(-?\d+)\]\s*$/m;

/** 單引號包起來給 sh：內含的單引號換成 '\'' */
export const shq = (s: string): string => `'${s.replace(/'/g, `'\\''`)}'`;

/** AppleScript 字串字面值（雙引號、反斜線要跳脫） */
export const asq = (s: string): string => `"${s.replace(/\\/g, '\\\\').replace(/"/g, '\\"')}"`;

export function osascriptArgs(shellCmd: string, prompt: string): string[] {
  return ['-e', `do shell script ${asq(shellCmd)} with administrator privileges with prompt ${asq(prompt)}`];
}

export const defaultExec: Exec = (shellCmd, { admin, prompt }) =>
  new Promise((resolve, reject) => {
    const child = admin
      ? spawn('osascript', osascriptArgs(shellCmd, prompt), { stdio: ['ignore', 'ignore', 'pipe'] })
      : spawn('sh', ['-c', shellCmd], { stdio: 'ignore', detached: true });
    let err = '';
    child.stderr?.on('data', (c: Buffer) => (err += c.toString()));
    child.on('error', reject);
    if (!admin) {
      child.unref();
      resolve();
      return;
    }
    child.on('close', (code) => {
      if (code === 0) return resolve();
      reject(/-128|User canceled/.test(err) ? new PasswordCanceled('canceled') : new Error(err.trim() || `osascript 結束碼 ${code}`));
    });
  });

export interface RecordApiOptions {
  root: string;
  projectsDir: string;
  /** 假相機用的 TUM 資料夾：有的話不經 osascript，直接起行程並加 --fake（測試與沒相機時用） */
  fakeCamera?: string;
  exec?: Exec;
  /** 錄影正常結束（exit 0）時，這次新出現、錄完的段（段/ 底下的資料夾名）；管理頁用它自動排正式模型 */
  onRecorded?: (project: string, segments: string[]) => void;
  /** 檢查錄影結束的間隔（毫秒，預設 2 秒）；測試縮短 */
  pollMs?: number;
}

function pidAlive(pid: unknown): boolean {
  if (typeof pid !== 'number') return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch (e) {
    return (e as NodeJS.ErrnoException).code === 'EPERM'; // root 的行程：存在，只是不能對它送訊號
  }
}

function readText(file: string): string {
  try {
    return readFileSync(file, 'utf8');
  } catch {
    return '';
  }
}

function readJsonFile(file: string): Record<string, unknown> | null {
  try {
    return JSON.parse(readFileSync(file, 'utf8')) as Record<string, unknown>;
  } catch {
    return null;
  }
}

function ageS(file: string): number {
  try {
    return (Date.now() - statSync(file).mtimeMs) / 1000;
  } catch {
    return Infinity;
  }
}

export interface RunInfo {
  /** 有沒有跑過（log 在） */
  started: boolean;
  running: boolean;
  exit: number | null;
  /** log 去掉 [EXIT] 那行 */
  log: string;
}

/** 行程狀態：log 有 [EXIT] 就是結束；沒有的話，status 的 pid 還活著、或 log 最近 idleS 秒內有動，才算還在跑 */
export function runInfo(logFile: string, pid: unknown, idleS: number): RunInfo {
  if (!existsSync(logFile)) return { started: false, running: false, exit: null, log: '' };
  const raw = readText(logFile);
  const m = raw.match(EXIT_MARK);
  const log = raw.replace(EXIT_MARK, '').trimEnd();
  if (m) return { started: true, running: false, exit: Number(m[1]), log };
  return { started: true, running: pidAlive(pid) || ageS(logFile) < idleS, exit: null, log };
}

const tail = (s: string, n: number): string => s.split('\n').slice(-n).join('\n');

export class RecordApi {
  readonly recordDir: string;
  readonly doctorDir: string;
  private readonly exec: Exec;
  private pending = false;
  /** 這次錄影開始前已經有的段；錄影正常結束時扣掉它們就是新的段 */
  private recording: { project: string; before: Set<string> } | null = null;
  private poller: NodeJS.Timeout | null = null;

  constructor(private readonly o: RecordApiOptions) {
    this.recordDir = path.join(o.root, 'data/run/record');
    this.doctorDir = path.join(o.root, 'data/run/doctor');
    this.exec = o.exec ?? defaultExec;
  }

  private get scan(): string {
    return path.join(this.o.root, 'scan/.venv/bin/scan');
  }

  /** 給 root 行程的環境：SUDO_UID/GID 讓 scan 結束時把檔案還給使用者（osascript 不會幫忙設） */
  private get env(): string {
    const uid = process.getuid?.();
    const gid = process.getgid?.();
    return uid === undefined || gid === undefined ? '' : `env SUDO_UID=${uid} SUDO_GID=${gid} `;
  }

  private async launch(dir: string, args: string[]): Promise<void> {
    if (this.pending) throw new RecordError(409, '正在等電腦密碼，先處理那個視窗');
    this.pending = true;
    try {
      rmSync(dir, { recursive: true, force: true });
      mkdirSync(dir, { recursive: true });
      const log = path.join(dir, 'log');
      const fake = this.o.fakeCamera;
      const cmd = [this.scan, ...args, ...(fake ? ['--fake', fake] : [])].map(shq).join(' ');
      // 子 shell 在背景跑：結束後補一行 [EXIT:碼]；外層立刻回傳（osascript 不用等錄完）
      const shell = `(${this.env}${cmd} > ${shq(log)} 2>&1; echo "[EXIT:$?]" >> ${shq(log)}) > /dev/null 2>&1 &`;
      try {
        await this.exec(shell, { admin: !fake, prompt: PROMPT });
      } catch (e) {
        rmSync(dir, { recursive: true, force: true });
        if (e instanceof PasswordCanceled) throw new RecordError(409, '沒有輸入密碼，沒開始錄');
        throw new RecordError(500, `啟動失敗：${(e as Error).message}`);
      }
      if (!existsSync(log)) appendFileSync(log, '');
    } finally {
      this.pending = false;
    }
  }

  private status(): Record<string, unknown> | null {
    return readJsonFile(path.join(this.recordDir, 'status.json'));
  }

  private recordRun(): RunInfo {
    return runInfo(path.join(this.recordDir, 'log'), this.status()?.pid, 30);
  }

  private segmentsOf(project: string): string[] {
    try {
      return readdirSync(path.join(this.o.projectsDir, project, '段'), { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name);
    } catch {
      return [];
    }
  }

  /** 錄影結束了嗎：正常結束（[EXIT:0]）就把新出現、有 raw/frames.csv 的段交給 onRecorded，只交一次；沒正常結束就放棄。 */
  private checkRecorded(): void {
    const rec = this.recording;
    if (!rec) return;
    const info = this.recordRun();
    if (!info.started || info.running) return;
    this.recording = null;
    if (this.poller) clearInterval(this.poller);
    this.poller = null;
    if (info.exit !== 0) return;
    const fresh = this.segmentsOf(rec.project).filter((f) => !rec.before.has(f) && existsSync(path.join(this.o.projectsDir, rec.project, '段', f, 'raw', 'frames.csv')));
    if (fresh.length) this.o.onRecorded?.(rec.project, fresh);
  }

  async start(project: string, name: string): Promise<void> {
    if (this.recordRun().running) throw new RecordError(409, '已經有一個錄影在跑了');
    const projectDir = path.resolve(this.o.projectsDir, project);
    const before = new Set(this.segmentsOf(project));
    await this.launch(this.recordDir, [
      'record', '--project', projectDir, '--name', name, '--ae-max-ratio', '0.3', '--auto-start', '--ui-dir', this.recordDir,
    ]);
    this.recording = { project, before };
    if (this.poller) clearInterval(this.poller);
    this.poller = setInterval(() => this.checkRecorded(), this.o.pollMs ?? 2000);
    this.poller.unref();
  }

  control(cmd: unknown): void {
    if (cmd !== 'toggle' && cmd !== 'quit') throw new RecordError(400, 'cmd 只能是 toggle 或 quit');
    if (!this.recordRun().running) throw new RecordError(409, '沒有在跑的錄影');
    writeFileSync(path.join(this.recordDir, 'control'), `${cmd}\n`);
  }

  getStatus() {
    this.checkRecorded();
    const info = this.recordRun();
    const st = this.status();
    let error = (st?.error as string | null | undefined) ?? null;
    // 行程沒說完就沒了（被砍、當掉）：status 沒有 done，用 log 補一個結尾
    const died = !info.running && info.started && !st?.done;
    if (died) error = error ?? '錄影行程意外結束';
    return {
      started: info.started,
      running: info.running,
      done: Boolean(st?.done) || died,
      status: st,
      error,
      log: tail(info.log, 30),
    };
  }

  previewFile(): string | null {
    const f = path.join(this.recordDir, 'preview.jpg');
    return existsSync(f) ? f : null;
  }

  async startDoctor(): Promise<void> {
    if (runInfo(path.join(this.doctorDir, 'log'), undefined, 120).running) throw new RecordError(409, '自檢還在跑');
    await this.launch(this.doctorDir, ['doctor', '--out', path.join(this.doctorDir, 'report')]);
  }

  getDoctor() {
    const info = runInfo(path.join(this.doctorDir, 'log'), undefined, 120);
    const pass = (info.log.match(/^\[PASS\]/gm) ?? []).length;
    const fail = (info.log.match(/^\[FAIL\]/gm) ?? []).length;
    const done = info.started && !info.running;
    return { started: info.started, running: info.running, done, pass, fail, ok: done && fail === 0 && info.exit === 0, log: info.log };
  }
}
