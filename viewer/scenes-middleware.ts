import { createReadStream, existsSync, readdirSync, statSync } from 'node:fs';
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

/** /scenes 之後的網址 → root 底下的檔案路徑；想跳出 root（../）回 null。 */
export function resolveScenePath(root: string, url: string): string | null {
  const rel = decodeURIComponent(url.split('?')[0]).replace(/^\/+/, '');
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

export function scenesHandler(root: string) {
  return (req: IncomingMessage, res: ServerResponse): void => {
    const url = req.url ?? '/';
    if (url === '/index.json' || url.startsWith('/index.json?')) {
      res.setHeader('Content-Type', TYPES['.json']);
      res.end(JSON.stringify(listScenes(root)));
      return;
    }
    const file = resolveScenePath(root, url);
    if (!file || !existsSync(file) || !statSync(file).isFile()) {
      res.statusCode = 404;
      res.end('not found');
      return;
    }
    res.setHeader('Content-Type', TYPES[path.extname(file).toLowerCase()] ?? 'application/octet-stream');
    res.setHeader('Cache-Control', 'no-cache');
    createReadStream(file).pipe(res);
  };
}
