import type { GameView, JobView, ProjectView, SceneView, SegmentView, State } from '../api-middleware';
import type { StepEta } from '../eta';
import type { ImportInfo, PackMode, ZipCandidate } from '../projects';
import './admin.css';

// 管理頁（/ 沒帶 ?scene= 時顯示）：以專案為中心、圍繞「空間」。
// 同名的段（「自主教室-01」「自主教室-02」）是同一個空間，連同它的掃描版、遊戲版放在一張卡；合併的場景叫「區域」。
// 點卡片在右邊看那個空間的全部東西。專案的新增／匯入／打包收在專案選單，工作（進行中、排隊、紀錄）收在頂列的工作抽屜，錄影是一個彈出視窗。
// 資料都從 /api/state 輪詢；有工作在跑時輪詢快一點。進度與預估完成時間是伺服器算的（eta.ts），這裡只負責顯示與倒數。

type Child = Node | string | null | undefined | false;
type Props = Record<string, unknown>;

/** 建 DOM：props 的 onXxx 是事件、class、value／checked 設屬性值，其他當 HTML attribute。 */
function h<K extends keyof HTMLElementTagNameMap>(tag: K, props: Props = {}, ...kids: Child[]): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v as EventListener);
    else if (k === 'class') el.className = String(v);
    else if (k === 'value') (el as HTMLInputElement).value = String(v);
    else if (k === 'checked') (el as HTMLInputElement).checked = Boolean(v);
    else el.setAttribute(k, v === true ? '' : String(v));
  }
  for (const c of kids) if (c !== null && c !== undefined && c !== false) el.append(c);
  return el;
}

/** 同 projects.ts 的 validName（那邊引用 node 模組，瀏覽器不能 import） */
export const validName = (n: string) => /^[\p{L}\p{N}_][\p{L}\p{N}_.-]{0,63}$/u.test(n) && !n.includes('..');
const NAME_RULE = '只能用中英文字、數字、- _ .（不能用 . 或 - 開頭、不能有 ..、空白、斜線、逗號、分號，最多 64 字）';
/** 同 projects.ts 的 validProject：專案名可以有空白 */
export const validProject = (n: string) => /^[\p{L}\p{N}_][\p{L}\p{N} _.-]{0,63}$/u.test(n) && !n.includes('..') && !n.endsWith(' ');
const PROJECT_RULE = '只能用中英文字、數字、空白、- _ .（不能用 . 或 - 開頭、不能有 ..、斜線、逗號、分號，最多 64 字）';

/** 秒數 → 「3 分 40 秒」 */
export function fmtDuration(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  const hh = Math.floor(s / 3600);
  const mm = Math.floor((s % 3600) / 60);
  const ss = s % 60;
  if (hh) return `${hh} 小時 ${mm} 分`;
  if (mm) return `${mm} 分 ${ss} 秒`;
  return `${ss} 秒`;
}

/** 預估的秒數 → 粗一點的「約 4 分 30 秒」：1 分內到 5 秒、10 分內到 10 秒、再久到分 */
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

/** 每秒速率 → 「23.4」 */
const fmtRate = (r: number) => (r >= 10 ? r.toFixed(0) : r.toFixed(1));
/** 步驟名去掉括號說明：「轉檔（30 fps 每 2 幀取 1）」→「轉檔」 */
const shortStep = (name: string) => name.replace(/（[^（）]*）$/, '');

/** 位元組 → 「1.2 GB」「350 MB」 */
export function fmtBytes(n: number): string {
  if (n >= 1024 ** 3) return `${(n / 1024 ** 3).toFixed(n >= 10 * 1024 ** 3 ? 0 : 1)} GB`;
  if (n >= 1024 ** 2) return `${Math.round(n / 1024 ** 2)} MB`;
  return `${Math.max(1, Math.round(n / 1024))} KB`;
}

/** 場景 ID（可能含 /）→ 網頁漫遊網址 */
export const sceneUrl = (id: string) => `/?scene=${encodeURIComponent(id)}`;
/** 遊戲版的導覽影片（/scenes 直接給檔案）；帶修改時間，重做之後不會拿到快取的舊片 */
export const tourUrl = (project: string, game: string, updated: string) =>
  `/scenes/${[project, '遊戲版', game, '導覽', 'tour.mp4'].map(encodeURIComponent).join('/')}?v=${encodeURIComponent(updated)}`;
/** 遊戲版 模型/ 裡的檔案（scene.glb、collision.glb）；帶修改時間，重建之後不會拿到快取的舊檔 */
export const gameFileUrl = (modelId: string, file: string, updated: string | null) =>
  `/scenes/${[...modelId.split('/'), file].map(encodeURIComponent).join('/')}${updated ? `?v=${encodeURIComponent(updated)}` : ''}`;
const isActive = (j: JobView) => j.status === 'queued' || j.status === 'running';
const PACK: Record<PackMode, { label: string; hint: string }> = {
  models: { label: '只帶模型', hint: '預覽、模型、合併的場景。給別人看網頁漫遊用。不含原始錄影、中間檔、map.db、工作紀錄。' },
  results: { label: '傳回成品', hint: '只帶模型＋各段的 map.db（合併要用）。在別台電腦做完模型，用這個傳回原本那台再匯入。' },
  all: { label: '連原始錄影一起', hint: '整個專案原封不動。備份、或之後要在別的地方重新生成用。' },
  remote: { label: '給別台電腦算', hint: '程式＋各段原始錄影＋「給處理的人看.txt」。給比較快的 Mac 做正式模型，那邊做完打包「傳回成品」傳回來再匯入。' },
};
/** 卡片上的工作進度用的短說法 */
const JOB_VERB: Record<JobView['kind'], string> = { build: '生成掃描版', preview: '快速預覽', merge: '接區域', tour: '做導覽影片', gamebuild: '建遊戲版', pack: '打包', import: '匯入' };

async function api<T = unknown>(url: string, body?: unknown): Promise<T> {
  const init: RequestInit =
    body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  const res = await fetch(`/api${url}`, init);
  const data = (await res.json().catch(() => ({}))) as { error?: string };
  if (!res.ok) throw new Error(data.error ?? `伺服器回 ${res.status}`);
  return data as T;
}

// ---- 空間與區域：把段、場景、遊戲版照空間分組 ----

/** 段名 → 空間名：去掉結尾的「-01」。補錄時段名打一樣的空間名，就會歸到同一個空間。 */
export const spaceOf = (segName: string) => segName.replace(/-\d+$/, '') || segName;

export interface Space {
  name: string;
  /** 這個空間的每一次錄影，新的在前 */
  takes: SegmentView[];
  game: GameView | null;
  /** 包含這個空間的區域（場景名） */
  areas: string[];
}

export interface Area {
  scene: SceneView;
  game: GameView | null;
  /** 接起來的空間，照合併順序，第一個是原點 */
  spaces: string[];
}

export interface Grouped {
  spaces: Space[];
  areas: Area[];
  /** 對不到空間或區域的遊戲版 */
  loose: GameView[];
}

/** 遊戲版先照它記的參考掃描（source）對，舊的沒記就照名字 */
export function groupProject(p: Pick<ProjectView, 'segments' | 'scenes' | 'games'>): Grouped {
  const spaceByFolder = new Map(p.segments.map((s) => [s.folder, spaceOf(s.name)]));
  const spaces = new Map<string, Space>();
  for (const s of [...p.segments].sort((a, b) => b.folder.localeCompare(a.folder))) {
    const name = spaceOf(s.name);
    if (!spaces.has(name)) spaces.set(name, { name, takes: [], game: null, areas: [] });
    spaces.get(name)!.takes.push(s);
  }
  const used = new Set<GameView>();
  const claim = (pred: (g: GameView) => boolean) => {
    const g = p.games.find((x) => !used.has(x) && pred(x)) ?? null;
    if (g) used.add(g);
    return g;
  };
  const areas = [...p.scenes]
    .sort((a, b) => (b.created ?? '').localeCompare(a.created ?? ''))
    .map((scene) => ({ scene, game: null as GameView | null, spaces: [...new Set(scene.segments.map((f) => spaceByFolder.get(f) ?? f))] }));
  for (const a of areas) {
    a.game = claim((g) => g.source === `場景/${a.scene.name}`) ?? claim((g) => !g.source && g.name === a.scene.name);
    for (const n of a.spaces) spaces.get(n)?.areas.push(a.scene.name);
  }
  for (const sp of spaces.values()) {
    sp.game = claim((g) => sp.takes.some((t) => g.source === `段/${t.folder}`)) ?? claim((g) => g.name === sp.name);
  }
  return { spaces: [...spaces.values()], areas, loose: p.games.filter((g) => !used.has(g)) };
}

/** 代表這個空間的那次錄影：有掃描版的最新一次，都沒有就最新一次 */
export const mainTake = (sp: Space) => sp.takes.find((t) => t.model.exists) ?? sp.takes[0];

const spaceKey = (name: string) => `空間/${name}`;
const areaKey = (name: string) => `區域/${name}`;

/** 工作屬於哪個空間或區域（給卡片顯示進度、詳細面板列紀錄） */
export function jobKey(j: Pick<JobView, 'kind' | 'segment' | 'name'>, g: Grouped): string | null {
  if (j.segment) {
    const sp = g.spaces.find((x) => x.takes.some((t) => t.folder === j.segment));
    return sp ? spaceKey(sp.name) : null;
  }
  if (j.kind === 'merge' && j.name) return areaKey(j.name);
  if (j.kind === 'tour' && j.name) {
    const a = g.areas.find((x) => x.game?.name === j.name);
    if (a) return areaKey(a.scene.name);
    const sp = g.spaces.find((x) => x.game?.name === j.name);
    if (sp) return spaceKey(sp.name);
  }
  return null;
}

