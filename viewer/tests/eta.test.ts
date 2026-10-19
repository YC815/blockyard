import { describe, expect, it } from 'vitest';
import { estimate, learn, RateSampler, stepEstimate } from '../eta';
import { type Job, parseLog } from '../jobs';

const job = (over: Partial<Job> = {}): Job => ({
  id: 'j1',
  kind: 'build',
  project: 'p',
  segment: 'seg-a',
  status: 'running',
  created: '2026-10-19T01:00:00.000Z',
  started: '2026-10-19T01:00:00.000Z',
  ...over,
});
const T0 = Date.parse('2026-10-19T01:00:00.000Z');
/** 工作開始那一分鐘的當地「HH:MM」（log 印的是當地時間） */
const AT = new Date(T0).toTimeString().slice(0, 5);

describe('parseLog for estimates', () => {
  it('reads the source frame count, per-step seconds and reused steps', () => {
    const info = parseLog(
      [
        '來源 /r/data/raw/x（5187 幀，30 fps）→ 場景 a',
        '總步驟 5',
        '== 1 轉檔（沿用）',
        '-- 1 轉檔：沿用 /r/data/rtabmap_in/a',
        '== 2 寫成 RTAB-Map 資料庫（09:44 開始）',
        '-- 2 寫成 RTAB-Map 資料庫：14 秒，記憶體高峰 478 MB',
        '== 3 重算軌跡（09:45 開始）',
      ].join('\n'),
    );
    expect(info.frames).toBe(5187);
    expect(info.steps).toEqual([
      { n: 1, name: '轉檔', clock: null, reused: true, secs: 0 },
      { n: 2, name: '寫成 RTAB-Map 資料庫', clock: '09:44', reused: false, secs: 14 },
      { n: 3, name: '重算軌跡', clock: '09:45', reused: false, secs: null },
    ]);
  });

  it('reads sub progress of convert, dataRecorder and reprocess', () => {
    expect(parseLog('== 1 轉檔（09:43 開始）\n300/2594\n600/2594\n').sub).toEqual({ label: 'frames', n: 600, of: 2594 });
    const rec = ['== 2 寫成 RTAB-Map 資料庫（09:44 開始）', '[ INFO] (t) CameraImages.cpp:162::init() path=/x images=2594'];
    for (let i = 0; i < 3; i++) rec.push('\x1b[0m[ INFO] (t) DataRecorder.cpp:188::handleEvent() Receiving rate = 250.1 Hz\x1b[0m');
    expect(parseLog(rec.join('\n')).sub).toEqual({ label: 'Receiving', n: 3, of: 2594 });
    expect(
      parseLog('== 3 重算軌跡（09:45 開始）\nProcessed 2/2594 frames (visual=426/527 lidar=NA lost=false)... odometry = 39ms\n[1792373995.876657] Processed 2/2594 nodes [id=1]\n').sub,
    ).toEqual({ label: 'Processed', n: 2, of: 2594 });
  });
});

describe('learn', () => {
  it('uses the median seconds per unit of finished jobs and skips reused steps', () => {
    const log = (secs: number) => parseLog(`總步驟 5\n== 1 轉檔（沿用）\n-- 1 轉檔：沿用 x\n== 4 匯出網格（09:00 開始）\n-- 4 匯出網格：${secs} 秒\n`);
    const m = learn([
      { kind: 'build', units: 1000, log: log(10) },
      { kind: 'build', units: 1000, log: log(30) },
      { kind: 'build', units: 2000, log: log(40) },
    ]);
    expect(m['build:4']).toBe(0.02);
    expect(m['build:1']).toBe(0.02); // 沿用的不算，留預設
  });

  it('shares the first 3 steps between preview and build', () => {
    const m = learn([{ kind: 'preview', units: 1000, log: parseLog('== 3 重算軌跡（09:00 開始）\n-- 3 重算軌跡：50 秒\n') }]);
    expect(stepEstimate(m, 'build', 3, 2000)).toBe(100);
  });
});

