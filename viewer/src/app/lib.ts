// 管理頁的純函式：格式化、空間分組、五格進度、主要按鈕選擇。不碰 DOM、不碰 React，測試直接 import。
import type { GameView, JobView, ProjectView, SceneView, SegmentView } from '../../api-middleware';

/** 後端另一條線（AI 重建）會加進 GameView 的欄位；都是選填，後端還沒接好也能編譯與執行 */
export type GameX = GameView & {
  notes?: { open: number; fixed: number };
  ai?: { lastRun: string | null; ok: boolean | null };
  watching?: boolean;
};

// ---- 名字規則（同 projects.ts；那邊引用 node 模組，瀏覽器不能 import） ----

export const validName = (n: string) => /^[\p{L}\p{N}_][\p{L}\p{N}_.-]{0,63}$/u.test(n) && !n.includes('..');
export const NAME_RULE = '只能用中英文字、數字、- _ .（不能用 . 或 - 開頭、不能有 ..、空白、斜線、逗號、分號，最多 64 字）';
export const validProject = (n: string) => /^[\p{L}\p{N}_][\p{L}\p{N} _.-]{0,63}$/u.test(n) && !n.includes('..') && !n.endsWith(' ');
export const PROJECT_RULE = '只能用中英文字、數字、空白、- _ .（不能用 . 或 - 開頭、不能有 ..、斜線、逗號、分號，最多 64 字）';

// ---- 格式化 ----

export function fmtDuration(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  const hh = Math.floor(s / 3600);
  const mm = Math.floor((s % 3600) / 60);
  const ss = s % 60;
  if (hh) return `${hh} 小時 ${mm} 分`;
  if (mm) return `${mm} 分 ${ss} 秒`;
  return `${ss} 秒`;
}

/** 預估秒數 → 粗一點的說法：1 分內到 5 秒、10 分內到 10 秒、再久到分 */
export function fmtApprox(sec: number): string {
  const s = Math.max(0, sec);
  if (s < 60) return `${Math.max(5, Math.round(s / 5) * 5)} 秒`;
  if (s < 600) return fmtDuration(Math.round(s / 10) * 10);
  return fmtDuration(Math.round(s / 60) * 60).replace(/ 0 秒$/, '');
}

/** ISO 時間 → 「10/19 08:30」 */
export function fmtTime(iso: string | null | undefined): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getMonth() + 1}/${d.getDate()} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

/** ms → 「10:52」；不是今天的加日期 */
export function fmtClock(ms: number, now = Date.now()): string {
  const d = new Date(ms);
  const p = (n: number) => String(n).padStart(2, '0');
  const hm = `${p(d.getHours())}:${p(d.getMinutes())}`;
  return d.toDateString() === new Date(now).toDateString() ? hm : `${d.getMonth() + 1}/${d.getDate()} ${hm}`;
}

export const fmtRate = (r: number) => (r >= 10 ? r.toFixed(0) : r.toFixed(1));
/** 步驟名去掉括號說明 */
export const shortStep = (name: string) => name.replace(/（[^（）]*）$/, '');

export function fmtBytes(n: number): string {
  if (n >= 1024 ** 3) return `${(n / 1024 ** 3).toFixed(n >= 10 * 1024 ** 3 ? 0 : 1)} GB`;
  if (n >= 1024 ** 2) return `${Math.round(n / 1024 ** 2)} MB`;
  return `${Math.max(1, Math.round(n / 1024))} KB`;
}

export function gameSummary(g: Pick<GameView, 'faces' | 'items' | 'unsure' | 'removed'>): string {
  return [
    g.faces !== null ? `${g.faces.toLocaleString()} 面` : '',
    g.items !== null ? `${g.items} 件家具${g.unsure ? `（推測 ${g.unsure} 件）` : ''}` : '',
    g.removed ? `拿掉 ${g.removed} 件` : '',
  ]
    .filter(Boolean)
    .join('・');
}

// ---- 網址 ----

export const sceneUrl = (id: string) => `/?scene=${encodeURIComponent(id)}`;
export const tourUrl = (project: string, game: string, updated: string) =>
  `/scenes/${[project, '遊戲版', game, '導覽', 'tour.mp4'].map(encodeURIComponent).join('/')}?v=${encodeURIComponent(updated)}`;
export const gameFileUrl = (modelId: string, file: string, updated: string | null) =>
  `/scenes/${[...modelId.split('/'), file].map(encodeURIComponent).join('/')}${updated ? `?v=${encodeURIComponent(updated)}` : ''}`;
/** 遊戲版縮圖（檢視器第一次開啟時截的）；還沒有是 null */
export const thumbUrl = (project: string, game: { name: string; thumb?: string | null } | null) =>
  game?.thumb ? `/scenes/${[project, '遊戲版', game.name, 'thumb.jpg'].map(encodeURIComponent).join('/')}?v=${encodeURIComponent(game.thumb)}` : null;