// ---- 畫面狀態（輪詢重畫時保留） ----

type Dialog = 'project' | 'import' | 'pack' | 'record' | 'area' | 'jobs' | null;
let state: State | null = null;
const ui = {
  dialog: null as Dialog,
  /** 專案選單開著 */
  menu: false,
  /** 右邊詳細面板：「空間/自主教室」「區域/跨域合併」；也寫在網址 # 後面，重新整理不會跑掉 */
  sel: '',
  /** 錄影視窗：補錄哪個空間（空字串＝新空間） */
  recFor: '',
  newName: '',
  newNote: '',
  /** 打包：哪個專案的大小（切專案要重抓） */
  packFor: '',
  packSizes: null as Record<PackMode, number> | null,
  packMode: 'models' as PackMode,
  importPath: '',
  candidates: [] as ZipCandidate[],
  importInfo: null as ImportInfo | null,
  /** 衝突的選擇：true＝用匯入的覆蓋 */
  overwrite: {} as Record<string, boolean>,
  /** 接區域：點選的空間，照順序，第一個是原點 */
  mergeSel: [] as string[],
  mergeName: '',
  allJobs: false,
  /** 展開即時輸出的工作 */
  openLog: {} as Record<string, boolean>,
  notice: null as { text: string; error: boolean } | null,
  offline: false,
};
let noticeTimer = 0;

function notify(text: string, error = false): void {
  ui.notice = { text, error };
  clearTimeout(noticeTimer);
  noticeTimer = window.setTimeout(() => {
    ui.notice = null;
    render();
  }, 8000);
  render();
}

/** 按鈕動作：送出、成功就馬上重抓狀態，失敗跳訊息。 */
async function act(fn: () => Promise<unknown>, ok?: string): Promise<void> {
  try {
    await fn();
    if (ok) notify(ok);
    await refresh();
  } catch (e) {
    notify((e as Error).message, true);
  }
}

function openDialog(d: Dialog): void {
  ui.dialog = ui.dialog === d ? null : d;
  ui.menu = false;
  if (ui.dialog === 'pack' && state?.current) loadPackSizes(state.current);
  if (ui.dialog === 'area') {
    ui.mergeSel = [];
    ui.mergeName = '';
  }
  if (ui.dialog === 'import') {
    api<ZipCandidate[]>('/imports')
      .then((c) => {
        ui.candidates = c;
        render();
      })
      .catch(() => undefined);
  }
  render();
}

function openRecord(space: string): void {
  ui.recFor = space;
  openDialog('record');
}

function select(key: string): void {
  ui.sel = key;
  history.replaceState(null, '', key ? `#${encodeURIComponent(key)}` : location.pathname + location.search);
  render();
}

function loadPackSizes(project: string): void {
  if (ui.packFor === project && ui.packSizes) return;
  ui.packFor = project;
  ui.packSizes = null;
  api<Record<PackMode, number>>(`/projects/${encodeURIComponent(project)}/size`)
    .then((s) => {
      if (ui.packFor === project) ui.packSizes = s;
      render();
    })
    .catch((e: Error) => notify(e.message, true));
}

// ---- 小元件 ----

function tag(text: string, kind: string): HTMLElement {
  return h('span', { class: `tag tag-${kind}` }, text);
}

function bar(frac: number, kind = ''): HTMLElement {
  return h('div', { class: `bar ${kind}` }, h('div', { class: 'bar-fill', style: `width:${(Math.min(1, frac) * 100).toFixed(1)}%` }));
}

function sectionHead(title: string, sub?: string, ...right: Child[]): HTMLElement {
  return h('div', { class: 'section-head' }, h('h2', {}, title), sub ? h('span', { class: 'muted small' }, sub) : null, h('span', { class: 'grow' }), ...right);
}

/** 細線圖示 */
function icon(d: string, size = 16): SVGSVGElement {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('width', String(size));
  svg.setAttribute('height', String(size));
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '2');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  svg.setAttribute('aria-hidden', 'true');
  svg.innerHTML = d;
  return svg;
}
const ICON = {
  chevron: '<path d="M9 6l6 6-6 6"/>',
  down: '<path d="M6 9l6 6 6-6"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  rec: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3" fill="currentColor"/>',
};

/** 開新分頁的連結按鈕 */
const link = (label: string, href: string, cls = '') => h('a', { class: `button ${cls}`, href, target: '_blank' }, `${label} ↗`);

/** 狀態小格：「掃描版 好了」 */
function stage(label: string, value: string, kind: 'ok' | 'warn' | 'bad' | 'part' | 'todo'): HTMLElement {
  return h('span', { class: `stage stage-${kind}` }, h('i', {}), label, h('b', {}, value));
}

/** 每秒自己走的時間：data-since 往上數、data-until 往下數 */
const since = (ms: number) => h('span', { 'data-since': ms }, fmtDuration((Date.now() - ms) / 1000));
const until = (ms: number) => h('span', { 'data-until': ms }, fmtApprox((ms - Date.now()) / 1000));

function jobTag(j: JobView, queuePos: number): HTMLElement {
  switch (j.status) {
    case 'queued':
      return tag(queuePos > 0 ? `排隊第 ${queuePos} 個` : '排隊中', 'queued');
    case 'running':
      return tag(`進行中 ${Math.floor(j.eta.frac * 100)}%`, 'running');
    case 'done':
      return j.log?.warnings.length ? tag('完成（有警告）', 'todo') : tag('完成', 'done');
    case 'failed':
      return tag('失敗', 'failed');
    case 'interrupted':
      return tag('中斷', 'failed');
    case 'canceled':
      return tag('已取消', 'muted');
  }
}

/** 卡片與詳細面板上的一行工作進度 */
function jobStrip(j: JobView): HTMLElement {
  const run = j.status === 'running';
  return h(
    'div',
    { class: 'job' },
    h(
      'div',
      { class: 'job-row' },
      run ? h('span', { class: 'spinner sm' }) : null,
      h('span', { class: 'grow' }, run ? `${JOB_VERB[j.kind]} ${Math.floor(j.eta.frac * 100)}%` : `${JOB_VERB[j.kind]}排隊中`),
      run ? h('span', {}, '剩約 ', until(j.eta.finishAt)) : j.eta.startAt ? h('span', {}, `${fmtClock(j.eta.startAt)} 開始`) : null,
    ),
    run ? bar(j.eta.frac, 'bar-sm') : null,
  );
}

const STEP_ICON: Record<StepEta['state'], string> = { done: '✓', reused: '↺', running: '', failed: '✕', todo: '' };

function stepper(j: JobView): HTMLElement {
  const e = j.eta;
  return h(
    'ol',
    { class: 'stepper' },
    ...e.steps.map((s) => {
      let time: Child;
      if (s.state === 'done') time = fmtDuration(s.secs);
      else if (s.state === 'reused') time = s.estimated ? '會沿用' : '沿用';
      else if (s.state === 'running') time = e.stepRemaining !== null ? `剩約 ${fmtApprox(e.stepRemaining)}` : '進行中';
      else if (s.state === 'failed') time = '停在這步';
      else time = `約 ${fmtApprox(s.secs)}`;
      return h(
        'li',
        { class: `step step-${s.state}`, title: s.name },
        h('span', { class: 'step-dot' }, STEP_ICON[s.state] || String(s.n)),
        h('span', { class: 'step-text' }, h('span', { class: 'step-name' }, shortStep(s.name)), h('span', { class: 'step-time' }, time)),
      );
    }),
  );
}

// ---- 頂列：專案選單、工作、錄影 ----

function projectMenu(s: State): Child[] {
  const current = s.projects.find((p) => p.name === s.current);
  const item = (label: Child, onclick: () => void, ...rest: Child[]) => h('button', { class: 'menu-item', onclick }, label, ...rest);
  return [
    h(
      'button',
      { class: `projbtn${ui.menu ? ' on' : ''}`, 'aria-expanded': String(ui.menu), onclick: () => ((ui.menu = !ui.menu), render()) },
      current ? current.name : '選擇專案',
      icon(ICON.down, 14),
    ),
    ui.menu
      ? h(
          'div',
          { class: 'menu' },
          s.projects.length ? h('div', { class: 'menu-label' }, '切換專案') : null,
          ...s.projects.map((p) =>
            item(
              h('span', { class: 'grow' }, p.name),
              () => {
                ui.menu = false;
                if (p.name !== s.current) void act(() => api('/current', { name: p.name }), `已切換到專案「${p.name}」`);
                else render();
              },
              h('span', { class: 'muted small' }, p.name === s.current ? '目前' : `${p.segments} 段`),
            ),
          ),
          s.projects.length ? h('div', { class: 'menu-sep' }) : null,
          item('新專案…', () => openDialog('project')),
          item('匯入專案包…', () => openDialog('import')),
          s.current ? item(`打包「${s.current}」…`, () => openDialog('pack')) : null,
          h('div', { class: 'menu-sep' }),
          item('重新整理', () => ((ui.menu = false), void act(() => refresh(), '已重新整理'))),
        )
      : null,
  ];
}

/** 頂列的工作膠囊：有在跑就顯示進度，沒有就顯示最近一件做完的 */
function jobsPill(s: State): Child[] {
  const active = s.jobs.filter(isActive);
  const running = active.find((j) => j.status === 'running');
  const open = () => openDialog('jobs');
  if (active.length) {
    const head = running ?? active[active.length - 1];
    const rest = active.length - 1;
    return [
      h(
        'button',
        { class: 'pill-btn pill-running', onclick: open },
        running ? h('span', { class: 'spinner sm' }) : null,
        h('span', { class: 'ellipsis' }, running ? `${head.title} ${Math.floor(head.eta.frac * 100)}%` : `${head.title} 排隊中`),
        rest ? h('span', { class: 'pill-sub' }, `・還有 ${rest} 個排隊`) : null,
      ),
    ];
  }
  const last = s.jobs.find((j) => j.project === s.current);
  if (!last) return [h('button', { class: 'pill-btn', onclick: open }, '工作紀錄')];
  const failed = last.status === 'failed' || last.status === 'interrupted';
  return [
    h(
      'button',
      { class: `pill-btn${failed ? ' pill-failed' : ''}`, onclick: open, title: '工作紀錄' },
      h('span', { class: 'ellipsis' }, last.title),
      jobTag(last, 0),
    ),
  ];
}