describe('RateSampler', () => {
  it('measures the rate over the last minute once it has 8 seconds of data', () => {
    const s = new RateSampler();
    expect(s.observe('j', 'k', 0, 0).rate).toBeNull();
    expect(s.observe('j', 'k', 50, 5000).rate).toBeNull();
    expect(s.observe('j', 'k', 100, 10_000)).toEqual({ rate: 10, last: 10_000 });
    expect(s.observe('j', 'k', 100, 12_000)).toEqual({ rate: 10, last: 10_000 }); // 沒變不記
    expect(s.observe('j', 'other', 5, 13_000).rate).toBeNull(); // 換步驟重量
  });
});

describe('estimate', () => {
  const model = learn([]);

  it('uses the live rate for a step whose sub progress covers the whole step', () => {
    const sampler = new RateSampler();
    const log0 = parseLog(`來源 x（6000 幀）\n總步驟 5\n== 1 轉檔（${AT} 開始）\n300/3000\n`);
    estimate(job(), log0, { model, units: 6000, reuse: new Set(), sampler, now: T0 + 10_000 });
    const log1 = parseLog(`來源 x（6000 幀）\n總步驟 5\n== 1 轉檔（${AT} 開始）\n1300/3000\n`);
    const e = estimate(job(), log1, { model, units: 6000, reuse: new Set(), sampler, now: T0 + 20_000 });
    expect(e.basis).toBe('rate');
    expect(e.rate).toEqual({ perSec: 100, unit: '幀' });
    expect(e.stepRemaining).toBeCloseTo(17);
    expect(e.stepFrac).toBeCloseTo(1300 / 3000);
    // 後面 4 步照模型：6000 幀 ×（0.003 + 0.026 + 0.013 + 0.0005）
    expect(e.remaining).toBeCloseTo(17 + 6000 * (0.003 + 0.026 + 0.013 + 0.0005));
    expect(e.finishAt).toBe(T0 + 20_000 + e.remaining * 1000);
    expect(e.steps.map((s) => s.state)).toEqual(['running', 'todo', 'todo', 'todo', 'todo']);
  });

  it('falls back to history scaled by size when the step has no numbers, and weights progress by time', () => {
    const log = parseLog('總步驟 5\n== 1 轉檔（沿用）\n-- 1 轉檔：沿用 x\n== 2 寫（沿用）\n-- 2 寫：沿用 x\n== 3 算（沿用）\n-- 3 算：沿用 x\n== 4 匯出網格\n');
    // 「== 4 匯出網格」沒有時間：開始時間 = 工作開始 + 前面各步耗時（都是 0）
    const e = estimate(job(), parseLog(log.tail.join('\n').replace('== 4 匯出網格', `== 4 匯出網格（${AT} 開始）`)), {
      model,
      units: 10_000,
      reuse: new Set(),
      sampler: new RateSampler(),
      now: T0 + 30_000,
    });
    expect(e.steps.map((s) => s.state)).toEqual(['reused', 'reused', 'reused', 'running', 'todo']);
    expect(e.basis).toBe('history');
    expect(e.stepRemaining).toBeCloseTo(130 - 30); // 0.013 × 10000
    expect(e.frac).toBeCloseTo(30 / (30 + 100 + 5));
  });

  it('keeps a growing guess instead of 0 when a step runs past its estimate', () => {
    const log = parseLog(`總步驟 5\n== 5 build（${AT} 開始）\n`);
    const e = estimate(job(), log, { model, units: 1000, reuse: new Set(), sampler: new RateSampler(), now: T0 + 100_000 });
    expect(e.overdue).toBe(true);
    expect(e.stepRemaining).toBe(10);
  });

  it('plans queued jobs after the one ahead and skips steps that will be reused', () => {
    const e = estimate(job({ status: 'queued', started: undefined }), null, {
      model,
      units: 1000,
      reuse: new Set([1, 2, 3]),
      sampler: new RateSampler(),
      now: T0,
      startAt: T0 + 60_000,
    });
    expect(e.remaining).toBeCloseTo(1000 * (0.013 + 0.0005));
    expect(e.startAt).toBe(T0 + 60_000);
    expect(e.finishAt).toBe(T0 + 60_000 + e.remaining * 1000);
    expect(e.steps.slice(0, 3).every((s) => s.state === 'reused' && s.estimated)).toBe(true);
  });
});
