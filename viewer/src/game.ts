// 遊戲版（data/projects/<專案>/遊戲版/<名稱>/）：用掃描當參考重建的方塊格局＋參數化家具＋照片貼圖。
// instances.fit.json 是建置輸出（items、removed、frame），模型/ 跟掃描模型同一份 scene.json 合約。
// 管理頁的伺服器（projects.ts）與網頁漫遊（main.ts）共用：只放純函式，不 import node 或 three。

export interface FitStats {
  before_cm?: number;
  after_cm?: number;
  shift_cm?: number;
  turn_deg?: number;
  presence_cm?: number;
}

export interface FitItem {
  /** 清單的 id（合併場景是「模組名-id」）；沒寫是 '' */
  id: string;
  type: string;
  /** types 裡的 kind（DiningTable、ShellChair…），清單沒寫是 '' */
  kind: string;
  /** types 裡的 label（建置時從類別說明取的中文名），沒有是 '' */
  label: string;
  /** 房間座標（公尺）：u 往右、v 往下 */
  u: number;
  v: number;
  /** 家具本地 x 軸在房間的方向（度） */
  rot: number;
  /** false＝推測的（清單寫 sure: false） */
  sure: boolean;
  /** 判斷依據的說明 */
  from: string;
  fit: FitStats | null;
  /** 佔地：沿本地 x、z 的長度（公尺）；清單與 types 都沒寫就是 null */
  sizeX: number | null;
  sizeZ: number | null;
}

export interface GameFit {
  items: FitItem[];
  /** 推測但掃描裡找不到、被拿掉的 */
  removed: FitItem[];
  /** 房間座標的定義（frame.yaw_deg、frame.floor_y）；沒有就不能把點到的位置對回家具 */
  yawDeg: number | null;
  floorY: number | null;
  /** 單段做的遊戲版記的段資料夾名（舊的 scene.json 沒有 source 時拿來找掃描版） */
  segment: string | null;
}

const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const str = (v: unknown): string => (typeof v === 'string' ? v : '');
const obj = (v: unknown): Record<string, unknown> => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : {});

function parseItem(raw: unknown, types: Record<string, unknown>): FitItem | null {
  const it = obj(raw);
  const u = num(it.u);
  const v = num(it.v);
  if (typeof it.type !== 'string' || u === null || v === null) return null;
  const t = obj(types[it.type]);
  // 清單項目的尺寸蓋過 types 的（同 scan 的 build_furniture）
  const dim = (k: string) => num(it[k]) ?? num(t[k]);
  const f = obj(it.fit);
  return {
    id: str(it.id),
    type: it.type,
    kind: str(t.kind),
    label: str(t.label),
    u,
    v,
    rot: num(it.rot) ?? 0,
    sure: it.sure !== false,
    from: str(it.from),
    fit: it.fit && typeof it.fit === 'object' ? (f as FitStats) : null,
    sizeX: dim('length') ?? dim('width'),
    sizeZ: dim('depth'),
  };
}

/** instances.fit.json → GameFit；欄位缺了、格式不對的項目略過，不丟錯誤（建置中可能讀到舊的或寫一半的）。 */
export function parseFit(data: unknown): GameFit {
  const d = obj(data);
  const types = obj(d.types);
  const list = (v: unknown) => (Array.isArray(v) ? v.map((x) => parseItem(x, types)).filter((x): x is FitItem => x !== null) : []);
  const frame = obj(d.frame);
  return { items: list(d.items), removed: list(d.removed), yawDeg: num(frame.yaw_deg), floorY: num(frame.floor_y), segment: str(d.segment) || null };
}