function projectNameWarning(name: string, s: State): string {
  if (!name) return '';
  if (!validProject(name)) return `專案名${PROJECT_RULE}`;
  if (s.projects.some((p) => p.name === name)) return `已經有專案「${name}」`;
  return '';
}

function projectForm(s: State, onDone?: () => void): HTMLElement {
  const warn = h('div', { class: 'warn small' }, projectNameWarning(ui.newName, s));
  const submit = () => {
    const name = ui.newName.trim();
    const problem = name ? projectNameWarning(name, s) : '要先取專案名';
    if (problem) return notify(problem, true);
    void act(async () => {
      await api('/projects', { name, note: ui.newNote });
      ui.newName = ui.newNote = '';
      ui.dialog = null;
      onDone?.();
    }, `已建立專案「${name}」，並切換過去`);
  };
  const onkeydown = (e: KeyboardEvent) => {
    if (e.key === 'Enter') submit();
  };
  const name = h('input', {
    value: ui.newName,
    maxlength: 64,
    placeholder: '例如：學校',
    onkeydown,
    oninput: (e: Event) => {
      ui.newName = (e.target as HTMLInputElement).value.trim();
      warn.textContent = projectNameWarning(ui.newName, s);
    },
  });
  const note = h('input', {
    value: ui.newNote,
    maxlength: 200,
    placeholder: '（可以不填）',
    onkeydown,
    oninput: (e: Event) => {
      ui.newNote = (e.target as HTMLInputElement).value;
    },
  });
  return h(
    'div',
    { class: 'form-block' },
    h('div', { class: 'form-row' }, h('label', { class: 'field-label' }, '專案名', name), h('label', { class: 'field-label' }, '備註', note), h('button', { class: 'primary', onclick: submit }, '建立')),
    warn,
    h('div', { class: 'muted small' }, '一個專案＝一個資料夾（data/projects/<專案名>/），整包複製就能帶走。錄影、模型、合併的場景都放在裡面。'),
  );
}

function closeButton(): HTMLElement {
  return h('button', { class: 'ghost icon-only', 'aria-label': '關閉', onclick: () => openDialog(null) }, icon(ICON.close, 18));
}

function modalHead(title: string): HTMLElement {
  return h('div', { class: 'modal-head' }, h('h2', { class: 'grow' }, title), closeButton());
}

function packDialog(s: State): Child[] {
  if (!s.current) return [];
  const project = s.current;
  const sizes = ui.packFor === project ? ui.packSizes : null;
  const option = (mode: PackMode) =>
    h(
      'label',
      { class: `check option${ui.packMode === mode ? ' on' : ''}` },
      h('input', {
        type: 'radio',
        name: 'pack-mode',
        checked: ui.packMode === mode,
        onchange: () => {
          ui.packMode = mode;
          render();
        },
      }),
      h('span', { class: 'grow' }, h('strong', {}, PACK[mode].label), h('div', { class: 'muted small' }, PACK[mode].hint)),
      h('span', { class: 'mono small' }, sizes ? `約 ${fmtBytes(sizes[mode])}` : '計算中…'),
    );
  const submit = () =>
    act(async () => {
      await api('/jobs', { kind: 'pack', project, mode: ui.packMode });
      ui.dialog = null;
    }, `已排入：打包「${project}」（${PACK[ui.packMode].label}），做完在頂列的工作紀錄`);
  return [
    modalHead(`打包專案「${project}」`),
    h('p', { class: 'muted small' }, '做成一個 zip 放在 data/exports/。會排進佇列，輪到才開始（打包時不會同時生成）。大小是打包前的估計，貼圖與深度圖本來就壓過，zip 不會小多少。'),
    h('div', { class: 'pick' }, option('models'), option('results'), option('all'), option('remote')),
    h('div', { class: 'buttons' }, h('button', { class: 'primary', onclick: submit }, '開始打包')),
  ];
}

function inspect(zip: string): void {
  ui.importPath = zip;
  ui.importInfo = null;
  void act(async () => {
    ui.importInfo = await api<ImportInfo>('/imports/inspect', { zip });
    ui.overwrite = {};
  });
}

function importDialog(): Child[] {
  const info = ui.importInfo;
  const input = h('input', {
    class: 'wide',
    value: ui.importPath,
    placeholder: '/Users/…/Downloads/學校-20261019-1200.zip',
    oninput: (e: Event) => {
      ui.importPath = (e.target as HTMLInputElement).value.trim();
    },
    onkeydown: (e: KeyboardEvent) => {
      if (e.key === 'Enter' && ui.importPath) inspect(ui.importPath);
    },
  });
  const choose = (c: string, over: boolean) => {
    ui.overwrite[c] = over;
    render();
  };
  const submit = () => {
    if (!info) return;
    const overwrite = info.conflicts.filter((c) => ui.overwrite[c]);
    void act(async () => {
      await api('/jobs', { kind: 'import', zip: info.zip, overwrite });
      ui.dialog = null;
      ui.importInfo = null;
      ui.importPath = '';
    }, `已排入：匯入「${info.project}」`);
  };
  return [
    modalHead('匯入專案包'),
    h('p', { class: 'muted small' }, '「只帶模型」或「連原始錄影」打包出來的 zip（例如別台電腦做完傳回來的）。貼上 zip 的完整路徑（在 Finder 選檔案按 ⌥⌘C 可以拷貝路徑），或點下面的檔案。'),
    h('div', { class: 'form-row' }, input, h('button', { class: 'primary', onclick: () => ui.importPath && inspect(ui.importPath), disabled: !ui.importPath }, '檢查')),
    ui.candidates.length
      ? h(
          'div',
          { class: 'pick zips' },
          ...ui.candidates.map((c) =>
            h(
              'button',
              { class: `ghost zip${ui.importPath === c.path ? ' on' : ''}`, onclick: () => inspect(c.path), title: c.path },
              h('span', { class: 'grow ellipsis' }, c.name),
              h('span', { class: 'muted small' }, `${c.where}・${fmtBytes(c.bytes)}・${fmtTime(c.modified)}`),
            ),
          ),
        )
      : h('p', { class: 'muted small' }, 'data/exports/ 與「下載」裡沒有 .zip。'),
    info ? importSummary(info, choose, submit) : null,
  ];
}

function importSummary(info: ImportInfo, choose: (c: string, over: boolean) => void, submit: () => void): HTMLElement {
  const kind = info.kind === 'all' ? '連原始錄影' : '不含原始錄影';
  const list = (title: string, items: string[], cls = '') =>
    items.length ? h('div', {}, h('div', { class: 'panel-title' }, `${title}（${items.length}）`), h('ul', { class: `paths ${cls}` }, ...items.map((i) => h('li', {}, i)))) : null;
  const bulk = (over: boolean) =>
    h(
      'button',
      {
        class: 'ghost',
        onclick: () => {
          for (const c of info.conflicts) ui.overwrite[c] = over;
          render();
        },
      },
      over ? '全部用匯入的覆蓋' : '全部保留本地',
    );
  return h(
    'div',
    { class: 'form' },
    h(
      'div',
      { class: 'form-title' },
      `專案「${info.project}」・${kind}・${info.segments.length} 段、${info.scenes.length} 個場景・${fmtBytes(info.bytes)}`,
    ),
    info.fresh
      ? h('p', { class: 'small' }, '本地還沒有這個專案：會整個建立（不帶別台電腦的工作紀錄）。')
      : h('p', { class: 'small' }, '本地已經有這個專案：逐段合併。本地沒有的搬進去；兩邊都有的，下面選要保留哪一份。'),
    list('會搬進去', info.adds),
    list('原始錄影本地已經有，沿用本地', info.skips),
    info.conflicts.length
      ? h(
          'div',
          {},
          h('div', { class: 'row' }, h('div', { class: 'panel-title grow' }, `兩邊都有（${info.conflicts.length}）`), bulk(false), bulk(true)),
          h(
            'ul',
            { class: 'conflicts' },
            ...info.conflicts.map((c) =>
              h(
                'li',
                {},
                h('span', { class: 'grow mono small' }, c),
                h('label', { class: 'radio' }, h('input', { type: 'radio', name: `c-${c}`, checked: !ui.overwrite[c], onchange: () => choose(c, false) }), '保留本地'),
                h('label', { class: 'radio' }, h('input', { type: 'radio', name: `c-${c}`, checked: Boolean(ui.overwrite[c]), onchange: () => choose(c, true) }), '用匯入的覆蓋'),
              ),
            ),
          ),
        )
      : null,
    !info.fresh && !info.adds.length && !info.conflicts.some((c) => ui.overwrite[c])
      ? h('div', { class: 'warn small' }, '照目前的選擇，這次匯入不會改到任何東西。')
      : null,
    h('div', { class: 'buttons' }, h('button', { class: 'primary', onclick: submit }, '開始匯入'), h('span', { class: 'muted small' }, '會排進佇列；先解壓到暫存資料夾再搬，失敗不會留下半成品。')),
  );
}

