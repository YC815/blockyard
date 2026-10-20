import type { GameView, JobView, ProjectView, SceneView, SegmentView, State } from '../api-middleware';
import type { StepEta } from '../eta';
import type { ImportInfo, PackMode, ZipCandidate } from '../projects';
import './admin.css';

// 管理頁（/ 沒帶 ?scene= 時顯示）：以專案為中心。上面切換／建立專案、匯入、打包；
// 專案裡每一段錄影一張卡片（快速預覽、生成模型、勾選合併），合併出來的場景，遊戲版，工作紀錄；以及開終端機跑現場用的 .command。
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
const isActive = (j: JobView) => j.status === 'queued' || j.status === 'running';
const PACK: Record<PackMode, { label: string; hint: string }> = {
  models: { label: '只帶模型', hint: '預覽、模型、合併的場景。給別人看網頁漫遊用。不含原始錄影、中間檔、map.db、工作紀錄。' },
  results: { label: '傳回成品', hint: '只帶模型＋各段的 map.db（合併要用）。在別台電腦做完模型，用這個傳回原本那台再匯入。' },
  all: { label: '連原始錄影一起', hint: '整個專案原封不動。備份、或之後要在別的地方重新生成用。' },
  remote: { label: '給別台電腦算', hint: '程式＋各段原始錄影＋「給處理的人看.txt」。給比較快的 Mac 做正式模型，那邊做完打包「傳回成品」傳回來再匯入。' },
};

async function api<T = unknown>(url: string, body?: unknown): Promise<T> {
  const init: RequestInit =
    body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  const res = await fetch(`/api${url}`, init);
  const data = (await res.json().catch(() => ({}))) as { error?: string };
  if (!res.ok) throw new Error(data.error ?? `伺服器回 ${res.status}`);
  return data as T;
}

// ---- 畫面狀態（輪詢重畫時保留） ----

