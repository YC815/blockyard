import { closeSync, createReadStream, existsSync, fstatSync, openSync, readdirSync } from 'node:fs';
import type { IncomingMessage, ServerResponse } from 'node:http';
import path from 'node:path';

const TYPES: Record<string, string> = {
  '.json': 'application/json; charset=utf-8',
  '.glb': 'model/gltf-binary',
  '.bin': 'application/octet-stream',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.webp': 'image/webp',
  '.mp4': 'video/mp4',
};

/** openSync 丟這些錯誤碼＝「沒有這個檔案」：路徑中間有一段其實是檔案、名字太長、網址帶 NUL 字元，都跟不存在一樣回 404。 */
const MISSING = new Set(['ENOENT', 'ENOTDIR', 'ENAMETOOLONG', 'ERR_INVALID_ARG_VALUE']);

/** /scenes 之後的網址 → root 底下的檔案路徑；想跳出 root（../）或網址壞掉（%E0%A4%A）回 null。 */
export function resolveScenePath(root: string, url: string): string | null {
  let rel: string;
  try {
    rel = decodeURIComponent(url.split('?')[0]).replace(/^\/+/, '');
  } catch {
    return null;
  }
  const base = path.resolve(root);
  const full = path.resolve(base, rel);
  return full.startsWith(base + path.sep) ? full : null;
}

/** 找場景時不進去的資料夾：原始錄影、中間檔、網格原檔、工作紀錄（裡面檔案很多，又不會有 scene.json） */
const SKIP = new Set(['raw', 'work', 'export', '工作紀錄']);

/**
 * root 底下含 scene.json 的資料夾，回傳相對路徑（場景 ID），例如「學校/段/20261019-083015_跨域-01/模型」。
 * 找到 scene.json 就不再往下；最多往下 4 層（data/projects/<專案>/段/<段>/模型），. 開頭的跳過。
 */
export function listScenes(root: string, depth = 4): string[] {
  const out: string[] = [];
  const walk = (dir: string, rel: string, left: number) => {
    let entries;
    try {
      entries = readdirSync(dir, { withFileTypes: true });
    } catch {
      return; // 不存在或剛好被刪掉
    }
    for (const d of entries) {
      if (!d.isDirectory() || d.name.startsWith('.') || SKIP.has(d.name)) continue;
      const full = path.join(dir, d.name);
      const id = rel ? `${rel}/${d.name}` : d.name;
      if (existsSync(path.join(full, 'scene.json'))) out.push(id);
      else if (left > 1) walk(full, id, left - 1);
    }
  };
  walk(root, '', depth);
  return out.sort();
}

function fail(res: ServerResponse, status: 404 | 500): void {
  res.statusCode = status;
  res.setHeader('Content-Type', 'text/plain; charset=utf-8');
  res.end(status === 404 ? 'not found' : 'read error');
}

/**
 * 先開檔，再用同一個 fd 判斷是不是檔案、讀出來：stat 與開檔之間沒有空窗，scan build 中途換掉資料夾也不影響已經開著的檔案。
 * 找不到回 404，其他打不開的原因（沒有讀取權限…）回 500，都不會丟出未捕捉的例外。
 */
/** 「bytes=a-b」「bytes=a-」「bytes=-n」→ [start, end]（含）；不合法或超出回 null（整個檔案照常送） */
export function parseRange(header: string | undefined, size: number): [number, number] | null {
  const m = header?.match(/^bytes=(\d*)-(\d*)$/);
  if (!m || (m[1] === '' && m[2] === '')) return null;
  const [start, end] = m[1] === '' ? [Math.max(0, size - Number(m[2])), size - 1] : [Number(m[1]), m[2] === '' ? size - 1 : Math.min(Number(m[2]), size - 1)];
  return start <= end && start < size ? [start, end] : null;
}

function sendFile(res: ServerResponse, file: string, range?: string): void {
  let fd: number;
  try {
    fd = openSync(file, 'r');
  } catch (e) {
    return fail(res, MISSING.has((e as NodeJS.ErrnoException).code ?? '') ? 404 : 500);
  }
  let status: 200 | 404 | 500 = 200;
  let size = 0;
  let mtime = new Date(0);
  try {
    const st = fstatSync(fd);
    if (!st.isFile()) status = 404;
    size = st.size;
    mtime = st.mtime;
  } catch {
    status = 500;
  }
  if (status !== 200) {
    closeSync(fd);
    return fail(res, status);
  }
  res.setHeader('Content-Type', TYPES[path.extname(file).toLowerCase()] ?? 'application/octet-stream');
  res.setHeader('Cache-Control', 'no-cache');
  res.setHeader('Last-Modified', mtime.toUTCString());
  res.setHeader('Accept-Ranges', 'bytes');
  // 影片要能跳著讀（Safari 沒有 Range 回應不播）
  const r = parseRange(range, size);
  if (r) {
    res.statusCode = 206;
    res.setHeader('Content-Range', `bytes ${r[0]}-${r[1]}/${size}`);
    res.setHeader('Content-Length', String(r[1] - r[0] + 1));
  }
  const stream = createReadStream(file, r ? { fd, start: r[0], end: r[1] } : { fd });
  // 讀檔出錯：第一個位元組還沒送出去就回 500（連線留著，下一個請求照常）；已經送出一部分就只能中斷連線。
  // 不用 stream.pipeline：它出錯時一律 destroy res，連 500 都回完了還會把 keep-alive 連線砍掉，client 重用那條連線就失敗。
  stream.on('error', () => {
    if (res.headersSent) res.destroy();
    else fail(res, 500);
  });
  // client 中途斷線（或正常結束後）：把檔案串流關掉，fd 跟著關
  res.on('close', () => stream.destroy());
  stream.pipe(res);
}

export function scenesHandler(root: string) {
  return (req: IncomingMessage, res: ServerResponse): void => {
    const url = req.url ?? '/';
    if (url === '/index.json' || url.startsWith('/index.json?')) {
      res.setHeader('Content-Type', TYPES['.json']);
      res.end(JSON.stringify(listScenes(root)));
      return;
    }
    const file = resolveScenePath(root, url);
    if (!file) return fail(res, 404);
    sendFile(res, file, req.headers.range);
  };
}