/** 錄影：相機自檢、開始錄影。都是開終端機跑 .command（要 sudo 與鍵盤互動）。 */
function recordDialog(s: State): Child[] {
  const again = ui.recFor;
  const launch = (which: string, label: string, hint: string, primary = false) =>
    h(
      'button',
      {
        class: `action${primary ? ' primary' : ''}`,
        onclick: () => {
          if (which === 'record' && !s.current) return notify('還沒有選專案：先在專案選單建立或選擇專案，再開始錄影', true);
          ui.dialog = null;
          void act(() => api(`/launch/${which}`, {}), `已開終端機視窗跑「${label}」：在那個視窗輸入電腦密碼後開始。`);
        },
      },
      h('span', { class: 'action-title' }, label),
      h('span', { class: 'action-hint' }, hint),
    );
  return [
    modalHead(again ? `補錄「${again}」` : '錄新空間'),
    h(
      'p',
      { class: 'muted small' },
      !s.current
        ? '還沒有選專案：錄影前先在專案選單建立或選擇專案。'
        : again
          ? `錄進專案「${s.current}」。終端機問段名時打「${again}」，錄完會歸到這個空間。`
          : `錄進專案「${s.current}」。終端機問段名時打空間名（例如「圖書館」），錄完這裡會多一個空間；打已經有的空間名就是補錄。`,
    ),
    h('div', { class: 'launches' }, launch('doctor', '相機自檢', '出發前跑，全部 [PASS] 才出發'), launch('record', '開始錄影', '開終端機、輸入電腦密碼後開始', true)),
    h('p', { class: 'muted small' }, '錄完回來，先「快速預覽」看哪裡沒掃到，沒問題再「生成掃描版」。'),
  ];
}

/** 預設區域名：各空間名接起來，換掉不能用的字 */
export function suggestMergeName(names: string[]): string {
  const n = names.join('-').replace(/[^\p{L}\p{N}_.-]/gu, '_').replace(/\.{2,}/g, '.').replace(/^[.-]+/, '').slice(0, 64);
  return validName(n) ? n : '合併';
}

/** 接一個新區域：依序點空間（要有掃描版），第一個是原點 */
function areaDialog(p: ProjectView, g: Grouped): Child[] {
  const ready = g.spaces.map((sp) => ({ sp, take: sp.takes.find((t) => t.mergeable) })).filter((x) => x.take);
  const folderOf = new Map(ready.map((x) => [x.sp.name, x.take!.folder]));
  ui.mergeSel = ui.mergeSel.filter((n) => folderOf.has(n));
  const sel = ui.mergeSel;
  const suggested = suggestMergeName(sel);
  const name = ui.mergeName || suggested;
  const sceneWarn = (n: string) =>
    !validName(n) ? `區域名${NAME_RULE}` : p.scenes.some((x) => x.name === n && x.model.exists) ? `已經有區域「${n}」：換個名字，或在那個區域「刪掉重接」` : '';
  const warn = h('div', { class: 'warn small' }, sel.length >= 2 ? sceneWarn(name) : '');
  const submit = () => {
    const n = ui.mergeName || suggested;
    if (sel.length < 2) return notify('至少要選兩個空間', true);
    const problem = sceneWarn(n);
    if (problem) return notify(problem, true);
    void act(async () => {
      await api('/jobs', { kind: 'merge', project: p.name, name: n, segments: sel.map((x) => folderOf.get(x)!) });
      ui.mergeSel = [];
      ui.mergeName = '';
      ui.dialog = null;
      select(areaKey(n));
    }, `已排入：接區域「${n}」`);
  };
  return [
    modalHead('接一個新區域'),
    h('p', { class: 'muted small' }, '照點的順序接，第一個是座標原點。相鄰的空間要有重疊的地方才接得起來。只列出已經有掃描版的空間（用最新一次有掃描版的錄影）。'),
    ready.length
      ? h(
          'div',
          { class: 'pick' },
          ...ready.map(({ sp, take }) => {
            const i = sel.indexOf(sp.name);
            return h(
              'button',
              {
                class: `pick-item${i >= 0 ? ' on' : ''}`,
                onclick: () => {
                  ui.mergeSel = i >= 0 ? sel.filter((x) => x !== sp.name) : [...sel, sp.name];
                  render();
                },
              },
              h('span', { class: 'pick-num' }, i >= 0 ? String(i + 1) : ''),
              h('span', { class: 'grow' }, sp.name, sp.takes.length > 1 ? h('span', { class: 'muted small' }, `（${take!.name}）`) : null),
              i === 0 ? tag('原點', 'running') : null,
            );
          }),
        )
      : h('p', { class: 'empty' }, '還沒有空間做好掃描版。'),
    h(
      'div',
      { class: 'form-row' },
      h(
        'label',
        { class: 'field-label' },
        '區域名',
        h('input', {
          value: sel.length >= 2 ? name : '',
          maxlength: 64,
          placeholder: '至少選兩個空間',
          disabled: sel.length < 2,
          oninput: (e: Event) => {
            ui.mergeName = (e.target as HTMLInputElement).value.trim();
            warn.textContent = sceneWarn(ui.mergeName || suggested);
          },
          onkeydown: (e: KeyboardEvent) => {
            if (e.key === 'Enter') submit();
          },
        }),
      ),
      h('button', { class: 'primary', onclick: submit, disabled: sel.length < 2 }, '開始接'),
    ),
    warn,
  ];
}

/** 工作抽屜：進行中、排隊、這個專案做完的 */
function jobsDrawer(s: State): Child[] {
  const active = s.jobs.filter(isActive).reverse(); // 舊的在前＝執行順序
  const running = active.filter((j) => j.status === 'running');
  const queued = active.filter((j) => j.status === 'queued');
  const finished = s.jobs.filter((j) => !isActive(j) && j.project === s.current);
  const shown = ui.allJobs ? finished : finished.slice(0, 8);
  const last = active.length ? active[active.length - 1].eta.finishAt : 0;
  return [
    modalHead('工作'),
    h('p', { class: 'muted small' }, active.length ? `一次只跑一個（很吃 CPU 和記憶體）。全部約 ${fmtClock(last)} 做完。` : '現在沒有在跑的工作。'),
    ...running.map(runningCard),
    active.length && !running.length ? h('p', { class: 'muted small' }, '排隊中的工作要等管理頁開著才會開始。') : null,
    queued.length
      ? h('div', { class: 'panel queue' }, h('div', { class: 'panel-title' }, '排隊'), ...queued.map((j, i) => queuedRow(j, i + 1 + running.length)))
      : null,
    sectionHead(
      '紀錄',
      finished.length ? `${s.current}/工作紀錄・${finished.length} 筆` : undefined,
      finished.length > 8
        ? h(
            'button',
            {
              class: 'ghost',
              onclick: () => {
                ui.allJobs = !ui.allJobs;
                render();
              },
            },
            ui.allJobs ? '只看最近' : '顯示全部',
          )
        : null,
    ),
    finished.length ? h('div', { class: 'panel list' }, ...shown.map(historyRow)) : h('p', { class: 'empty' }, '這個專案還沒有做完的工作。'),
  ];
}

function dialogSection(s: State, g: Grouped | null): Child[] {
  let body: Child[] = [];
  if (ui.dialog === 'project') body = [modalHead('新專案'), projectForm(s)];
  else if (ui.dialog === 'pack') body = packDialog(s);
  else if (ui.dialog === 'import') body = importDialog();
  else if (ui.dialog === 'record') body = recordDialog(s);
  else if (ui.dialog === 'area' && s.project && g) body = areaDialog(s.project, g);
  else if (ui.dialog === 'jobs') body = jobsDrawer(s);
  if (!body.length) return [];
  const overlay = h(
    'div',
    {
      class: 'overlay',
      onclick: (e: Event) => {
        if (e.target === overlay) openDialog(null);
      },
    },
    h('div', { class: ui.dialog === 'jobs' ? 'drawer' : 'modal', role: 'dialog' }, ...body),
  );
  return [overlay];
}

/** 還沒有選專案：列出專案讓人點，或建一個 */
function noProjectSection(s: State): Child[] {
  if (s.current) return [];
  return [
    h(
      'div',
      { class: 'panel start' },
      h('h2', {}, s.projects.length ? '先選一個專案' : '先建立一個專案'),
      h('p', { class: 'muted small' }, '錄影、生成的模型、合併的區域都放在專案裡。錄影會錄進目前選的專案。'),
      s.projects.length
        ? h(
            'div',
            { class: 'pick' },
            ...s.projects.map((p) =>
              h(
                'button',
                { class: 'ghost zip', onclick: () => act(() => api('/current', { name: p.name }), `已切換到專案「${p.name}」`) },
                h('strong', { class: 'grow' }, p.name),
                h('span', { class: 'muted small' }, [`${p.segments} 段`, `${p.scenes} 個區域`, p.note].filter(Boolean).join('・')),
              ),
            ),
          )
        : null,
      h('div', { class: 'panel-title' }, '新專案'),
      projectForm(s),
    ),
  ];
}

// ---- 工作 ----

function failureBox(j: JobView): Child[] {
  const l = j.log;
  if (j.status === 'interrupted') {
    return [h('p', { class: 'reason' }, '中斷：伺服器回來時這個工作已經不在跑了（電腦重開、被強制結束…）。輸出可能只做了一半，再跑一次會先問要不要刪掉舊的。')];
  }
  if (l?.existing?.length) {
    const paths = l.existing;
    return [
      h('p', { class: 'reason' }, '輸出已經存在，腳本沒有動它們。要重做得先刪掉這些：'),
      h('ul', { class: 'paths' }, ...paths.map((p) => h('li', {}, p))),
      h(
        'div',
        { class: 'buttons' },
        h(
          'button',
          {
            class: 'danger',
            onclick: () => {
              if (!confirm(`確定刪掉這些再重做？刪了就回不來：\n\n${paths.join('\n')}`)) return;
              void act(() => api(`/jobs/${j.id}/redo`, {}), `已刪掉舊的輸出，重新排入${j.title}`);
            },
          },
          '刪掉舊的再重做',
        ),
      ),
    ];
  }
  const reason = l?.failure ?? l?.tail[l.tail.length - 1] ?? '沒有輸出';
  return [h('p', { class: 'reason' }, `失敗：${reason}${j.exitCode !== undefined ? `（結束碼 ${j.exitCode}）` : ''}`)];
}

