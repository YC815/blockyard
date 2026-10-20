import { chmodSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { createServer, request } from 'node:http';
import type { AddressInfo } from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { listScenes, parseRange, resolveScenePath, scenesHandler } from '../scenes-middleware';

describe('scenes middleware', () => {
  it('resolves files inside the root', () => {
    expect(resolveScenePath('/data/build', '/room/scene.json?x=1')).toBe(path.resolve('/data/build/room/scene.json'));
  });
  it('blocks path traversal', () => {
    expect(resolveScenePath('/data/build', '/../secret')).toBeNull();
    expect(resolveScenePath('/data/build', '/%2e%2e/secret')).toBeNull();
    expect(resolveScenePath('/data/build', '/')).toBeNull();
  });
  it('lists folders that contain scene.json', () => {
    const root = mkdtempSync(path.join(os.tmpdir(), 'scenes-'));
    try {
      mkdirSync(path.join(root, 'b'));
      mkdirSync(path.join(root, 'a'));
      writeFileSync(path.join(root, 'a', 'scene.json'), '{}');
      expect(listScenes(root)).toEqual(['a']);
      expect(listScenes(path.join(root, 'missing'))).toEqual([]);
    } finally {
      rmSync(root, { recursive: true, force: true }); // brief 原本不清，每跑一次測試就在 tmp 留一個資料夾
    }
  });
});

describe('parseRange', () => {
  it('reads byte ranges for video seeking and ignores bad ones', () => {
    expect(parseRange('bytes=0-99', 1000)).toEqual([0, 99]);
    expect(parseRange('bytes=900-', 1000)).toEqual([900, 999]);
    expect(parseRange('bytes=-100', 1000)).toEqual([900, 999]);
    expect(parseRange('bytes=0-5000', 1000)).toEqual([0, 999]);
    for (const bad of [undefined, 'bytes=-', 'bytes=1000-', 'bytes=5-1', 'items=0-1', 'bytes=0-1,5-9']) expect(parseRange(bad, 1000)).toBeNull();
  });
});

describe('scenesHandler over http', () => {
  const tmp = mkdtempSync(path.join(os.tmpdir(), 'scenes-http-'));
  const root = path.join(tmp, 'build');
  const glb = Buffer.from([0x67, 0x6c, 0x54, 0x46, 0, 1, 2, 3]);
  const server = createServer(scenesHandler(root));
  let port = 0;

  beforeAll(async () => {
    mkdirSync(path.join(root, 'a'), { recursive: true });
    mkdirSync(path.join(root, 'b')); // 沒有 scene.json：不是場景
    writeFileSync(path.join(root, 'a', 'scene.json'), '{"name":"a"}');
    writeFileSync(path.join(root, 'a', 'scene.glb'), glb);
    writeFileSync(path.join(tmp, 'secret.txt'), 'top secret');
    mkdirSync(path.join(tmp, 'build-secret')); // 名字以 root 開頭的鄰居資料夾：只比字串前綴的檢查會放行
    writeFileSync(path.join(tmp, 'build-secret', 'loot.txt'), 'top secret');
    await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
    port = (server.address() as AddressInfo).port;
  });
  afterAll(async () => {
    await new Promise<void>((resolve) => server.close(() => resolve()));
    rmSync(tmp, { recursive: true, force: true });
  });

  // 用原始路徑送出去（fetch 會先把 .. 正規化掉，測不到路徑穿越）
  const get = (urlPath: string) =>
    new Promise<{ status: number; type: string | undefined; body: Buffer }>((resolve, reject) => {
      request({ host: '127.0.0.1', port, path: urlPath }, (res) => {
        const chunks: Buffer[] = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => resolve({ status: res.statusCode!, type: res.headers['content-type'], body: Buffer.concat(chunks) }));
      })
        .on('error', reject)
        .end();
    });

  it('lists scenes at /index.json', async () => {
    const res = await get('/index.json');
    expect(res.status).toBe(200);
    expect(res.type).toBe('application/json; charset=utf-8');
    expect(JSON.parse(res.body.toString())).toEqual(['a']);
    expect(JSON.parse((await get('/index.json?x=1')).body.toString())).toEqual(['a']);
  });

  it('serves files with the right content type', async () => {
    const json = await get('/a/scene.json');
    expect([json.status, json.type, json.body.toString()]).toEqual([200, 'application/json; charset=utf-8', '{"name":"a"}']);
    const model = await get('/a/scene.glb');
    expect([model.status, model.type]).toEqual([200, 'model/gltf-binary']);
    expect(model.body.equals(glb)).toBe(true);
  });

  it('answers 404 for missing files, folders and anything outside the root', async () => {
    for (const p of [
      '/a/missing.glb',
      '/a',
      '/nope/scene.json',
      '/../secret.txt',
      '/%2e%2e/secret.txt',
      '/a/../../secret.txt',
      '/../build-secret/loot.txt',
      '/a/scene.json/extra', // 路徑中間有一段其實是檔案
      '/a/scene.json%00', // 網址帶 NUL 字元
      '/%E0%A4%A', // 壞掉的百分比編碼
    ]) {
      const res = await get(p);
      expect([p, res.status]).toEqual([p, 404]);
      expect(res.body.toString()).not.toContain('top secret');
    }
  });

  it.skipIf(process.getuid?.() === 0)('answers 500 when a file cannot be read, and keeps serving', async () => {
    const file = path.join(root, 'a', 'scene.glb');
    chmodSync(file, 0o000);
    try {
      expect((await get('/a/scene.glb')).status).toBe(500);
      expect((await get('/index.json')).status).toBe(200); // 伺服器還活著
    } finally {
      chmodSync(file, 0o644);
    }
  });
});
