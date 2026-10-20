import { CanvasTexture, type Object3D, Sprite, SpriteMaterial } from 'three';
import type { Note, NoteStatus } from '../notes';
import { el } from './gamepanel';

// 遊戲版的回報（插旗）：網頁漫遊裡對準問題按 M → 截圖＋寫一句話，存到 遊戲版/<名>/回報/（伺服器端見 ../notes.ts）。
// 場景裡每則回報一面編號旗（紅＝待處理、橘＝agent 說修好了、綠＝確認），右上角清單可以跳到插旗時的視角、確認或補充。

export type { Note };

export const STATUS_LABEL: Record<NoteStatus, string> = { open: '待處理', fixed: '說修好了，待你確認', done: '確認修好' };
export const STATUS_COLOR: Record<NoteStatus, string> = { open: '#ef4444', fixed: '#f59e0b', done: '#22c55e' };

/** 回報清單上一則的標題：「#3 桌子少一張」（第一句，太長截斷） */
export function noteTitle(n: Pick<Note, 'id' | 'thread'>): string {
  const t = n.thread[0]?.text.split('\n')[0] ?? '';
  return `#${n.id} ${t.length > 24 ? `${t.slice(0, 24)}…` : t}`;
}

/** 讀 notes.json；還沒有回報（404）或讀壞了都當沒有 */
export async function fetchNotes(base: string): Promise<Note[]> {
  try {
    const res = await fetch(`${base}/回報/notes.json`, { cache: 'no-store' });
    if (!res.ok) return [];
    const d = (await res.json()) as { notes?: unknown };
    return Array.isArray(d.notes) ? (d.notes as Note[]) : [];
  } catch {
    return [];
  }
}

async function post<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const d = (await res.json().catch(() => ({}))) as T & { error?: string };
  if (!res.ok) throw new Error(d.error ?? `HTTP ${res.status}`);
  return d;
}

export const addNote = (body: Record<string, unknown>) => post<Note>('/api/notes', body);
export const updateNote = (body: Record<string, unknown>) => post<{ note: Note | null }>('/api/notes/update', body).then((d) => d.note);

/** 編號旗：圓形色塊＋編號，永遠畫在最上面（隔著牆也看得到，方便找） */
export function pin(label: string, color: string): Sprite {
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const g = c.getContext('2d')!;
  g.fillStyle = color;
  g.strokeStyle = '#fff';
  g.lineWidth = 8;
  g.beginPath();
  g.arc(64, 64, 52, 0, Math.PI * 2);
  g.fill();
  g.stroke();
  g.fillStyle = '#fff';
  g.font = `bold ${label.length > 2 ? 44 : 60}px -apple-system, sans-serif`;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(label, 64, 68);
  const s = new Sprite(new SpriteMaterial({ map: new CanvasTexture(c), depthTest: false, transparent: true }));
  s.scale.setScalar(0.22);
  s.renderOrder = 2;
  return s;
}

/** 回報的旗子放在打到的點、沿法向量往外一點（不埋進牆裡） */
export function pinFor(n: Note): Sprite | null {
  if (!n.hit) return null;
  const s = pin(String(n.id), STATUS_COLOR[n.status]);
  const [x, y, z] = n.hit.point;
  const [nx, ny, nz] = n.hit.normal;
  s.position.set(x + nx * 0.08, y + ny * 0.08, z + nz * 0.08);
  return s;
}

export function disposePin(s: Object3D): void {
  const sp = s as Sprite;
  sp.material.map?.dispose();
  sp.material.dispose();
}

/** canvas（剛 render 完）→ 最寬 1280 的 JPEG data URL */
export function snapshot(canvas: HTMLCanvasElement, maxW = 1280): string {
  const k = Math.min(1, maxW / canvas.width);
  const c = document.createElement('canvas');
  c.width = Math.round(canvas.width * k);
  c.height = Math.round(canvas.height * k);
  c.getContext('2d')!.drawImage(canvas, 0, 0, c.width, c.height);
  return c.toDataURL('image/jpeg', 0.85);
}

export interface AskOptions {
  title: string;
  /** 截圖（新回報才有） */
  image?: string;
  /** 截圖下面的小字：打到哪裡、附近的家具 */
  info?: string;
  placeholder: string;
  submit: string;
}