/** 再排一次同樣的工作要送的內容 */
function retrySpec(j: JobView): unknown {
  switch (j.kind) {
    case 'merge':
      return { kind: 'merge', project: j.project, name: j.name, segments: j.segments };
    case 'pack':
      return { kind: 'pack', project: j.project, mode: j.pack?.mode };
    case 'import':
      return { kind: 'import', zip: j.import?.zip, overwrite: j.import?.overwrite ?? [] };
    case 'tour':
      return { kind: 'tour', project: j.project, name: j.name };
    case 'gamebuild':
      return { kind: 'gamebuild', project: j.project, name: j.name };
    default:
      return { kind: j.kind, project: j.project, segment: j.segment };
  }
}

function logToggle(j: JobView): HTMLElement | null {
  if (!j.log?.tail.length) return null;
  return h(
    'button',
    {
      class: 'ghost',
      onclick: () => {
        ui.openLog[j.id] = !ui.openLog[j.id];
        render();
      },
    },
    ui.openLog[j.id] ? '收起輸出' : '即時輸出',
  );
}

function logTail(j: JobView): HTMLElement | null {
  if (!ui.openLog[j.id] || !j.log?.tail.length) return null;
  const pre = h('pre', { class: 'tail' }, j.log.tail.join('\n'));
  queueMicrotask(() => (pre.scrollTop = pre.scrollHeight));
  return pre;
}

function extras(j: JobView): Child[] {
  return [
    j.log?.warnings.length ? h('ul', { class: 'warnings' }, ...j.log.warnings.map((w) => h('li', {}, `警告：${w}`))) : null,
    j.log?.notes.length ? h('div', { class: 'notes' }, ...j.log.notes.map((n) => h('div', {}, n))) : null,
  ];
}

/** 進行中的工作：大進度條、預計完成時間、步驟、目前這一步的速率 */
function runningCard(j: JobView): HTMLElement {
  const e = j.eta;
  const sub = j.log?.sub;
  const cur = e.steps.find((s) => s.state === 'running');
  const pct = Math.floor(e.frac * 100);
  const started = j.started ? Date.parse(j.started) : null;
  const basis = e.overdue ? '這一步比平常久，剩餘時間只是猜的' : e.basis === 'rate' ? '依即時速率推算' : '依之前的工作按大小推估';
  return h(
    'div',
    { class: 'panel now' },
    h(
      'div',
      { class: 'now-head' },
      h('span', { class: 'spinner' }),
      h('div', { class: 'grow' }, h('div', { class: 'now-title' }, j.title), h('div', { class: 'muted small' }, j.from)),
      h(
        'button',
        {
          class: 'danger',
          onclick: () => {
            if (confirm(`停止${j.title}？做到一半的輸出會留著，重做時要先刪掉。`)) void act(() => api(`/jobs/${j.id}/cancel`, {}), '已停止');
          },
        },
        '停止',
      ),
    ),
    h(
      'div',
      { class: 'now-stats' },
      h('div', { class: 'big' }, `${pct}`, h('span', { class: 'big-unit' }, '%')),
      h(
        'div',
        { class: 'stat' },
        h('div', { class: 'stat-label' }, '預計剩下'),
        h('div', { class: 'stat-value' }, '約 ', until(e.finishAt)),
        h('div', { class: 'stat-sub' }, `${fmtClock(e.finishAt)} 左右完成`),
      ),
      h(
        'div',
        { class: 'stat' },
        h('div', { class: 'stat-label' }, '已經過'),
        h('div', { class: 'stat-value' }, started ? since(started) : '—'),
        h('div', { class: 'stat-sub' }, started ? `${fmtClock(started)} 開始` : ''),
      ),
      h(
        'div',
        { class: 'stat' },
        h('div', { class: 'stat-label' }, '速率'),
        h('div', { class: 'stat-value' }, e.rate ? `${fmtRate(e.rate.perSec)} ${e.rate.unit}/秒` : '—'),
        h('div', { class: 'stat-sub' }, e.rate ? '最近一分鐘' : '這一步沒有數字可量'),
      ),
    ),
    bar(e.frac, 'bar-lg'),
    stepper(j),
    cur
      ? h(
          'div',
          { class: 'current' },
          h(
            'div',
            { class: 'row' },
            h('strong', {}, `第 ${cur.n}/${e.steps.length} 步：${cur.name}`),
            h('span', { class: 'grow' }),
            sub && sub.of > 0 ? h('span', { class: 'mono small' }, `${sub.n.toLocaleString()} / ${sub.of.toLocaleString()}`) : null,
          ),
          bar(e.stepFrac ?? 0, 'bar-sm'),
          h(
            'div',
            { class: 'muted small' },
            e.stepRemaining !== null ? `這一步剩約 ${fmtApprox(e.stepRemaining)}・` : '',
            basis,
          ),
        )
      : h('div', { class: 'current muted small' }, j.log ? '步驟之間的檢查…' : '剛開始，還沒有輸出'),
    ...extras(j),
    h('div', { class: 'buttons' }, logToggle(j), h('a', { class: 'button ghost', href: `/api/jobs/${j.id}/log`, target: '_blank' }, '完整 log ↗')),
    logTail(j),
  );
}

/** 排隊中：預計什麼時候開始、做多久 */
function queuedRow(j: JobView, pos: number): HTMLElement {
  const e = j.eta;
  return h(
    'div',
    { class: 'qrow' },
    h('span', { class: 'qpos' }, String(pos)),
    h('div', { class: 'grow' }, h('div', {}, h('strong', {}, j.title)), h('div', { class: 'muted small' }, j.from)),
    h(
      'div',
      { class: 'qtime small' },
      h('div', {}, `約 ${fmtApprox(e.remaining)}`),
      h('div', { class: 'muted' }, e.startAt ? `${fmtClock(e.startAt)} 開始 → ${fmtClock(e.finishAt)} 完成` : ''),
    ),
    h('button', { onclick: () => act(() => api(`/jobs/${j.id}/cancel`, {}), '已取消') }, '取消'),
  );
}

/** 結束的工作：一行一個；失敗的展開原因 */
function historyRow(j: JobView): HTMLElement {
  const failed = j.status === 'failed' || j.status === 'interrupted';
  const st = j.started ? Date.parse(j.started) : null;
  const en = j.finished ? Date.parse(j.finished) : null;
  const icon = { done: '✓', failed: '✕', interrupted: '!', canceled: '–', queued: '', running: '' }[j.status];
  const out = j.output;
  return h(
    'div',
    { class: `hrow hrow-${j.status}${j.log?.warnings.length ? ' hrow-warn' : ''}` },
    h(
      'div',
      { class: 'row' },
      h('span', { class: 'hicon' }, icon),
      h('div', { class: 'grow' }, h('strong', {}, j.title), ' ', jobTag(j, 0)),
      h('span', { class: 'muted small' }, [st && en ? fmtDuration((en - st) / 1000) : '', fmtTime(j.finished ?? j.created)].filter(Boolean).join('・')),
    ),
    failed ? h('div', { class: 'hbody' }, h('div', { class: 'muted small' }, j.from), stepper(j), ...failureBox(j)) : null,
    j.status === 'done' ? h('div', { class: 'hbody' }, out ? h('div', { class: 'mono small out' }, `${out.path}（${fmtBytes(out.bytes)}）`) : null, ...extras(j)) : null,
    h(
      'div',
      { class: 'buttons' },
      j.sceneId ? h('a', { class: 'button primary', href: sceneUrl(j.sceneId), target: '_blank' }, '開啟漫遊 ↗') : null,
      out ? h('button', { class: 'primary', onclick: () => act(() => api(`/jobs/${j.id}/reveal`, {})) }, '在 Finder 顯示') : null,
      (failed || j.status === 'canceled') && !j.log?.existing?.length
        ? h('button', { onclick: () => act(() => api('/jobs', retrySpec(j)), `已重新排入${j.title}`) }, '再跑一次')
        : null,
      failed ? logToggle(j) : null,
      j.started ? h('a', { class: 'button ghost', href: `/api/jobs/${j.id}/log`, target: '_blank' }, '完整 log ↗') : null,
    ),
    failed ? logTail(j) : null,
  );
}

// ---- 空間的動作 ----

function enqueue(p: ProjectView, t: SegmentView, kind: 'preview' | 'build'): Promise<void> {
  return act(() => api('/jobs', { kind, project: p.name, segment: t.folder }), `已排入：${kind === 'preview' ? '快速預覽' : '生成掃描版'}「${t.name}」`);
}

/** 生成掃描版／快速預覽的按鈕，帶預估時間 */
function startButton(p: ProjectView, t: SegmentView, kind: 'preview' | 'build', busy: boolean, primary: boolean): HTMLElement {
  const est = kind === 'preview' ? t.estimate.preview : t.estimate.build;
  return h(
    'button',
    { class: primary ? 'primary' : '', onclick: () => enqueue(p, t, kind), disabled: busy || !t.valid },
    kind === 'preview' ? '快速預覽' : '生成掃描版',
    h('span', { class: 'btn-sub' }, `約 ${fmtApprox(est)}`),
  );
}