type Dialog = 'project' | 'import' | 'pack' | null;
let state: State | null = null;
const ui = {
  dialog: null as Dialog,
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
  /** 合併：勾選的段資料夾，照順序，第一個是原點 */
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
  if (ui.dialog === 'pack' && state?.current) loadPackSizes(state.current);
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

// ---- 上方：專案切換、新專案、匯入、打包 ----

function switcher(s: State): Child[] {
  if (!s.projects.length) return [];
  const sel = h(
    'select',
    {
      class: 'switcher',
      title: '目前專案',
      onchange: (e: Event) => {
        const name = (e.target as HTMLSelectElement).value;
        if (name) void act(() => api('/current', { name }), `已切換到專案「${name}」`);
      },
    },
    s.current ? null : h('option', { value: '' }, '選擇專案…'),
    ...s.projects.map((p) => h('option', { value: p.name, selected: p.name === s.current }, `${p.name}（${p.segments} 段）`)),
  );
  return [h('span', { class: 'muted small' }, '專案'), sel];
}

function topActions(s: State): Child[] {
  const btn = (d: Exclude<Dialog, null>, label: string, extra: Props = {}) =>
    h('button', { class: ui.dialog === d ? 'primary' : '', onclick: () => openDialog(d), ...extra }, label);
  return [btn('project', '新專案'), btn('import', '匯入'), s.current ? btn('pack', '打包') : null];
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
  return h('button', { class: 'ghost', onclick: () => openDialog(null) }, '關閉');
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
    }, `已排入：打包「${project}」（${PACK[ui.packMode].label}），做完在下面「工作紀錄」`);
  return [
    h(
      'div',
      { class: 'panel dialog' },
      h('div', { class: 'row' }, h('h2', {}, `打包專案「${project}」`), h('span', { class: 'grow' }), closeButton()),
      h('p', { class: 'muted small' }, '做成一個 zip 放在 data/exports/。會排進佇列，輪到才開始（打包時不會同時生成）。大小是打包前的估計，貼圖與深度圖本來就壓過，zip 不會小多少。'),
      h('div', { class: 'pick' }, option('models'), option('results'), option('all'), option('remote')),
      h('div', { class: 'buttons' }, h('button', { class: 'primary', onclick: submit }, '開始打包')),
    ),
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
    h(
      'div',
      { class: 'panel dialog' },
      h('div', { class: 'row' }, h('h2', {}, '匯入專案包'), h('span', { class: 'grow' }), closeButton()),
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
    ),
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

function dialogSection(s: State): Child[] {
  if (ui.dialog === 'project') {
    return [h('div', { class: 'panel dialog' }, h('div', { class: 'row' }, h('h2', {}, '新專案'), h('span', { class: 'grow' }), closeButton()), projectForm(s))];
  }
  if (ui.dialog === 'pack') return packDialog(s);
  if (ui.dialog === 'import') return importDialog();
  return [];
}

/** 還沒有選專案：列出專案讓人點，或建一個 */
function noProjectSection(s: State): Child[] {
  if (s.current) return [];
  return [
    h(
      'div',
      { class: 'panel start' },
      h('h2', {}, s.projects.length ? '先選一個專案' : '先建立一個專案'),
      h('p', { class: 'muted small' }, '錄影、生成的模型、合併的場景都放在專案裡。錄影會錄進目前選的專案。'),
      s.projects.length
        ? h(
            'div',
            { class: 'pick' },
            ...s.projects.map((p) =>
              h(
                'button',
                { class: 'ghost zip', onclick: () => act(() => api('/current', { name: p.name }), `已切換到專案「${p.name}」`) },
                h('strong', { class: 'grow' }, p.name),
                h('span', { class: 'muted small' }, [`${p.segments} 段`, `${p.scenes} 個場景`, p.note].filter(Boolean).join('・')),
              ),
            ),
          )
        : null,
      h('div', { class: 'panel-title' }, '新專案'),
      projectForm(s),
    ),
  ];
}

// ---- 現場 ----

function fieldSection(s: State): Child[] {
  const launch = (which: string, label: string, hint: string, primary = false) =>
    h(
      'button',
      {
        class: `action${primary ? ' primary' : ''}`,
        onclick: () => {
          if (which === 'record' && !s.current) return notify('還沒有選專案：先在上面建立或選擇專案，再開始錄影', true);
          void act(() => api(`/launch/${which}`, {}), `已開終端機視窗跑「${label}」：在那個視窗輸入電腦密碼後開始。`);
        },
      },
      h('span', { class: 'action-title' }, label),
      h('span', { class: 'action-hint' }, hint),
    );
  return [
    h(
      'div',
      { class: 'panel field' },
      h(
        'div',
        { class: 'field-text' },
        h('h2', {}, '現場'),
        h(
          'p',
          { class: 'muted small' },
          s.current
            ? `錄進專案「${s.current}」。按了會開終端機視窗，問段名、輸入電腦密碼後開始（開相機要 root）。錄完，下面「段」會自己出現新的一段：先「快速預覽」看哪裡沒掃到，沒問題再「生成模型」。`
            : '還沒有選專案：錄影前先在上面建立或選擇專案。',
        ),
      ),
      h(
        'div',
        { class: 'field-actions' },
        launch('doctor', '相機自檢', '出發前跑，全部 [PASS] 才出發'),
        launch('record', '開始錄影', s.current ? `會先問段名，錄到「${s.current}」` : '要先選專案', true),
      ),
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

function nowSection(jobs: JobView[]): Child[] {
  const active = jobs.filter(isActive).reverse(); // 舊的在前＝執行順序
  const running = active.filter((j) => j.status === 'running');
  const queued = active.filter((j) => j.status === 'queued');
  if (!active.length) return [];
  const last = active[active.length - 1].eta.finishAt;
  return [
    sectionHead('進行中', queued.length ? `還有 ${queued.length} 個排隊・全部約 ${fmtClock(last)} 做完` : '一次只跑一個（很吃 CPU 和記憶體）'),
    ...running.map(runningCard),
    running.length ? null : h('p', { class: 'muted small' }, '排隊中的工作要等管理頁開著才會開始。'),
    queued.length
      ? h('div', { class: 'panel queue' }, h('div', { class: 'panel-title' }, '排隊'), ...queued.map((j, i) => queuedRow(j, i + 1 + running.length)))
      : null,
  ];
}

function historySection(s: State): Child[] {
  const finished = s.jobs.filter((j) => !isActive(j) && j.project === s.current);
  const shown = ui.allJobs ? finished : finished.slice(0, 5);
  return [
    sectionHead(
      '工作紀錄',
      finished.length ? `${s.current}/工作紀錄・${finished.length} 筆` : undefined,
      finished.length > 5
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

// ---- 段 ----

/** 「刪掉重做」：先確認，只刪那一段的 預覽/ 或 模型/，刪完重新排 */
function rebuildButton(p: ProjectView, s: SegmentView, kind: 'preview' | 'build', busy: boolean): HTMLElement {
  const what = kind === 'preview' ? '預覽' : '模型';
  return h(
    'button',
    {
      class: 'ghost danger',
      disabled: busy,
      onclick: () => {
        if (!confirm(`刪掉「${s.name}」的${what}（段/${s.folder}/${what}/）再重做？\n刪了就回不來。其他東西（原始錄影、map.db、另一個成品）不會動。`)) return;
        void act(() => api('/rebuild', { project: p.name, segment: s.folder, kind }), `已刪掉舊的${what}，重新排入`);
      },
    },
    `刪掉${what}重做`,
  );
}

function segmentTags(s: SegmentView, active: JobView[]): HTMLElement[] {
  const tags: HTMLElement[] = active.map((j) => jobTag(j, 0));
  if (!s.valid) return [...tags, tag('不完整', 'muted')];
  if (s.preview.exists) tags.push(tag(s.preview.warnings.length ? '預覽有警告' : '有預覽', s.preview.warnings.length ? 'todo' : 'preview'));
  else if (s.preview.dir && !active.some((j) => j.kind === 'preview')) tags.push(tag('預覽沒做完', 'failed'));
  if (s.model.exists) tags.push(tag(s.model.warnings.length ? '模型有警告' : '有模型', s.model.warnings.length ? 'todo' : 'done'));
  else if (s.model.dir && !active.some((j) => j.kind === 'build')) tags.push(tag('模型沒做完', 'failed'));
  if (!s.preview.exists && !s.model.exists && !active.length) tags.push(tag('未生成', 'todo'));
  return tags;
}

function segmentCard(st: State, p: ProjectView, s: SegmentView): HTMLElement {
  const active = st.jobs.filter((j) => isActive(j) && j.project === p.name && j.segment === s.folder);
  const busy = (kind: 'preview' | 'build') => active.some((j) => j.kind === kind);
  const enqueue = (kind: 'preview' | 'build') => () =>
    act(() => api('/jobs', { kind, project: p.name, segment: s.folder }), `已排入：${kind === 'preview' ? '快速預覽' : '生成'}「${s.name}」`);
  const picked = ui.mergeSel.includes(s.folder);
  const group = (label: string, kind: 'preview' | 'build') => {
    const out = kind === 'preview' ? s.preview : s.model;
    const est = kind === 'preview' ? s.estimate.preview : s.estimate.build;
    const start =
      kind === 'preview'
        ? h('button', { onclick: enqueue('preview'), disabled: busy('preview') || !s.valid }, '快速預覽', h('span', { class: 'btn-sub' }, `約 ${fmtApprox(est)}`))
        : h('button', { class: 'primary', onclick: enqueue('build'), disabled: busy('build') || !s.valid }, '生成模型', h('span', { class: 'btn-sub' }, `約 ${fmtApprox(est)}`));
    return h(
      'div',
      { class: 'seg-group' },
      h('span', { class: 'seg-label muted small' }, label),
      out.exists ? h('a', { class: `button${kind === 'build' ? ' primary' : ''}`, href: sceneUrl(out.id), target: '_blank' }, `開啟${label} ↗`) : null,
      out.dir ? rebuildButton(p, s, kind, busy(kind)) : start,
      out.exists && out.finished ? h('span', { class: 'muted small' }, `${fmtTime(out.finished)} 做的${out.seconds ? `・花 ${fmtDuration(out.seconds)}` : ''}`) : null,
    );
  };
  const warnings = [...s.preview.warnings.map((w) => `預覽：${w}`), ...s.model.warnings.map((w) => `模型：${w}`)];
  return h(
    'div',
    { class: `panel rec${picked ? ' rec-open' : ''}` },
    h(
      'div',
      { class: 'rec-main' },
      h(
        'div',
        { class: 'grow' },
        h('div', { class: 'row' }, h('strong', { class: 'rec-name' }, s.name), ...segmentTags(s, active)),
        h(
          'div',
          { class: 'meta' },
          ...[
            fmtTime(s.started),
            s.seconds !== null ? fmtDuration(s.seconds) : '',
            s.frames !== null ? `${s.frames.toLocaleString()} 幀` : '',
            s.fps !== null ? `${s.fps} fps` : '',
            s.device ?? '',
          ]
            .filter(Boolean)
            .map((t) => h('span', {}, t)),
        ),
      ),
      h(
        'label',
        {
          class: `check merge-pick${picked ? ' on' : ''}${s.mergeable ? '' : ' off'}`,
          title: s.mergeable ? '勾起來，到右邊「合併」調順序' : '要先有正式模型（模型/scene.json 與 map.db）才能合併',
        },
        h('input', {
          type: 'checkbox',
          checked: picked,
          disabled: !s.mergeable && !picked,
          onchange: (e: Event) => {
            const on = (e.target as HTMLInputElement).checked;
            ui.mergeSel = on ? [...ui.mergeSel, s.folder] : ui.mergeSel.filter((x) => x !== s.folder);
            render();
          },
        }),
        '合併',
      ),
    ),
    s.valid ? h('div', { class: 'seg-actions' }, group('預覽', 'preview'), group('模型', 'build')) : null,
    warnings.length ? h('ul', { class: 'warnings' }, ...warnings.map((w) => h('li', {}, `警告：${w}`))) : null,
    s.error ? h('div', { class: 'warn small' }, `錄影時的錯誤：${s.error}`) : null,
    s.valid ? null : h('div', { class: 'warn small' }, '沒有 raw/frames.csv：錄影沒有正常結束（或還在錄），不能生成。'),
    h('div', { class: 'folder mono' }, `段/${s.folder}`),
  );
}

function segmentsSection(st: State, p: ProjectView): Child[] {
  const rows = [...p.segments].reverse(); // 新錄的在前
  const busy = new Set(st.jobs.filter((j) => isActive(j) && j.kind === 'build' && j.project === p.name).map((j) => j.segment));
  const todo = p.segments.filter((s) => s.valid && !s.model.exists && !busy.has(s.folder));
  const total = todo.reduce((a, s) => a + s.estimate.build, 0);
  const all = h(
    'button',
    {
      class: 'primary',
      disabled: !todo.length,
      title: todo.length ? '還沒有正式模型的段全部排進佇列，一次跑一段' : '每一段都有正式模型（或已經在排）了',
      onclick: () => {
        if (!confirm(`把 ${todo.length} 段排進佇列做正式模型？一次跑一段，全部約 ${fmtApprox(total)}。`)) return;
        void act(() => api('/build-all', { project: p.name }), `已排入 ${todo.length} 段`);
      },
    },
    '全部生成',
    todo.length ? h('span', { class: 'btn-sub' }, `${todo.length} 段・約 ${fmtApprox(total)}`) : null,
  );
  return [
    sectionHead('段', `${p.name}/段・${rows.length} 段`, all),
    rows.length ? null : h('p', { class: 'empty' }, '這個專案還沒有錄影。按上面的「開始錄影」。'),
    ...rows.map((s) => segmentCard(st, p, s)),
  ];
}

// ---- 場景（合併出來的） ----

function scenesSection(st: State, p: ProjectView): Child[] {
  const scenes = [...p.scenes].sort((a, b) => (b.created ?? '').localeCompare(a.created ?? ''));
  const busy = (x: SceneView) => st.jobs.some((j) => isActive(j) && j.kind === 'merge' && j.project === p.name && j.name === x.name);
  return [
    sectionHead('場景', `${p.name}/場景・${scenes.length} 個`),
    scenes.length ? null : h('p', { class: 'empty' }, '還沒有合併出來的場景。'),
    scenes.length
      ? h(
          'div',
          { class: 'panel list' },
          ...scenes.map((x) =>
            h(
              'div',
              { class: 'hrow' },
              h(
                'div',
                { class: 'row' },
                h('strong', { class: 'grow' }, x.name),
                x.model.exists ? null : tag(busy(x) ? '合併中' : '沒做完', busy(x) ? 'running' : 'failed'),
                x.model.warnings.length ? tag('有警告', 'todo') : null,
                h('span', { class: 'muted small' }, fmtTime(x.model.finished ?? x.created)),
              ),
              h(
                'div',
                { class: 'chain small' },
                ...x.labels.map((l, i) => h('span', { class: 'chip-static' }, l, i === 0 ? tag('原點', 'running') : null)),
              ),
              x.model.warnings.length ? h('ul', { class: 'warnings' }, ...x.model.warnings.map((w) => h('li', {}, `警告：${w}`))) : null,
              h(
                'div',
                { class: 'buttons' },
                x.model.exists ? h('a', { class: 'button primary', href: sceneUrl(x.model.id), target: '_blank' }, '開啟 ↗') : null,
                x.model.dir
                  ? h(
                      'button',
                      {
                        class: 'ghost danger',
                        disabled: busy(x),
                        onclick: () => {
                          if (!confirm(`刪掉場景「${x.name}」的模型（場景/${x.name}/模型/）再照同樣的段重新合併？刪了就回不來。`)) return;
                          void act(() => api('/rebuild', { project: p.name, scene: x.name }), `已刪掉舊的，重新排入合併「${x.name}」`);
                        },
                      },
                      '刪掉重做',
                    )
                  : null,
              ),
            ),
          ),
        )
      : null,
    h('p', { class: 'muted small' }, '開啟會在新分頁開網頁漫遊。WASD 走、滑鼠看、F 飛行、H 顯示全部按鍵。'),
  ];
}

// ---- 遊戲版 ----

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

function gamesSection(p: ProjectView): Child[] {
  const games = sortGames(p.games);
  if (!games.length) return [];
  return [
    sectionHead('遊戲版', `${p.name}/遊戲版・${games.filter((g) => !g.module).length} 個`),
    h(
      'div',
      { class: 'panel list' },
      ...games.map((g) =>
        h(
          'div',
          { class: 'hrow' },
          h(
            'div',
            { class: 'row' },
            h('strong', { class: 'grow' }, g.name),
            g.module ? tag('模組', 'muted') : g.model.exists ? null : tag('還沒建好', 'todo'),
            g.updated ? h('span', { class: 'muted small' }, fmtTime(g.updated)) : null,
          ),
          gameSummary(g) ? h('div', { class: 'meta' }, h('span', {}, gameSummary(g))) : null,
          g.module
            ? h('div', { class: 'muted small' }, g.usedBy.length ? `給「${g.usedBy.join('」「')}」當模組，不能單獨開。` : '只有家具清單（instances.json），還沒建成模型，不能單獨開。')
            : g.usedBy.length
              ? h('div', { class: 'muted small' }, `也給「${g.usedBy.join('」「')}」當模組。`)
              : null,
          g.modules.length ? h('div', { class: 'chain plain small' }, h('span', { class: 'muted' }, '合併模組'), ...g.modules.map((m) => h('span', { class: 'chip-static' }, m))) : null,
          g.sourceLabel ? h('div', { class: 'muted small' }, `參考掃描：${g.sourceLabel}${g.sourceId ? '' : '（找不到它的模型）'}`) : null,
          h(
            'div',
            { class: 'buttons' },
            g.model.exists ? h('a', { class: 'button primary', href: sceneUrl(g.model.id), target: '_blank' }, '開啟 ↗') : null,
            g.model.exists && g.sourceId ? h('a', { class: 'button', href: sceneUrl(g.sourceId), target: '_blank' }, '開啟掃描版 ↗') : null,
            g.tour ? h('a', { class: 'button', href: tourUrl(p.name, g.name, g.tour), target: '_blank' }, '看導覽影片 ↗') : null,
            g.model.exists
              ? h('button', { onclick: () => act(() => api('/jobs', { kind: 'tour', project: p.name, name: g.name }), `已排入：導覽影片「${g.name}」`) }, g.tour ? '重做導覽影片' : '做導覽影片')
              : null,
          ),
        ),
      ),
    ),
    h('p', { class: 'muted small' }, '遊戲版是用掃描當參考重建的輕量模型（方塊格局、參數化家具、照片貼圖），用 scan 指令建置。開啟後按 G 在遊戲版／掃描版之間切換（同位置、同視角），I 看家具清單，對準家具點一下看判斷依據，M 插旗回報問題。「做導覽影片」自動挑幾個前推鏡頭剪成一支影片（空間越大越長），約幾分鐘。'),
  ];
}

// ---- 合併 ----

/** 預設場景名：各段名接起來，換掉不能用的字 */
function suggestMergeName(names: string[]): string {
  const n = names.join('_').replace(/[^\p{L}\p{N}_.-]/gu, '_').replace(/\.{2,}/g, '.').replace(/^[.-]+/, '').slice(0, 64);
  return validName(n) ? n : '合併';
}

function mergeSection(p: ProjectView): Child[] {
  const segs = new Map(p.segments.map((s) => [s.folder, s]));
  ui.mergeSel = ui.mergeSel.filter((f) => segs.get(f)?.mergeable); // 被刪掉、沒有模型了的拿掉
  const sel = ui.mergeSel;
  const label = (f: string) => segs.get(f)?.name ?? f;
  const suggested = suggestMergeName(sel.map(label));
  const name = ui.mergeName || suggested;
  const sceneWarn = (n: string) =>
    !validName(n) ? `場景名${NAME_RULE}` : p.scenes.some((x) => x.name === n && x.model.exists) ? `已經有場景「${n}」：換個名字，或在場景清單「刪掉重做」` : '';
  const warn = h('div', { class: 'warn small' }, sel.length >= 2 ? sceneWarn(name) : '');
  const move = (i: number, d: number) => {
    const j = i + d;
    if (j < 0 || j >= sel.length) return;
    [sel[i], sel[j]] = [sel[j], sel[i]];
    render();
  };
  const submit = () => {
    const n = ui.mergeName || suggested;
    if (sel.length < 2) return notify('合併至少要選兩段', true);
    const problem = sceneWarn(n);
    if (problem) return notify(problem, true);
    void act(async () => {
      await api('/jobs', { kind: 'merge', project: p.name, name: n, segments: sel });
      ui.mergeSel = [];
      ui.mergeName = '';
    }, `已排入：合併「${n}」`);
  };
  return [
    sectionHead('合併', '把分開掃的幾段接成一個場景'),
    h(
      'div',
      { class: 'panel merge' },
      h('p', { class: 'muted small' }, '在左邊段卡片勾「合併」（要先有正式模型）。照這裡的順序合併，第一段是座標原點。各段要有重疊的區域才接得起來。'),
      sel.length ? null : h('p', { class: 'empty' }, '還沒有勾選（至少兩段）。'),
      h(
        'ol',
        { class: 'order' },
        ...sel.map((f, i) =>
          h(
            'li',
            {},
            h('span', { class: 'qpos' }, String(i + 1)),
            h('span', { class: 'grow' }, label(f), i === 0 ? tag('原點', 'running') : null),
            h('button', { class: 'icon-btn', onclick: () => move(i, -1), disabled: i === 0, title: '往前' }, '↑'),
            h('button', { class: 'icon-btn', onclick: () => move(i, 1), disabled: i === sel.length - 1, title: '往後' }, '↓'),
            h(
              'button',
              {
                class: 'icon-btn',
                title: '拿掉',
                onclick: () => {
                  ui.mergeSel = sel.filter((x) => x !== f);
                  render();
                },
              },
              '✕',
            ),
          ),
        ),
      ),
      sel.length >= 2
        ? h(
            'div',
            { class: 'form' },
            h(
              'div',
              { class: 'form-row' },
              h(
                'label',
                { class: 'field-label' },
                '場景名',
                h('input', {
                  value: name,
                  maxlength: 64,
                  oninput: (e: Event) => {
                    ui.mergeName = (e.target as HTMLInputElement).value.trim();
                    warn.textContent = sceneWarn(ui.mergeName || suggested);
                  },
                  onkeydown: (e: KeyboardEvent) => {
                    if (e.key === 'Enter') submit();
                  },
                }),
              ),
              h('button', { class: 'primary', onclick: submit }, '開始合併'),
            ),
            warn,
            h('div', { class: 'muted small' }, `成品在 ${p.name}/場景/<場景名>/。`),
          )
        : null,
    ),
  ];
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

function render(): void {
  paint('status', JSON.stringify(ui.offline), () => [
    h('span', { class: `conn${ui.offline ? ' off' : ''}` }, h('span', { class: 'conn-dot' }), ui.offline ? '連不到伺服器' : '已連線'),
  ]);
  const off = ui.offline ? '連不到伺服器：「開始」的終端機視窗是不是關掉了？重新雙擊 開始.command。' : '';
  paint('banner', off, () => (off ? [h('div', { class: 'notice error' }, off)] : []));
  const msg = ui.notice;
  paint('toast', JSON.stringify(msg), () => (msg ? [h('div', { class: `toast${msg.error ? ' error' : ''}` }, msg.text)] : []));
  const s = state;
  if (!s) return;
  const head = JSON.stringify([s.projects, s.current]);
  paint('switcher', head, () => switcher(s));
  paint('actions', JSON.stringify([s.current, ui.dialog]), () => topActions(s));
  const { dialog, newName, newNote, packFor, packSizes, packMode, importPath, candidates, importInfo, overwrite } = ui;
  paint('dialog', JSON.stringify([head, dialog, newName, newNote, packFor, packSizes, packMode, importPath, candidates, importInfo, overwrite]), () => dialogSection(s));
  paint('start', JSON.stringify([head, ui.newName]), () => noProjectSection(s));
  paint('field', JSON.stringify(s.current), () => fieldSection(s));
  const active = s.jobs.filter(isActive);
  paint('now', JSON.stringify([active, ui.openLog]), () => nowSection(s.jobs));
  const p = s.project;
  paint('history', JSON.stringify([s.current, s.jobs.filter((j) => !isActive(j) && j.project === s.current), ui.allJobs, ui.openLog]), () =>
    p ? historySection(s) : [],
  );
  const jobSig = active.map((j) => [j.id, j.status, j.kind, j.segment, j.name, Math.floor(j.eta.frac * 100)]);
  paint('segments', JSON.stringify([p?.name, p?.segments, jobSig, ui.mergeSel]), () => (p ? segmentsSection(s, p) : []));
  paint('scenes', JSON.stringify([p?.name, p?.scenes, jobSig]), () => (p ? scenesSection(s, p) : []));
  paint('games', JSON.stringify([p?.name, p?.games]), () => (p ? gamesSection(p) : []));
  paint('merge', JSON.stringify([p?.name, p?.segments.map((x) => [x.folder, x.name, x.mergeable]), p?.scenes, ui.mergeSel]), () => (p ? mergeSection(p) : []));
}

async function refresh(): Promise<void> {
  try {
    const next = await api<State>('/state');
    if (state && next.current !== state.current) {
      ui.mergeSel = []; // 換專案：合併的勾選不能帶過去
      ui.mergeName = '';
      ui.allJobs = false;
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
  const sec = (id: string, tag: 'section' | 'span' = 'section') => {
    const el = h(tag, { id: `s-${id}`, class: tag === 'span' ? 'inline' : undefined });
    sections[id] = { el, sig: '' };
    return el;
  };
  const page = h(
    'div',
    { class: 'page' },
    h(
      'header',
      { class: 'topbar' },
      h('div', { class: 'brand' }, h('span', { class: 'logo' }), h('h1', {}, '校園掃描'), h('span', { class: 'muted small' }, '管理')),
      sec('switcher', 'span'),
      h('span', { class: 'grow' }),
      sec('actions', 'span'),
      sec('status', 'span'),
      h('button', { class: 'ghost', onclick: () => act(() => refresh(), '已重新整理') }, '重新整理'),
    ),
    sec('banner'),
    sec('dialog'),
    sec('start'),
    sec('field'),
    sec('now'),
    h('div', { class: 'layout' }, h('div', { class: 'col' }, sec('segments')), h('div', { class: 'col' }, sec('merge'), sec('scenes'), sec('games'), sec('history'))),
    sec('toast'),
  );
  root.replaceChildren(page);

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