/** 畫面中間的輸入框。Enter 送出（選字中不算）、Shift+Enter 換行、Esc 取消；取消回 null。 */
export function ask(opts: AskOptions): Promise<string | null> {
  return new Promise((resolve) => {
    const box = el('div', 'note-dialog');
    const card = el('div', 'card');
    card.append(el('h3', '', opts.title));
    if (opts.image) {
      const img = el('img');
      img.src = opts.image;
      card.append(img);
    }
    if (opts.info) card.append(el('p', 'muted', opts.info));
    const ta = el('textarea');
    ta.placeholder = opts.placeholder;
    ta.rows = 3;
    const row = el('div', 'row');
    const cancel = el('button', '', '取消（Esc）');
    const ok = el('button', 'primary', `${opts.submit}（Enter）`);
    row.append(cancel, ok);
    card.append(ta, row);
    box.append(card);
    document.body.append(box);
    ta.focus();
    const close = (v: string | null) => {
      box.remove();
      resolve(v);
    };
    const submit = () => {
      if (ta.value.trim()) close(ta.value.trim());
      else ta.focus();
    };
    ok.addEventListener('click', submit);
    cancel.addEventListener('click', () => close(null));
    ta.addEventListener('keydown', (e) => {
      e.stopPropagation(); // 打字不能觸發漫遊的按鍵（F 飛行、G 切換…）
      if (e.key === 'Escape') close(null);
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        submit();
      }
    });
  });
}

export interface NotesPanelOptions {
  /** /scenes/…/遊戲版/<名>（回報的截圖在它的 回報/ 底下） */
  base: string;
  goTo: (n: Note) => void;
  /** 使用者對一則回報的動作（確認、還沒好、補充、刪除），回傳更新後的（刪掉是 null） */
  act: (n: Note, action: 'done' | 'reopen' | 'reply' | 'delete') => Promise<void>;
}

/** 右上角「回報」清單（N 收合）：每則一張卡，對話紀錄＋按鈕。滑鼠鎖定時點不到，要先 Esc。 */
export class NotesPanel {
  readonly details = el('details', 'notes');
  private readonly summary = el('summary');
  private readonly list = el('div', 'note-list');

  constructor(
    parent: HTMLElement,
    private readonly opts: NotesPanelOptions,
  ) {
    this.details.append(this.summary, this.list);
    parent.append(this.details);
    this.render([]);
  }

  toggle(): void {
    this.details.open = !this.details.open;
  }

  render(notes: Note[]): void {
    const open = notes.filter((n) => n.status === 'open').length;
    const fixed = notes.filter((n) => n.status === 'fixed').length;
    this.summary.textContent = `回報（N）｜待處理 ${open}${fixed ? `、待你確認 ${fixed}` : ''}`;
    this.list.replaceChildren();
    if (!notes.length) this.list.append(el('p', 'muted', '還沒有回報。滑鼠鎖定時對準有問題的地方按 M，寫一句話。'));
    // 待你確認的放最前面，再來待處理、確認過的
    const order: NoteStatus[] = ['fixed', 'open', 'done'];
    for (const n of [...notes].sort((a, b) => order.indexOf(a.status) - order.indexOf(b.status) || a.id - b.id)) this.list.append(this.card(n));
  }

  private card(n: Note): HTMLElement {
    const card = el('div', `note s-${n.status}`);
    const head = el('div', 'head');
    const dot = el('span', 'dot');
    dot.style.background = STATUS_COLOR[n.status];
    head.append(dot, el('b', '', noteTitle(n)), el('span', 'status', STATUS_LABEL[n.status]));
    card.append(head);
    for (const m of n.thread.slice(1)) {
      const p = el('p', `msg ${m.from}`, `${m.from === 'agent' ? 'Claude' : '你'}：${m.text}`);
      if (m.image) {
        const a = el('a', '', ' 看對照圖');
        a.href = `${this.opts.base}/回報/${encodeURIComponent(m.image)}`;
        a.target = '_blank';
        p.append(a);
      }
      card.append(p);
    }
    const row = el('div', 'row');
    const btn = (label: string, f: () => void, cls = '') => {
      const b = el('button', cls, label);
      b.addEventListener('click', f);
      row.append(b);
      return b;
    };
    btn('到這裡', () => this.opts.goTo(n));
    if (n.status === 'fixed') btn('確認修好', () => void this.opts.act(n, 'done'), 'primary');
    if (n.status !== 'open') btn('還沒好', () => void this.opts.act(n, 'reopen'));
    else btn('補充', () => void this.opts.act(n, 'reply'));
    const del = btn('刪除', () => {
      if (del.dataset.armed) return void this.opts.act(n, 'delete');
      del.dataset.armed = '1';
      del.textContent = '再按一次刪除';
    });
    card.append(row);
    return card;
  }
}