/** types 的 kind → 給人看的名字 */
const KIND_LABEL: Record<string, string> = {
  DiningTable: '桌子',
  ShellChair: '椅子',
  BarStool: '高腳椅',
  BarTable: '高桌',
  Carrel: '隔板桌',
  Banquette: '長椅',
  Pendant: '吊燈',
  WallBoard: '白板',
  Workbench: '工作桌',
  Counter: '檯面',
  MetalStool: '金屬凳',
  GlassWall: '玻璃隔間',
  PhotoBox: '照片方塊',
};

/** 「桌子（table）」：中文名優先用建置寫的 label，再用 kind 對照表；都沒有只給 type */
export const itemLabel = (it: Pick<FitItem, 'type' | 'kind'> & { label?: string }) => {
  const name = it.label || KIND_LABEL[it.kind];
  return name ? `${name}（${it.type}）` : it.type;
};

export interface TypeCount {
  type: string;
  label: string;
  count: number;
  unsure: number;
}

export interface FitSummary {
  items: number;
  unsure: number;
  removed: number;
  /** 各類型件數，照清單裡第一次出現的順序 */
  types: TypeCount[];
}

export function summarizeFit(f: GameFit): FitSummary {
  const types = new Map<string, TypeCount>();
  for (const it of f.items) {
    let t = types.get(it.type);
    if (!t) types.set(it.type, (t = { type: it.type, label: itemLabel(it), count: 0, unsure: 0 }));
    t.count++;
    if (!it.sure) t.unsure++;
  }
  return { items: f.items.length, unsure: f.items.filter((it) => !it.sure).length, removed: f.removed.length, types: [...types.values()] };
}

/** 場景 ID「<專案>/遊戲版/<名稱>/模型」→ 專案與名稱；不是遊戲版回 null。 */
export function gameOf(sceneId: string): { project: string; name: string } | null {
  const m = sceneId.match(/^(.+)\/遊戲版\/([^/]+)\/模型$/);
  return m ? { project: m[1], name: m[2] } : null;
}

/** 資料夾名：不能跳出去（..、斜線）、不能是 . 開頭 */
const safe = (n: string) => n !== '' && !/[/\\\0]/.test(n) && !n.startsWith('.');

/**
 * 遊戲版對應的掃描模型的場景 ID（<專案>/段/<段>/模型 或 <專案>/場景/<場景>/模型）。
 * 優先用 scene.json 的 source（「段/<段>」「場景/<場景>」）；舊的沒有 source，就用 instances.fit.json 記的段。格式不對回 null。
 */
export function scanSourceId(project: string, source: string | null | undefined, segment?: string | null): string | null {
  const m = source?.match(/^(段|場景)\/([^/]+)$/);
  if (m && safe(m[2])) return `${project}/${m[1]}/${m[2]}/模型`;
  if (!source && segment && safe(segment)) return `${project}/段/${segment}/模型`;
  return null;
}

/** 世界 XZ → 房間座標 (u, v)（scan 的 to_room：轉 −yaw） */
export function toRoom(x: number, z: number, yawDeg: number): [number, number] {
  const a = (yawDeg * Math.PI) / 180;
  const c = Math.cos(a);
  const s = Math.sin(a);
  return [x * c + z * s, -x * s + z * c];
}

/** 房間座標 → 世界 XZ（scan 的 to_world） */
export function toWorld(u: number, v: number, yawDeg: number): [number, number] {
  const a = (yawDeg * Math.PI) / 180;
  const c = Math.cos(a);
  const s = Math.sin(a);
  return [u * c - v * s, u * s + v * c];
}

/** 沒寫尺寸的家具（椅子、吊燈）當成這麼大的方塊（公尺） */
const DEFAULT_SIZE = 0.45;

/** 家具佔地四個角（房間座標），本地 x 轉到 rot 度 */
export function footprint(it: FitItem): [number, number][] {
  const a = (it.rot * Math.PI) / 180;
  const ex: [number, number] = [Math.cos(a), Math.sin(a)];
  const ez: [number, number] = [-Math.sin(a), Math.cos(a)];
  const hx = (it.sizeX ?? DEFAULT_SIZE) / 2;
  const hz = (it.sizeZ ?? DEFAULT_SIZE) / 2;
  return [
    [-1, -1],
    [1, -1],
    [1, 1],
    [-1, 1],
  ].map(([i, j]) => [it.u + i * hx * ex[0] + j * hz * ez[0], it.v + i * hx * ex[1] + j * hz * ez[1]]);
}

