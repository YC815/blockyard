import type { Job, JobKind, LogInfo } from './jobs.ts';

// 工作的進度與預估完成時間。
// - 有子進度數字的步驟（轉檔、寫資料庫、重算軌跡）：用即時速率推剩下的時間。
// - 沒有數字的（匯出網格前半段、build、還沒開始的步驟）：用之前做完的工作「每單位花幾秒」×這次的大小。
//   單位：生成／預覽是錄影幀數，合併是各段 map.db 的 MB，打包是要打包的 MB，匯入是 zip 的 MB，導覽影片一支算 1。還沒有做完過的工作就用內建預設（下面 DEFAULT_PER_UNIT）。
// - 整體進度照時間加權（build 2 秒那一步不再佔 20%）。

/** 各工作預計會有的步驟（log 還沒印出來時用；印出來之後以 log 為準）。同 scripts/*.sh。 */
export const PLAN: Record<JobKind, string[]> = {
  build: ['轉檔', '寫成 RTAB-Map 資料庫', '重算軌跡', '融合網格與貼圖', 'build'],
  preview: ['轉檔', '寫成 RTAB-Map 資料庫', '重算軌跡', '融合網格（預覽）', 'build'],
  merge: ['對齊並融合', 'build'],
  pack: ['打包'],
  import: ['解壓縮', '搬進專案'],
  tour: ['渲染導覽影片'],
  gamebuild: ['建置遊戲版'],
  ai: ['準備', '規劃', '分工', '建模', '對照圖'],
  roblox: ['輸出 Roblox 檔'],
};

/**
 * 每單位秒數的預設：Gemini 336L 錄的 跨域（6591 幀）與 跨域小空間（5187 幀）實測（data/*.log、data/jobs/）。
 * 合併、打包、匯入還沒實測過，是照量級猜的，做完一次就會改用實際紀錄。
 */
const DEFAULT_PER_UNIT: Record<string, number> = {
  'build:1': 0.02,
  'build:2': 0.003,
  'build:3': 0.026,
  'build:4': 0.013,
  'build:5': 0.0005,
  'preview:4': 0.002,
  'preview:5': 0.0003,
  'merge:1': 1.7,
  'merge:2': 0.03,
  'pack:1': 0.02,
  'import:1': 0.01,
  'import:2': 0.0005,
  'gamebuild:1': 120, // 猜的，做完一次就改用實際紀錄
  'roblox:1': 30,
  'ai:2': 180, // AI 重建：規劃、分工（多個 agent 同時跑）的時間都是猜的，做完一次就改用實際紀錄
  'ai:3': 1200,
  'ai:4': 60,
  'ai:5': 60,
  'tour:1': 400, // 跨域合併（72 m²、25 秒影片）約 6–7 分鐘
};
/** 不知道大小時當作的大小：5000 幀（約 3 分鐘的錄影）、兩段約 130 MB 的地圖、1 GB 的打包／zip */
const TYPICAL_UNITS: Record<JobKind, number> = { build: 5000, preview: 5000, merge: 130, pack: 1000, import: 1000, tour: 1, gamebuild: 1, ai: 1, roblox: 1 };

/** 預覽的前 3 步跟正式模型一樣，共用紀錄 */
const key = (kind: JobKind, n: number) => (kind === 'preview' && n <= 3 ? `build:${n}` : `${kind}:${n}`);

/** 子進度涵蓋整步的（數到底這步就結束）；匯出的 Processed camera／Textured 只是後半段 */
const WHOLE_STEP = new Set(['frames', 'Receiving', 'Processed']);
const UNIT: Record<string, string> = { frames: '幀', Receiving: '幀', Processed: '幀', 'Processed camera': '個視角' };

export type Model = Record<string, number>;