/** 「刪掉重做」：先確認，只刪那一次錄影的 預覽/ 或 模型/，刪完重新排 */
function rebuildButton(p: ProjectView, t: SegmentView, kind: 'preview' | 'build', busy: boolean): HTMLElement {
  const what = kind === 'preview' ? '預覽' : '掃描版';
  const dir = kind === 'preview' ? '預覽' : '模型';
  return h(
    'button',
    {
      class: 'ghost danger',
      disabled: busy,
      onclick: () => {
        if (!confirm(`刪掉「${t.name}」的${what}（段/${t.folder}/${dir}/）再重做？\n刪了就回不來。原始錄影、map.db、遊戲版不會動。`)) return;
        void act(() => api('/rebuild', { project: p.name, segment: t.folder, kind }), `已刪掉舊的${what}，重新排入`);
      },
    },
    kind === 'preview' ? '重做預覽' : '重新生成',
  );
}

/** 畫佈局頁（沒掃描的空間自己畫）；有 drawing.json 的遊戲版才給 */
const drawLink = (p: ProjectView, game: GameView): Child =>
  game.hasDrawing ? link('畫佈局', `/draw.html?project=${encodeURIComponent(p.name)}&game=${encodeURIComponent(game.name)}`) : null;

function tourButton(p: ProjectView, game: GameView, busy: boolean): HTMLElement {
  return h(
    'button',
    { disabled: busy, onclick: () => act(() => api('/jobs', { kind: 'tour', project: p.name, name: game.name }), `已排入：導覽影片「${game.name}」`) },
    game.tour ? '重做導覽影片' : '做導覽影片',
  );
}

/** 空間的主要動作：卡片上和詳細面板頂端共用 */
function spaceOpens(p: ProjectView, sp: Space, g: Grouped, active: JobView[], full: boolean): Child[] {
  const t = mainTake(sp);
  const game = sp.game;
  const busy = (kind: string) => active.some((j) => j.kind === kind);
  const host = game?.module ? g.areas.find((a) => a.game && game.usedBy.includes(a.game.name)) : undefined;
  if (game?.model.exists) {
    return [
      link('開啟遊戲版', sceneUrl(game.model.id), 'primary'),
      t.model.exists ? link(full ? '開啟掃描版' : '掃描版', sceneUrl(t.model.id)) : null,
      full && game.tour ? link('看導覽影片', tourUrl(p.name, game.name, game.tour)) : null,
    ];
  }
  if (t.model.exists) {
    return [
      link('開啟掃描版', sceneUrl(t.model.id), 'primary'),
      host ? h('button', { onclick: () => select(areaKey(host.scene.name)) }, '看區域遊戲版') : null,
    ];
  }
  if (!t.valid) return [];
  return [
    t.model.dir ? null : startButton(p, t, 'build', busy('build'), true),
    t.preview.exists ? link('開啟預覽', sceneUrl(t.preview.id)) : t.preview.dir ? null : startButton(p, t, 'preview', busy('preview'), false),
  ];
}

function spaceStages(sp: Space, active: JobView[]): HTMLElement[] {
  const t = mainTake(sp);
  const valid = sp.takes.some((x) => x.valid);
  const scan = active.some((j) => j.kind === 'build')
    ? stage('掃描版', '生成中', 'part')
    : t.model.exists
      ? stage('掃描版', t.model.warnings.length ? '有警告' : '好了', t.model.warnings.length ? 'warn' : 'ok')
      : t.model.dir
        ? stage('掃描版', '沒做完', 'bad')
        : t.preview.exists
          ? stage('掃描版', '只有預覽', 'part')
          : stage('掃描版', '未生成', 'todo');
  const game = sp.game;
  const gameStage = game?.model.exists
    ? stage('遊戲版', '好了', 'ok')
    : game?.module && game.usedBy.length
      ? stage('遊戲版', '在區域裡', 'part')
      : stage('遊戲版', game ? '還沒建好' : '還沒有', 'todo');
  return [stage('錄影', valid ? `${sp.takes.length} 次` : '不完整', valid ? 'ok' : 'bad'), scan, gameStage];
}

/** 空間所有該注意的事：警告、錄影錯誤、沒錄完 */
function spaceWarnings(sp: Space): string[] {
  const multi = sp.takes.length > 1;
  return sp.takes.flatMap((t) => {
    const who = multi ? `${t.name}：` : '';
    return [
      ...t.model.warnings.map((w) => `${who}掃描版：${w}`),
      ...t.preview.warnings.map((w) => `${who}預覽：${w}`),
      t.error ? `${who}錄影時的錯誤：${t.error}` : '',
      t.valid ? '' : `${who}沒有 raw/frames.csv：錄影沒有正常結束（或還在錄），不能生成。`,
    ].filter(Boolean);
  });
}

// ---- 卡片 ----

function cardTop(key: string, name: string, ...badges: Child[]): HTMLElement {
  return h('div', { class: 'card-top' }, h('button', { class: 'card-name', onclick: () => select(key) }, name, icon(ICON.chevron)), ...badges);
}

function spaceCard(p: ProjectView, sp: Space, g: Grouped, active: JobView[]): HTMLElement {
  const key = spaceKey(sp.name);
  const warns = spaceWarnings(sp).length;
  return h(
    'article',
    { class: `card${ui.sel === key ? ' sel' : ''}` },
    cardTop(key, sp.name, warns ? tag(`${warns} 個警告`, 'todo') : null),
    h('div', { class: 'stages' }, ...spaceStages(sp, active)),
    ...active.slice(0, 1).map(jobStrip),
    h('div', { class: 'card-actions' }, ...spaceOpens(p, sp, g, active, false)),
  );
}

function areaStages(a: Area, active: JobView[]): HTMLElement[] {
  const m = a.scene.model;
  const scan = active.some((j) => j.kind === 'merge')
    ? stage('掃描版', '接合中', 'part')
    : m.exists
      ? stage('掃描版', m.warnings.length ? '有警告' : '好了', m.warnings.length ? 'warn' : 'ok')
      : stage('掃描版', '沒做完', 'bad');
  const game = a.game;
  const tour = active.some((j) => j.kind === 'tour') ? stage('導覽影片', '製作中', 'part') : game?.tour ? stage('導覽影片', '有', 'ok') : stage('導覽影片', '沒有', 'todo');
  return [scan, game?.model.exists ? stage('遊戲版', '好了', 'ok') : stage('遊戲版', '還沒有', 'todo'), game?.model.exists ? tour : null].filter(
    (x): x is HTMLElement => x !== null,
  );
}

function spaceChips(names: string[], arrows: boolean): HTMLElement {
  return h(
    'div',
    { class: 'chips' },
    ...names.flatMap((n, i) => [
      arrows && i ? h('span', { class: 'arrow' }, '→') : null,
      h('button', { class: 'chip', onclick: () => select(spaceKey(n)) }, n, arrows && i === 0 ? h('em', {}, '原點') : null),
    ]),
  );
}

function areaOpens(p: ProjectView, a: Area, full: boolean): Child[] {
  const game = a.game;
  const m = a.scene.model;
  return [
    game?.model.exists ? link('開啟遊戲版', sceneUrl(game.model.id), 'primary') : null,
    m.exists ? link(full || !game?.model.exists ? '開啟掃描版' : '掃描版', sceneUrl(m.id), game?.model.exists ? '' : 'primary') : null,
    full && game?.tour ? link('看導覽影片', tourUrl(p.name, game.name, game.tour)) : null,
    full && game ? drawLink(p, game) : null,
  ];
}

function areaCard(p: ProjectView, a: Area, active: JobView[]): HTMLElement {
  const key = areaKey(a.scene.name);
  return h(
    'article',
    { class: `card${ui.sel === key ? ' sel' : ''}` },
    cardTop(key, a.scene.name, a.scene.model.warnings.length ? tag('有警告', 'todo') : null),
    spaceChips(a.spaces, true),
    h('div', { class: 'stages' }, ...areaStages(a, active)),
    ...active.slice(0, 1).map(jobStrip),
    h('div', { class: 'card-actions' }, ...areaOpens(p, a, false)),
  );
}

function mainSection(s: State, p: ProjectView, g: Grouped, activeBy: Map<string, JobView[]>): Child[] {
  const busy = new Set(s.jobs.filter((j) => isActive(j) && j.kind === 'build' && j.project === p.name).map((j) => j.segment));
  const todo = p.segments.filter((x) => x.valid && !x.model.exists && !busy.has(x.folder));
  const total = todo.reduce((a, x) => a + x.estimate.build, 0);
  const all = todo.length
    ? h(
        'button',
        {
          title: '還沒有掃描版的錄影全部排進佇列，一次跑一個',
          onclick: () => {
            if (!confirm(`把 ${todo.length} 次錄影排進佇列生成掃描版？一次跑一個，全部約 ${fmtApprox(total)}。`)) return;
            void act(() => api('/build-all', { project: p.name }), `已排入 ${todo.length} 個`);
          },
        },
        '全部生成掃描版',
        h('span', { class: 'btn-sub' }, `${todo.length} 個・約 ${fmtApprox(total)}`),
      )
    : null;
  const note = s.projects.find((x) => x.name === p.name)?.note;
  const loose = sortGames(g.loose);
  return [
    h(
      'div',
      { class: 'pagehead' },
      h('div', { class: 'grow' }, h('h1', {}, p.name), h('div', { class: 'muted small' }, [`${g.spaces.length} 個空間`, `${g.areas.length} 個區域`, note].filter(Boolean).join('・'))),
      all,
    ),
    sectionHead('空間', '一個空間＝同名的錄影，連同它的掃描版、遊戲版'),
    g.spaces.length
      ? h('div', { class: 'grid' }, ...g.spaces.map((sp) => spaceCard(p, sp, g, activeBy.get(spaceKey(sp.name)) ?? [])))
      : h('p', { class: 'empty' }, '這個專案還沒有錄影。按右上角「錄新空間」。'),
    sectionHead('區域', '好幾個空間接起來，可以一路走過去'),
    h(
      'div',
      { class: 'grid' },
      ...g.areas.map((a) => areaCard(p, a, activeBy.get(areaKey(a.scene.name)) ?? [])),
      h(
        'button',
        { class: 'addcard', onclick: () => openDialog('area') },
        icon(ICON.plus, 22),
        h('strong', {}, '接一個新區域'),
        h('span', { class: 'small' }, '選幾個已經有掃描版的空間'),
      ),
    ),
    loose.length ? sectionHead('其他遊戲版', '對不到空間或區域的') : null,
    loose.length
      ? h(
          'div',
          { class: 'panel list' },
          ...loose.map((x) =>
            h(
              'div',
              { class: 'hrow' },
              h('div', { class: 'row' }, h('strong', { class: 'grow' }, x.name), x.module ? tag('模組', 'muted') : x.model.exists ? null : tag('還沒建好', 'todo')),
              gameSummary(x) ? h('div', { class: 'meta' }, gameSummary(x)) : null,
              h('div', { class: 'buttons' }, x.model.exists ? link('開啟', sceneUrl(x.model.id), 'primary') : null, x.sourceId ? link('開啟掃描版', sceneUrl(x.sourceId)) : null, drawLink(p, x)),
            ),
          ),
        )
      : null,
  ];
}