/** (u, v) 到家具佔地（長方形）的距離，在裡面是 0 */
export function distanceTo(it: FitItem, u: number, v: number): number {
  const a = (it.rot * Math.PI) / 180;
  const du = u - it.u;
  const dv = v - it.v;
  const along = du * Math.cos(a) + dv * Math.sin(a);
  const across = -du * Math.sin(a) + dv * Math.cos(a);
  const ox = Math.max(Math.abs(along) - (it.sizeX ?? DEFAULT_SIZE) / 2, 0);
  const oz = Math.max(Math.abs(across) - (it.sizeZ ?? DEFAULT_SIZE) / 2, 0);
  return Math.hypot(ox, oz);
}

/**
 * 點到的位置（房間座標）最靠近的家具：佔地離它 maxDist 以內的挑最近的，一樣近（都在裡面）挑中心比較近的。
 * 只看平面：吊燈、白板貼牆的位置是建置時算的，這裡用清單上的座標，會差一點。
 */
export function nearestItem(items: FitItem[], u: number, v: number, maxDist = 0.3): FitItem | null {
  let best: FitItem | null = null;
  let bestKey = [Number.POSITIVE_INFINITY, Number.POSITIVE_INFINITY];
  for (const it of items) {
    const d = distanceTo(it, u, v);
    if (d > maxDist) continue;
    const key = [d, Math.hypot(u - it.u, v - it.v)];
    if (key[0] < bestKey[0] || (key[0] === bestKey[0] && key[1] < bestKey[1])) {
      best = it;
      bestKey = key;
    }
  }
  return best;
}

/** 點到的位置附近的家具（佔地離它 maxDist 以內），近的在前，最多 n 件：回報時一起記下來，agent 不用再猜是哪一件 */
export function nearbyItems(items: FitItem[], u: number, v: number, maxDist = 0.6, n = 3): { item: FitItem; dist: number }[] {
  return items
    .map((item) => ({ item, dist: distanceTo(item, u, v), center: Math.hypot(u - item.u, v - item.v) }))
    .filter((x) => x.dist <= maxDist)
    .sort((a, b) => a.dist - b.dist || a.center - b.center)
    .slice(0, n)
    .map(({ item, dist }) => ({ item, dist }));
}

/** 擬合結果一句話：「跟掃描差 6.3→6.1 cm、移 2.8 cm、轉 -7.5°、表面離掃描 6.1 cm」（presence＝家具表面到最近掃描點的中位距離，大＝那裡可能沒東西） */
export function fitText(f: FitStats | null): string {
  if (!f) return '';
  const parts: string[] = [];
  if (num(f.before_cm) !== null && num(f.after_cm) !== null) parts.push(`跟掃描差 ${f.before_cm}→${f.after_cm} cm`);
  if (num(f.shift_cm)) parts.push(`移 ${f.shift_cm} cm`);
  if (num(f.turn_deg)) parts.push(`轉 ${f.turn_deg}°`);
  if (num(f.presence_cm) !== null) parts.push(`表面離掃描 ${f.presence_cm} cm`);
  return parts.join('、');
}

/** 點到家具時顯示的說明：名稱、確定／推測、依據、擬合結果 */
export function itemText(it: FitItem): string {
  const lines = [`${itemLabel(it)}｜${it.sure ? '確定' : '推測的'}`, `依據：${it.from || '（清單沒寫）'}`];
  const f = fitText(it.fit);
  if (f) lines.push(`擬合：${f}`);
  return lines.join('\n');
}