/** 從做完的工作學「每單位幾秒」：同一步取中位數，沒有紀錄的用預設。 */
export function learn(done: { kind: JobKind; units: number | null; log: LogInfo | null }[]): Model {
  const seen: Record<string, number[]> = {};
  for (const j of done) {
    if (!j.units || !j.log) continue;
    for (const s of j.log.steps) {
      if (s.reused || s.secs === null) continue;
      (seen[key(j.kind, s.n)] ??= []).push(s.secs / j.units);
    }
  }
  const model: Model = { ...DEFAULT_PER_UNIT };
  for (const [k, v] of Object.entries(seen)) {
    v.sort((a, b) => a - b);
    model[k] = v[Math.floor(v.length / 2)];
  }
  return model;
}

/** 某一步預計幾秒 */
export function stepEstimate(model: Model, kind: JobKind, n: number, units: number | null): number {
  return (model[key(kind, n)] ?? 0) * (units ?? TYPICAL_UNITS[kind]);
}

/** 記錄子進度數字什麼時候變，算最近一分鐘的速率。存在記憶體：伺服器重開就從頭量（先用整步平均）。 */
export class RateSampler {
  private series = new Map<string, { key: string; pts: [number, number][] }>();

  /** 回傳每秒速率（量得還不夠久是 null）與數字最後一次變的時間 */
  observe(id: string, k: string, n: number, now: number): { rate: number | null; last: number } {
    let s = this.series.get(id);
    if (!s || s.key !== k) {
      s = { key: k, pts: [] };
      this.series.set(id, s);
    }
    const last = s.pts[s.pts.length - 1];
    if (!last || last[1] !== n) s.pts.push([now, n]);
    while (s.pts.length > 2 && s.pts[0][0] < now - 60_000) s.pts.shift();
    const [t0, n0] = s.pts[0];
    const [t1, n1] = s.pts[s.pts.length - 1];
    return { rate: t1 - t0 >= 8000 && n1 > n0 ? (n1 - n0) / ((t1 - t0) / 1000) : null, last: t1 };
  }

  /** 不在跑的工作清掉 */
  retain(ids: Set<string>): void {
    for (const id of this.series.keys()) if (!ids.has(id)) this.series.delete(id);
  }
}

export type StepState = 'done' | 'reused' | 'running' | 'failed' | 'todo';

export interface StepEta {
  n: number;
  name: string;
  state: StepState;
  /** 做完的是實際秒數，進行中是已經過，還沒做的是預估（沿用是 0） */
  secs: number;
  /** secs 是預估的 */
  estimated: boolean;
}

export interface Eta {
  steps: StepEta[];
  /** 整體進度 0–1（時間加權） */
  frac: number;
  /** 目前這一步的進度 0–1 */
  stepFrac: number | null;
  /** 目前這一步的處理速率（有單位的子進度才有） */
  rate: { perSec: number; unit: string } | null;
  /** 剩下秒數（從 at 起算） */
  remaining: number;
  stepRemaining: number | null;
  /** 這一步剩下的時間怎麼來的：rate 即時速率、history 照之前的工作按大小比例 */
  basis: 'rate' | 'history' | null;
  /** 這一步已經比預估久，剩下時間是猜的 */
  overdue: boolean;
  /** 計算的時間（ms）；排隊中的另有預計開始時間 */
  at: number;
  startAt: number | null;
  finishAt: number;
}

export interface EtaInput {
  model: Model;
  units: number | null;
  /** 還沒開始的步驟裡，預計會沿用（輸出已經存在）的步驟編號 */
  reuse: Set<number>;
  sampler: RateSampler;
  now: number;
  /** 排隊中：預計什麼時候輪到 */
  startAt?: number;
}

/** 「08:37」→ 工作開始那天的這個時間（ms）；跨過午夜就加一天 */
function clockMs(clock: string, started: number): number {
  const [hh, mm] = clock.split(':').map(Number);
  const d = new Date(started);
  d.setHours(hh, mm, 0, 0);
  let t = d.getTime();
  if (t < started - 60_000) t += 86_400_000;
  return t;
}

