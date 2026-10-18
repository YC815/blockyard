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

/** root 底下含 scene.json 的資料夾名稱。 */
export function listScenes(root: string): string[] {
  if (!existsSync(root)) return [];
  return readdirSync(root, { withFileTypes: true })
    .filter((d) => d.isDirectory() && existsSync(path.join(root, d.name, 'scene.json')))
    .map((d) => d.name)
    .sort();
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
function sendFile(res: ServerResponse, file: string): void {
  let fd: number;
  try {
    fd = openSync(file, 'r');
  } catch (e) {
    return fail(res, MISSING.has((e as NodeJS.ErrnoException).code ?? '') ? 404 : 500);
  }
  let status: 200 | 404 | 500 = 200;
  try {
    if (!fstatSync(fd).isFile()) status = 404;
  } catch {
    status = 500;
  }
  if (status !== 200) {
    closeSync(fd);
    return fail(res, status);
  }
  res.setHeader('Content-Type', TYPES[path.extname(file).toLowerCase()] ?? 'application/octet-stream');
  res.setHeader('Cache-Control', 'no-cache');
  const stream = createReadStream(file, { fd });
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
    sendFile(res, file);
  };
}