export const drawUrl = (project: string, game: string) => `/draw.html?project=${encodeURIComponent(project)}&game=${encodeURIComponent(game)}`;
/** 專案裡的檔案（相對專案資料夾的路徑） */
export const fileUrl = (project: string, rel: string) => `/api/file?project=${encodeURIComponent(project)}&p=${encodeURIComponent(rel)}`;

export const isActive = (j: Pick<JobView, 'status'>) => j.status === 'queued' || j.status === 'running';

/** 卡片與工作列上的短說法；後端新增的種類（ai、roblox）不在 JobView['kind'] 也能顯示 */
export const JOB_VERB: Record<string, string> = {
  build: '量尺寸',
  preview: '快速檢查',
  merge: '接場景',
  tour: '做導覽影片',
  gamebuild: '建空間',
  pack: '打包',
  import: '匯入',
  ai: 'AI 重建',
  roblox: '輸出 Roblox 模型',
};
export const verbOf = (kind: string) => JOB_VERB[kind] ?? kind;

// ---- 空間與場景：把錄影、遊戲版照名字分組 ----

/** 段名 → 空間名：去掉結尾的「-01」。補錄時段名打一樣的空間名，就會歸到同一個空間。 */
export const spaceOf = (segName: string) => segName.replace(/-\d+$/, '') || segName;

export interface Space {
  name: string;
  /** 這個空間的每一次錄影，新的在前；手畫、匯入的空間沒有錄影 */
  takes: SegmentView[];
  game: GameX | null;
  /** 包含這個空間的場景名 */
  areas: string[];
}

export interface Area {
  scene: SceneView;
  game: GameX | null;
  /** 接起來的空間，照合併順序，第一個是原點 */
  spaces: string[];
}

export interface Grouped {
  spaces: Space[];
  areas: Area[];
}

/** 遊戲版先照它記的參考掃描（source）對，舊的沒記就照名字；對不到錄影的遊戲版自己成一個空間 */
export function groupProject(p: Pick<ProjectView, 'segments' | 'scenes' | 'games'>): Grouped {
  const games = p.games as GameX[];
  const spaceByFolder = new Map(p.segments.map((s) => [s.folder, spaceOf(s.name)]));
  const spaces = new Map<string, Space>();
  for (const s of [...p.segments].sort((a, b) => b.folder.localeCompare(a.folder))) {
    const name = spaceOf(s.name);
    if (!spaces.has(name)) spaces.set(name, { name, takes: [], game: null, areas: [] });
    spaces.get(name)!.takes.push(s);
  }
  const used = new Set<GameX>();
  const claim = (pred: (g: GameX) => boolean) => {
    const g = games.find((x) => !used.has(x) && pred(x)) ?? null;
    if (g) used.add(g);
    return g;
  };
  const areas = [...p.scenes]
    .sort((a, b) => (b.created ?? '').localeCompare(a.created ?? ''))
    .map((scene) => ({ scene, game: null as GameX | null, spaces: [...new Set(scene.segments.map((f) => spaceByFolder.get(f) ?? f))] }));
  for (const a of areas) {
    a.game = claim((g) => g.source === `場景/${a.scene.name}`) ?? claim((g) => !g.source && g.name === a.scene.name);
    for (const n of a.spaces) spaces.get(n)?.areas.push(a.scene.name);
  }
  for (const sp of spaces.values()) {
    sp.game = claim((g) => sp.takes.some((t) => g.source === `段/${t.folder}`)) ?? claim((g) => g.name === sp.name);
  }
  for (const g of games) if (!used.has(g)) spaces.set(`遊戲版/${g.name}`, { name: g.name, takes: [], game: g, areas: [] });
  return { spaces: [...spaces.values()], areas };
}

/** 代表這個空間的那次錄影：有量好尺寸的最新一次，都沒有就最新一次 */
export const mainTake = (sp: Space): SegmentView | undefined => sp.takes.find((t) => t.model.exists) ?? sp.takes[0];

/** 工作屬於這個空間（錄影的段，或名字是它的遊戲版） */
export function jobsOfSpace(sp: Space, jobs: JobView[]): JobView[] {
  const folders = new Set(sp.takes.map((t) => t.folder));
  const names = new Set([sp.name, sp.game?.name].filter((x): x is string => Boolean(x)));
  return jobs.filter((j) => (j.segment ? folders.has(j.segment) : j.kind !== 'merge' && j.name !== undefined && names.has(j.name)));
}

export const jobsOfArea = (a: Area, jobs: JobView[]): JobView[] =>
  jobs.filter((j) => (j.kind === 'merge' && j.name === a.scene.name) || (a.game !== null && j.kind !== 'merge' && j.name === a.game.name));