export function estimate(job: Job, log: LogInfo | null, inp: EtaInput): Eta {
  const { model, units, reuse, sampler, now } = inp;
  const plan = PLAN[job.kind];
  const total = log?.total ?? plan.length;
  const running = job.status === 'running';
  const failed = job.status === 'failed' || job.status === 'interrupted' || job.status === 'canceled';
  const steps: StepEta[] = [];
  for (let n = 1; n <= total; n++) {
    const seen = log?.steps.find((s) => s.n === n);
    const est = () => stepEstimate(model, job.kind, n, units);
    const name = seen?.name ?? plan[n - 1] ?? `第 ${n} 步`;
    if (seen?.reused) steps.push({ n, name, state: 'reused', secs: 0, estimated: false });
    else if (seen && seen.secs !== null) steps.push({ n, name, state: 'done', secs: seen.secs, estimated: false });
    else if (seen) steps.push({ n, name, state: running ? 'running' : failed ? 'failed' : 'todo', secs: 0, estimated: false });
    else if (reuse.has(n)) steps.push({ n, name, state: 'reused', secs: 0, estimated: true });
    else steps.push({ n, name, state: 'todo', secs: est(), estimated: true });
  }

  const doneSecs = steps.filter((s) => s.state === 'done').reduce((a, s) => a + s.secs, 0);
  const todoSecs = steps.filter((s) => s.state === 'todo').reduce((a, s) => a + s.secs, 0);
  const cur = steps.find((s) => s.state === 'running');
  let elapsed = 0;
  let stepRemaining: number | null = null;
  let stepFrac: number | null = null;
  let rate: Eta['rate'] = null;
  let basis: Eta['basis'] = null;
  let overdue = false;

  if (cur && job.started) {
    // 這一步的開始時間：工作開始＋前面各步耗時（含步驟之間的小段），和 log 印的「08:37 開始」取晚的那個
    const started = Date.parse(job.started);
    let stepStart = started + doneSecs * 1000;
    const clock = log?.steps.find((s) => s.n === cur.n)?.clock;
    if (clock) stepStart = Math.max(stepStart, clockMs(clock, started));
    elapsed = Math.max(0, (now - stepStart) / 1000);
    cur.secs = elapsed;

    const sub = log?.sub ?? null;
    let subRemaining: number | null = null;
    if (sub && sub.of > 0) {
      const obs = sampler.observe(job.id, `${cur.n}|${sub.label}|${sub.of}`, sub.n, now);
      const whole = WHOLE_STEP.has(sub.label);
      // 量得還不夠久：整步平均（只有子進度涵蓋整步時才準）
      const perSec = obs.rate ?? (whole && elapsed >= 3 && sub.n > 0 ? sub.n / elapsed : null);
      if (perSec) {
        subRemaining = Math.max(0, (sub.of - sub.n) / perSec - (now - obs.last) / 1000);
        if (UNIT[sub.label]) rate = { perSec, unit: UNIT[sub.label] };
      }
      if (whole) stepFrac = Math.min(1, sub.n / sub.of);
      if (whole && subRemaining !== null) {
        stepRemaining = subRemaining;
        basis = 'rate';
      }
    }
    if (stepRemaining === null) {
      const left = stepEstimate(model, job.kind, cur.n, units) - elapsed;
      const floor = Math.max(subRemaining ?? 0, elapsed * 0.1, 5); // 比預估久：不給 0，給個會跟著拉長的小數字
      overdue = left < floor && subRemaining === null;
      stepRemaining = Math.max(left, floor);
      basis = subRemaining !== null && subRemaining >= left ? 'rate' : 'history';
      stepFrac ??= elapsed / (elapsed + stepRemaining);
    }
  }

  const remaining = (stepRemaining ?? 0) + todoSecs;
  const spent = doneSecs + elapsed;
  const start = job.status === 'queued' ? (inp.startAt ?? now) : now;
  return {
    steps,
    frac: job.status === 'done' ? 1 : spent + remaining > 0 ? spent / (spent + remaining) : 0,
    stepFrac,
    rate,
    remaining,
    stepRemaining,
    basis,
    overdue,
    at: now,
    startAt: job.status === 'queued' ? start : null,
    finishAt: start + remaining * 1000,
  };
}
