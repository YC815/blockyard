import { type FitItem, type GameFit, itemLabel, itemText, summarizeFit } from './game';

// 網頁漫遊右上角的遊戲版面板：切換遊戲版／掃描版的按鈕，和可收合的家具清單摘要（各類型件數、推測的、被拿掉的、點到的那件）。
// 滑鼠鎖定時點不到面板，所以都有按鍵：G 切換、I 收合；點家具是鎖定時對準準星點一下。

function el<K extends keyof HTMLElementTagNameMap>(tag: K, cls = '', text = ''): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text) e.textContent = text;
  return e;
}

/** 一件家具的一行：「椅子（chair）　平面圖 7 號桌下方」 */
function itemRow(it: FitItem): HTMLElement {
  const li = el('li');
  li.append(el('span', 'name', itemLabel(it)), el('span', 'from', it.from || '（清單沒寫依據）'));
  return li;
}

export interface GamePanelOptions {
  name: string;
  fit: GameFit | null;
  /** 有對應的掃描版才給；沒有就不放切換鈕 */
  onSwitch?: () => void;
}

export class GamePanel {
  private readonly root = el('div', 'game-panel');
  private readonly button = el('button', 'switch');
  private readonly details = el('details');
  private readonly picked = el('div', 'picked');

  constructor(parent: HTMLElement, opts: GamePanelOptions) {
    if (opts.onSwitch) {
      const onSwitch = opts.onSwitch;
      this.button.addEventListener('click', () => onSwitch());
      this.root.append(this.button);
      this.setMode(false);
    }
    const summary = el('summary', '', `遊戲版「${opts.name}」家具清單（I）`);
    this.details.append(summary);
    const fit = opts.fit;
    if (!fit) {
      this.details.append(el('p', 'muted', '讀不到 instances.fit.json（可能還在建置），沒有家具資訊。'));
    } else {
      const s = summarizeFit(fit);
      this.details.append(el('p', '', `${s.items} 件家具，推測的 ${s.unsure} 件，被拿掉 ${s.removed} 件`));
      const types = el('ul', 'types');
      for (const t of s.types) types.append(el('li', '', `${t.label} ${t.count}${t.unsure ? `（推測 ${t.unsure}）` : ''}`));
      this.details.append(types);
      const unsure = fit.items.filter((it) => !it.sure);
      if (unsure.length) this.list(`推測的（sure: false）${unsure.length} 件`, unsure);
      if (fit.removed.length) this.list(`推測但掃描裡找不到、已拿掉 ${fit.removed.length} 件`, fit.removed);
      this.picked.textContent = fit.yawDeg !== null ? '滑鼠鎖定時對準家具（畫面中央的點）點一下，這裡顯示它的判斷依據。' : '清單沒有 frame（房間座標），不能點家具。';
      this.details.append(this.picked);
    }
    this.root.append(this.details);
    parent.append(this.root);
  }

  private list(title: string, items: FitItem[]): void {
    const box = el('details', 'sub');
    const ul = el('ul', 'items');
    for (const it of items) ul.append(itemRow(it));
    box.append(el('summary', '', title), ul);
    this.details.append(box);
  }

  /** scan＝目前顯示掃描版 */
  setMode(scan: boolean, busy = false): void {
    this.button.disabled = busy;
    this.button.textContent = busy ? '載入中…' : scan ? '切回遊戲版（G）' : '切到掃描版（G）';
  }

  toggle(): void {
    this.details.open = !this.details.open;
  }

  /** 點到的家具；null＝沒點到 */
  select(it: FitItem | null): void {
    this.picked.textContent = it ? itemText(it) : '那裡沒有清單上的家具（牆、地板，或清單外的東西）。';
    if (it) this.details.open = true;
  }
}