/** 場景還沒有遊戲版（也沒有合併清單）才需要「合成遊戲版」；ready＝每個空間都有建好的遊戲版 */
export function mergeReadiness(area: Area, spaces: Space[]): { needed: boolean; ready: boolean; missing: string[] } {
  const g = area.game;
  // 只有一個空間的場景，合成出來就是那個空間本身，不用合
  const needed = area.spaces.length >= 2 && (!g || (!g.model.exists && g.modules.length === 0));
  const missing = area.spaces.filter((n) => !spaces.find((s) => s.name === n)?.game?.model.exists);
  return { needed, ready: missing.length === 0, missing };
}

// ---- 五格進度 ----

export type StepState = 'done' | 'active' | 'todo' | 'skipped';
export interface Step {
  key: 'record' | 'measure' | 'ai' | 'walk' | 'export';
  label: string;
  state: StepState;
  detail: string;
}

const pct = (j: JobView) => Math.floor(j.eta.frac * 100);

/** 1 錄影 → 2 量尺寸 → 3 AI 重建 → 4 走一圈 → 5 輸出。active 是這個空間「進行中或排隊中」的工作。 */
export function spaceSteps(sp: Space, active: JobView[]): Step[] {
  const t = mainTake(sp);
  const game = sp.game;
  const gameReady = Boolean(game?.model.exists);
  const running = (kinds: string[]) => active.find((j) => kinds.includes(j.kind));

  let record: Step;
  if (!sp.takes.length) record = { key: 'record', label: '錄影', state: 'skipped', detail: game?.hasDrawing ? '手畫' : '無' };
  else if (t?.valid || t?.model.exists) record = { key: 'record', label: '錄影', state: 'done', detail: t.seconds !== null ? fmtDuration(t.seconds) : `${sp.takes.length} 次` };
  else record = { key: 'record', label: '錄影', state: 'todo', detail: '不完整' };

  const build = running(['build']);
  let measure: Step;
  if (!sp.takes.length) measure = { key: 'measure', label: '量尺寸', state: 'skipped', detail: '不需要' };
  else if (build) measure = { key: 'measure', label: '量尺寸', state: 'active', detail: build.status === 'running' ? `${pct(build)}%` : '排隊中' };
  else if (t?.model.exists) measure = { key: 'measure', label: '量尺寸', state: 'done', detail: t.model.warnings.length ? '有警告' : '完成' };
  else measure = { key: 'measure', label: '量尺寸', state: 'todo', detail: t?.model.dir ? '沒做完' : '未做' };

  const ai = running(['ai', 'gamebuild']);
  let rebuild: Step;
  if (ai) rebuild = { key: 'ai', label: 'AI 重建', state: 'active', detail: ai.status === 'running' ? '進行中' : '排隊中' };
  else if (gameReady) rebuild = { key: 'ai', label: 'AI 重建', state: 'done', detail: game!.items !== null ? `${game!.items} 件` : '完成' };
  else rebuild = { key: 'ai', label: 'AI 重建', state: 'todo', detail: '未做' };

  let walk: Step;
  const notes = game?.notes;
  if (!gameReady) walk = { key: 'walk', label: '走一圈', state: 'todo', detail: '—' };
  else if (notes && notes.open > 0) walk = { key: 'walk', label: '走一圈', state: 'active', detail: `${notes.open} 支旗` };
  else if (notes && notes.fixed > 0) walk = { key: 'walk', label: '走一圈', state: 'done', detail: '旗子清完' };
  else walk = { key: 'walk', label: '走一圈', state: 'todo', detail: '還沒走' };

  const exp = running(['roblox']);
  let output: Step;
  if (exp) output = { key: 'export', label: '輸出', state: 'active', detail: exp.status === 'running' ? `${pct(exp)}%` : '排隊中' };
  else if (game?.roblox) output = { key: 'export', label: '輸出', state: 'done', detail: 'Roblox' };
  else output = { key: 'export', label: '輸出', state: 'todo', detail: gameReady ? '可輸出' : '—' };

  return [record, measure, rebuild, walk, output];
}

/** 空間在側欄上的狀態：完成、跑中、缺東西（已完成幾格／5） */
export type SpaceBadge = { kind: 'done' } | { kind: 'busy' } | { kind: 'missing'; n: number };
export function spaceBadge(steps: Step[]): SpaceBadge {
  if (steps.some((s) => s.state === 'active' && s.key !== 'walk')) return { kind: 'busy' };
  const first = steps.slice(0, 3).filter((s) => s.state === 'done' || s.state === 'skipped').length;
  const doneN = steps.filter((s) => s.state === 'done' || s.state === 'skipped').length;
  if (first === 3 && steps[3].state !== 'active') return { kind: 'done' };
  return { kind: 'missing', n: doneN };
}