// ---- 詳細面板 ----

function block(title: string, status: HTMLElement | null, ...body: Child[]): HTMLElement {
  return h('section', { class: 'block' }, h('div', { class: 'block-head' }, h('h3', {}, title), status), ...body);
}

const kv = (k: string, v: Child) => h('div', { class: 'kv' }, h('span', {}, k), h('span', {}, v));

function detailHead(eyebrow: string, name: string, sub: string): HTMLElement {
  return h(
    'div',
    { class: 'detail-head' },
    h('div', { class: 'grow' }, h('div', { class: 'eyebrow' }, eyebrow), h('h2', {}, name), h('div', { class: 'muted small' }, sub)),
    h('button', { class: 'ghost icon-only', 'aria-label': '關閉', onclick: () => select('') }, icon(ICON.close, 18)),
  );
}

/** 這個空間或區域做完的工作，最近的幾筆 */
function historyBlock(done: JobView[]): Child {
  if (!done.length) return null;
  return h('details', { class: 'more' }, h('summary', {}, `工作紀錄（${done.length}）`), h('div', { class: 'list' }, ...done.slice(0, 5).map(historyRow)));
}

function gameBlock(p: ProjectView, game: GameView | null, g: Grouped, active: JobView[], modules: boolean): HTMLElement {
  if (!game) return block('遊戲版', tag('還沒有', 'muted'), h('p', { class: 'muted small' }, '掃描版做好之後，用 game-rebuild 重建遊戲版（方塊格局、參數化家具、照片貼圖）。'));
  if (!game.model.exists) {
    const hosts = g.areas.filter((a) => a.game && game.usedBy.includes(a.game.name));
    return block(
      '遊戲版',
      tag(game.usedBy.length ? '在區域裡' : '還沒建好', game.usedBy.length ? 'running' : 'todo'),
      h(
        'p',
        { class: 'muted small' },
        game.usedBy.length ? `這個空間的遊戲版是「${game.usedBy.join('」「')}」的一部分，不能單獨開。` : (game.hasDrawing ? '畫了佈局（drawing.json），還沒建成模型；到畫佈局頁按「套用到遊戲版」。' : '只有家具清單（instances.json），還沒建成模型，不能單獨開。'),
      ),
      game.hasDrawing ? h('div', { class: 'buttons' }, drawLink(p, game)) : null,
      hosts.length ? h('div', { class: 'buttons' }, ...hosts.map((a) => h('button', { onclick: () => select(areaKey(a.scene.name)) }, `前往「${a.scene.name}」`))) : null,
    );
  }
  const touring = active.some((j) => j.kind === 'tour');
  return block(
    '遊戲版',
    tag('好了', 'done'),
    gameSummary(game) ? kv('內容', gameSummary(game)) : null,
    game.updated ? kv('更新', fmtTime(game.updated)) : null,
    game.sourceLabel ? kv('參考掃描', `${game.sourceLabel}${game.sourceId ? '' : '（找不到它的模型）'}`) : null,
    modules && game.modules.length ? kv('合併模組', game.modules.join('、')) : null,
    kv('導覽影片', game.tour ? `${fmtTime(game.tour)} 做的` : '還沒有'),
    ...active.filter((j) => j.kind === 'tour').map(jobStrip),
    h('div', { class: 'buttons' }, game.tour ? link('看導覽影片', tourUrl(p.name, game.name, game.tour)) : null, tourButton(p, game, touring), drawLink(p, game)),
    kv('匯出', 'glTF 二進位（.glb），貼圖包在檔案裡；+Y 朝上、單位公尺'),
    h(
      'div',
      { class: 'buttons' },
      h('a', { class: 'button', href: gameFileUrl(game.model.id, 'scene.glb', game.updated), download: `${game.name}.glb` }, '匯出模型 .glb'),
      h('a', { class: 'button', href: gameFileUrl(game.model.id, 'collision.glb', game.updated), download: `${game.name}-碰撞.glb` }, '匯出碰撞模型 .glb'),
    ),
    h('p', { class: 'muted small' }, '開啟後 G 在遊戲版／掃描版之間切換（同位置、同視角），I 看家具清單，點家具看判斷依據，M 插旗回報問題。導覽影片自動挑幾個前推鏡頭剪成一支（空間越大越長），約幾分鐘。匯出的 .glb 能直接拖進 Blender、Godot、Unity（要裝 glTFast）；碰撞模型是給遊戲引擎做牆壁地板碰撞用的簡化版，看不到貼圖。'),
  );
}

/** 一次錄影：資訊、掃描版、預覽各自的狀態與動作 */
function takeRow(p: ProjectView, t: SegmentView, active: JobView[]): HTMLElement {
  const busy = (kind: string) => active.some((j) => j.segment === t.folder && j.kind === kind);
  const line = (label: string, kind: 'preview' | 'build') => {
    const out = kind === 'preview' ? t.preview : t.model;
    const status = busy(kind)
      ? '排隊或進行中'
      : out.exists
        ? `${fmtTime(out.finished)} 做的${out.seconds ? `・花 ${fmtDuration(out.seconds)}` : ''}`
        : out.dir
          ? '沒做完'
          : '還沒有';
    return h(
      'div',
      { class: 'take-line' },
      h('span', { class: 'take-label' }, label),
      h('span', { class: `grow small${out.dir && !out.exists && !busy(kind) ? ' bad' : ' muted'}` }, status),
      out.exists ? link('開啟', sceneUrl(out.id), 'ghost') : null,
      t.valid ? (out.dir ? rebuildButton(p, t, kind, busy(kind)) : startButton(p, t, kind, busy(kind), kind === 'build')) : null,
    );
  };
  return h(
    'div',
    { class: 'take' },
    h('div', { class: 'row' }, h('strong', {}, t.name), t.valid ? null : tag('不完整', 'failed')),
    h(
      'div',
      { class: 'meta' },
      ...[fmtTime(t.started), t.seconds !== null ? fmtDuration(t.seconds) : '', t.frames !== null ? `${t.frames.toLocaleString()} 幀` : '', t.fps !== null ? `${t.fps} fps` : '', t.device ?? '']
        .filter(Boolean)
        .map((x) => h('span', {}, x)),
    ),
    ...active.filter((j) => j.segment === t.folder).map(jobStrip),
    line('掃描版', 'build'),
    line('預覽', 'preview'),
  );
}

function spaceDetail(p: ProjectView, sp: Space, g: Grouped, active: JobView[], done: JobView[]): Child[] {
  const warns = spaceWarnings(sp);
  const t = mainTake(sp);
  return [
    detailHead('空間', sp.name, `${sp.takes.length} 次錄影・最近 ${fmtTime(sp.takes[0].started) || sp.takes[0].folder}`),
    warns.length ? h('ul', { class: 'warnings' }, ...warns.map((w) => h('li', {}, w))) : null,
    h('div', { class: 'opens' }, ...spaceOpens(p, sp, g, active, true)),
    gameBlock(p, sp.game, g, active, false),
    block(
      '掃描版與錄影',
      t.model.exists ? tag(t.model.warnings.length ? '有警告' : '好了', t.model.warnings.length ? 'todo' : 'done') : tag('還沒有', 'muted'),
      ...sp.takes.map((x) => takeRow(p, x, active)),
      h(
        'div',
        { class: 'take-foot' },
        h('span', { class: 'muted small grow' }, `補錄時段名打「${sp.name}」，就會歸到這個空間。`),
        h('button', { onclick: () => openRecord(sp.name) }, '補錄這個空間'),
      ),
    ),
    sp.areas.length ? block('所在區域', null, h('div', { class: 'buttons' }, ...sp.areas.map((n) => h('button', { onclick: () => select(areaKey(n)) }, n)))) : null,
    h('details', { class: 'more' }, h('summary', {}, '資料夾'), ...sp.takes.map((x) => h('div', { class: 'mono small' }, `${p.name}/段/${x.folder}`))),
    historyBlock(done),
  ];
}