// ---- 主要按鈕 ----

export type PrimaryKind = 'record' | 'build' | 'ai' | 'gamebuild' | 'walk' | 'fix' | 'busy';
export interface Primary {
  kind: PrimaryKind;
  label: string;
  /** 按鈕不能按（工作跑中） */
  disabled?: boolean;
}

/** 依狀態只亮一個主要按鈕；有遊戲版時，「進去走一圈」沒當主角就退成次要（walkable） */
export function primaryAction(sp: Space, active: JobView[]): { primary: Primary; walkable: boolean } {
  const game = sp.game;
  const gameReady = Boolean(game?.model.exists);
  const t = mainTake(sp);
  const has = (kinds: string[]) => active.some((j) => kinds.includes(j.kind));
  const busy = (label: string): Primary => ({ kind: 'busy', label, disabled: true });
  if (has(['ai'])) return { primary: busy('AI 處理中…'), walkable: gameReady };
  if (gameReady) {
    const open = game!.notes?.open ?? 0;
    if (open > 0) return { primary: { kind: 'fix', label: `讓 AI 修 ${open} 支旗` }, walkable: true };
    return { primary: { kind: 'walk', label: '進去走一圈' }, walkable: false };
  }
  if (has(['build'])) return { primary: busy('量尺寸中…'), walkable: false };
  if (has(['gamebuild'])) return { primary: busy('建空間中…'), walkable: false };
  if (game?.hasDrawing) return { primary: { kind: 'gamebuild', label: '建成空間' }, walkable: false };
  // 量好尺寸就能 AI 重建（用 map.db 的照片），原始錄影 raw/ 刪了也沒關係
  if (t?.model.exists) return { primary: { kind: 'ai', label: 'AI 重建' }, walkable: false };
  if (t?.valid) return { primary: { kind: 'build', label: '開始量尺寸' }, walkable: false };
  return { primary: { kind: 'record', label: '開始錄影' }, walkable: false };
}

// ---- 場景 ----

export function suggestMergeName(names: string[]): string {
  const n = names.join('-').replace(/[^\p{L}\p{N}_.-]/gu, '_').replace(/\.{2,}/g, '.').replace(/^[.-]+/, '').slice(0, 64);
  return validName(n) ? n : '合併';
}

/** 空間要整理的警告：量尺寸、快速檢查、錄影本身的錯誤 */
export function spaceWarnings(sp: Space): string[] {
  const multi = sp.takes.length > 1;
  return sp.takes.flatMap((t) => {
    const who = multi ? `${t.name}：` : '';
    return [
      ...t.model.warnings.map((w) => `${who}量尺寸：${w}`),
      ...t.preview.warnings.map((w) => `${who}快速檢查：${w}`),
      t.error ? `${who}錄影時的錯誤：${t.error}` : '',
      // 量好尺寸後 raw/ 可以刪（省空間），那時不算問題
      t.valid || t.model.exists ? '' : `${who}錄影沒有正常結束（或還在錄），不能量尺寸。重錄一次。`,
    ].filter(Boolean);
  });
}

/** 還沒有量尺寸、能量的錄影（「全部量尺寸」用） */
export function buildTodo(p: Pick<ProjectView, 'segments'>, active: JobView[]): SegmentView[] {
  const busy = new Set(active.filter((j) => j.kind === 'build').map((j) => j.segment));
  return p.segments.filter((x) => x.valid && !x.model.exists && !busy.has(x.folder));
}

// ---- 設定與環境檢查 ----

export interface AiSettings {
  preset: 'claude' | 'codex' | 'opencode' | 'gemini' | 'cursor' | 'custom' | 'none';
  command: string;
  parallel: number;
}
export interface SetupItem {
  id: string;
  name: string;
  /** 影響範圍：「必要」或哪個功能要用 */
  need: string;
  ok: boolean;
  detail: string;
  fix: string;
}
export const AI_PRESETS: { id: AiSettings['preset']; label: string }[] = [
  { id: 'claude', label: 'Claude Code' },
  { id: 'codex', label: 'Codex' },
  { id: 'opencode', label: 'OpenCode' },
  { id: 'gemini', label: 'Gemini CLI' },
  { id: 'cursor', label: 'Cursor' },
  { id: 'custom', label: '自訂' },
  { id: 'none', label: '不用 AI' },
];

/** 第一次開 app：必要的環境項目沒過，或還沒選 AI */
export function needsSetup(items: SetupItem[] | null, ai: AiSettings | null): string | null {
  if (items?.some((i) => i.need === '必要' && !i.ok)) return '環境還缺必要的東西，到設定的「環境檢查」看怎麼補。';
  if (ai && ai.preset === 'none') return '還沒選 AI。選一個，才能自動重建空間與修旗子。';
  return null;
}