function areaDetail(p: ProjectView, a: Area, g: Grouped, active: JobView[], done: JobView[]): Child[] {
  const m = a.scene.model;
  const merging = active.some((j) => j.kind === 'merge');
  return [
    detailHead('區域', a.scene.name, `${a.spaces.length} 個空間接起來`),
    m.warnings.length ? h('ul', { class: 'warnings' }, ...m.warnings.map((w) => h('li', {}, `警告：${w}`))) : null,
    h('div', { class: 'opens' }, ...areaOpens(p, a, true)),
    gameBlock(p, a.game, g, active, true),
    block(
      '掃描版',
      merging ? tag('接合中', 'running') : m.exists ? tag(m.warnings.length ? '有警告' : '好了', m.warnings.length ? 'todo' : 'done') : tag('沒做完', 'failed'),
      m.exists ? kv('做好', `${fmtTime(m.finished ?? a.scene.created)}${m.seconds ? `・花 ${fmtDuration(m.seconds)}` : ''}`) : null,
      kv('接法', `${a.scene.labels.join(' → ')}（第一個是原點）`),
      ...active.filter((j) => j.kind === 'merge').map(jobStrip),
      m.dir
        ? h(
            'div',
            { class: 'buttons' },
            h(
              'button',
              {
                class: 'ghost danger',
                disabled: merging,
                onclick: () => {
                  if (!confirm(`刪掉區域「${a.scene.name}」的掃描版（場景/${a.scene.name}/模型/）再照同樣的空間和順序重接？刪了就回不來。各空間自己的掃描版不會動。`)) return;
                  void act(() => api('/rebuild', { project: p.name, scene: a.scene.name }), `已刪掉舊的，重新排入接區域「${a.scene.name}」`);
                },
              },
              '刪掉重接',
            ),
          )
        : null,
    ),
    block('包含的空間', null, spaceChips(a.spaces, true)),
    h('details', { class: 'more' }, h('summary', {}, '資料夾'), h('div', { class: 'mono small' }, `${p.name}/場景/${a.scene.name}`), a.game ? h('div', { class: 'mono small' }, `${p.name}/遊戲版/${a.game.name}`) : null),
    historyBlock(done),
  ];
}

function detailSection(p: ProjectView, g: Grouped, activeBy: Map<string, JobView[]>, doneBy: Map<string, JobView[]>): Child[] {
  const key = ui.sel;
  const [kind, ...rest] = key.split('/');
  const name = rest.join('/');
  const sp = kind === '空間' ? g.spaces.find((x) => x.name === name) : undefined;
  const a = kind === '區域' ? g.areas.find((x) => x.scene.name === name) : undefined;
  const body = sp
    ? spaceDetail(p, sp, g, activeBy.get(key) ?? [], doneBy.get(key) ?? [])
    : a
      ? areaDetail(p, a, g, activeBy.get(key) ?? [], doneBy.get(key) ?? [])
      : null;
  return body ? [h('aside', { class: 'detail' }, ...body)] : [];
}

// ---- 遊戲版的小工具（其他遊戲版清單、測試用） ----

/** 遊戲版的一行摘要：「9,948 面・40 件家具（推測 8 件）・拿掉 1 件」 */
export function gameSummary(g: Pick<GameView, 'faces' | 'items' | 'unsure' | 'removed'>): string {
  return [
    g.faces !== null ? `${g.faces.toLocaleString()} 面` : '',
    g.items !== null ? `${g.items} 件家具${g.unsure ? `（推測 ${g.unsure} 件）` : ''}` : '',
    g.removed ? `拿掉 ${g.removed} 件` : '',
  ]
    .filter(Boolean)
    .join('・');
}

/** 可以開的在前、模組在後，同一類照名字 */
export function sortGames<T extends Pick<GameView, 'name' | 'module'>>(games: T[]): T[] {
  return [...games].sort((a, b) => Number(a.module) - Number(b.module) || a.name.localeCompare(b.name));
}

// ---- 重畫 ----

const sections: Record<string, { el: HTMLElement; sig: string }> = {};

/** 內容沒變就不動；使用者正在打字的區塊先不重畫（不然游標會跑掉），下次輪詢再畫。 */
function paint(id: string, sig: string, build: () => Child[]): void {
  const s = sections[id];
  if (s.sig === sig) return;
  const focused = document.activeElement;
  if (focused instanceof HTMLInputElement && focused.type !== 'checkbox' && focused.type !== 'radio' && s.el.contains(focused)) return;
  s.sig = sig;
  const kids = build().filter((c): c is Node | string => Boolean(c));
  s.el.replaceChildren(...kids);
  s.el.hidden = kids.length === 0;
}

/** 依 jobKey 分組 */
function byKey(jobs: JobView[], g: Grouped | null): Map<string, JobView[]> {
  const m = new Map<string, JobView[]>();
  if (!g) return m;
  for (const j of jobs) {
    const k = jobKey(j, g);
    if (k) m.set(k, [...(m.get(k) ?? []), j]);
  }
  return m;
}

function render(): void {
  paint('status', JSON.stringify(ui.offline), () => [
    h('span', { class: `conn${ui.offline ? ' off' : ''}`, title: ui.offline ? '連不到伺服器' : '已連線' }, h('span', { class: 'conn-dot' }), ui.offline ? '連不到伺服器' : '已連線'),
  ]);
  const off = ui.offline ? '連不到伺服器：「開始」的終端機視窗是不是關掉了？重新雙擊 開始.command。' : '';
  paint('banner', off, () => (off ? [h('div', { class: 'notice error' }, off)] : []));
  const msg = ui.notice;
  paint('toast', JSON.stringify(msg), () => (msg ? [h('div', { class: `toast${msg.error ? ' error' : ''}` }, msg.text)] : []));
  const s = state;
  if (!s) return;
  const p = s.project;
  const g = p ? groupProject(p) : null;
  const projJobs = s.jobs.filter((j) => j.project === s.current);
  const activeBy = byKey(projJobs.filter(isActive).reverse(), g);
  const doneBy = byKey(projJobs.filter((j) => !isActive(j)), g);
  const head = JSON.stringify([s.projects, s.current]);
  const jobsSig = JSON.stringify(s.jobs.map((j) => [j.id, j.status, Math.floor(j.eta.frac * 100), j.title]));
  paint('menu', JSON.stringify([head, ui.menu]), () => projectMenu(s));
  paint('jobs', JSON.stringify([s.current, jobsSig]), () => jobsPill(s));
  const { dialog, recFor, newName, newNote, packFor, packSizes, packMode, importPath, candidates, importInfo, overwrite, mergeSel, mergeName } = ui;
  const dialogData = dialog === 'jobs' ? [s.jobs, ui.allJobs, ui.openLog] : dialog === 'area' ? [p, mergeSel, mergeName] : null;
  paint('dialog', JSON.stringify([head, dialog, recFor, newName, newNote, packFor, packSizes, packMode, importPath, candidates, importInfo, overwrite, dialogData]), () =>
    dialogSection(s, g),
  );
  paint('start', JSON.stringify([head, ui.newName]), () => noProjectSection(s));
  const active = s.jobs.filter(isActive);
  const activeSig = active.map((j) => [j.id, j.status, j.kind, j.segment, j.name, Math.floor(j.eta.frac * 100)]);
  paint('main', JSON.stringify([head, p, activeSig, ui.sel]), () => (p && g ? mainSection(s, p, g, activeBy) : []));
  paint('detail', JSON.stringify([p, activeSig, projJobs.filter((j) => !isActive(j)), ui.sel, ui.openLog]), () =>
    p && g ? detailSection(p, g, activeBy, doneBy) : [],
  );
}

async function refresh(): Promise<void> {
  try {
    const next = await api<State>('/state');
    if (state && next.current !== state.current) {
      ui.mergeSel = []; // 換專案：選的空間、勾選不能帶過去
      ui.mergeName = '';
      ui.allJobs = false;
      select('');
      if (ui.dialog === 'pack' && next.current) loadPackSizes(next.current);
    }
    state = next;
    ui.offline = false;
  } catch {
    ui.offline = true;
  }
  render();
}

export function mountAdmin(root: HTMLElement): void {
  document.documentElement.classList.add('admin');
  document.title = '校園掃描';
  ui.sel = decodeURIComponent(location.hash.slice(1));
  const sec = (id: string, tag: 'section' | 'span' | 'div' = 'section') => {
    const el = h(tag, { id: `s-${id}`, class: tag === 'span' ? 'inline' : undefined });
    sections[id] = { el, sig: '' };
    return el;
  };
  const record = h('button', { class: 'primary', onclick: () => openRecord('') }, icon(ICON.rec), '錄新空間');
  const page = h(
    'div',
    { class: 'page' },
    h(
      'header',
      { class: 'topbar' },
      h('div', { class: 'brand' }, h('span', { class: 'logo' }), h('h1', {}, '校園掃描')),
      sec('menu', 'span'),
      h('span', { class: 'grow' }),
      sec('jobs', 'span'),
      sec('status', 'span'),
      record,
    ),
    sec('banner'),
    sec('start'),
    h('div', { class: 'layout' }, sec('main', 'div'), sec('detail', 'div')),
    sec('dialog'),
    sec('toast'),
  );
  sections.menu.el.classList.add('menu-wrap');
  root.replaceChildren(page);

  // 專案選單點外面就關；Esc 先關視窗，再關詳細面板
  document.addEventListener('click', (e) => {
    // 用 composedPath：點按鈕時選單已經重畫，e.target 已經不在頁面上了
    if (ui.menu && !e.composedPath().includes(sections.menu.el)) {
      ui.menu = false;
      render();
    }
  });
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    if (ui.menu) ui.menu = false;
    else if (ui.dialog) ui.dialog = null;
    else if (ui.sel) return select('');
    render();
  });

  // 已經過／預計剩下每秒走一次，不用整塊重畫
  setInterval(() => {
    const now = Date.now();
    for (const el of document.querySelectorAll<HTMLElement>('[data-since]')) el.textContent = fmtDuration((now - Number(el.dataset.since)) / 1000);
    for (const el of document.querySelectorAll<HTMLElement>('[data-until]')) el.textContent = fmtApprox((Number(el.dataset.until) - now) / 1000);
  }, 1000);

  const loop = async () => {
    await refresh();
    const busy = state?.jobs.some(isActive) ?? false;
    setTimeout(loop, busy ? 1500 : 4000); // 沒工作也要輪詢：錄完回來新的段要自己出現
  };
  void loop();
}
