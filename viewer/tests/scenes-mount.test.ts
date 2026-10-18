import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import type { AddressInfo } from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { createServer, preview, type PreviewServer, type ViteDevServer } from 'vite';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';

// vite.config.ts 用 server.middlewares.use('/scenes', …) 掛載（Connect 會把 /scenes 前綴剝掉）；
// 這裡真的把 Vite 的 dev server 與 preview server 開起來，從網路打 /scenes，驗證掛載那段。
const viewerRoot = path.resolve(import.meta.dirname, '..');
const configFile = path.join(viewerRoot, 'vite.config.ts');
const glb = Buffer.from([0x67, 0x6c, 0x54, 0x46, 0, 1, 2, 3]);

const tmp = mkdtempSync(path.join(os.tmpdir(), 'scenes-mount-'));
const scenesRoot = path.join(tmp, 'build');
const emptyOutDir = path.join(tmp, 'dist'); // preview 要求 build.outDir 存在

/** vite.config.ts 在載入設定時讀 SCAN_BUILD_DIR，所以只要在 createServer／preview 這段期間設好就行。 */
async function withScenesDir<T>(start: () => Promise<T>): Promise<T> {
  const before = process.env.SCAN_BUILD_DIR;
  process.env.SCAN_BUILD_DIR = scenesRoot;
  try {
    return await start();
  } finally {
    if (before === undefined) delete process.env.SCAN_BUILD_DIR;
    else process.env.SCAN_BUILD_DIR = before;
  }
}

function portOf(s: ViteDevServer | PreviewServer): number {
  const http = s.httpServer; // middleware 模式才會是 null，這裡不是
  if (!http) throw new Error('Vite 沒有開 http server');
  return (http.address() as AddressInfo).port;
}

/** 打 /scenes/…，確認 Connect 把前綴剝掉後 handler 照常運作。 */
function behavesLikeScenesEndpoint(base: () => string) {
  it('lists the scene at /scenes/index.json', async () => {
    const res = await fetch(`${base()}/scenes/index.json`);
    expect(res.status).toBe(200);
    expect(res.headers.get('content-type')).toBe('application/json; charset=utf-8');
    expect(await res.json()).toEqual(['room']);
  });

  it('serves a scene file with its content type', async () => {
    const res = await fetch(`${base()}/scenes/room/scene.glb`);
    expect(res.status).toBe(200);
    expect(res.headers.get('content-type')).toBe('model/gltf-binary');
    expect(Buffer.from(await res.arrayBuffer()).equals(glb)).toBe(true);
  });

  it('answers 404 for a scene that does not exist (not the HTML page)', async () => {
    const res = await fetch(`${base()}/scenes/nope/scene.json`);
    expect(res.status).toBe(404);
    expect(res.headers.get('content-type')).not.toContain('text/html');
  });
}

beforeAll(() => {
  mkdirSync(path.join(scenesRoot, 'room'), { recursive: true });
  writeFileSync(path.join(scenesRoot, 'room', 'scene.json'), '{"name":"room"}');
  writeFileSync(path.join(scenesRoot, 'room', 'scene.glb'), glb);
  mkdirSync(emptyOutDir);
});
afterAll(() => rmSync(tmp, { recursive: true, force: true }));

describe('vite dev server mounts /scenes', () => {
  let server: ViteDevServer;
  let url = '';

  beforeAll(async () => {
    server = await withScenesDir(() =>
      createServer({
        configFile,
        root: viewerRoot,
        logLevel: 'silent',
        clearScreen: false,
        appType: 'custom',
        server: { host: '127.0.0.1', port: 0, hmr: false, watch: null },
        optimizeDeps: { noDiscovery: true },
      }),
    );
    await server.listen();
    url = `http://127.0.0.1:${portOf(server)}`;
  });
  afterAll(() => server.close());

  behavesLikeScenesEndpoint(() => url);
});

describe('vite preview server mounts /scenes', () => {
  let server: PreviewServer;
  let url = '';

  beforeAll(async () => {
    server = await withScenesDir(() =>
      preview({
        configFile,
        root: viewerRoot,
        logLevel: 'silent',
        clearScreen: false,
        build: { outDir: emptyOutDir },
        preview: { host: '127.0.0.1', port: 0 },
      }),
    );
    url = `http://127.0.0.1:${portOf(server)}`;
  });
  afterAll(() => server.close());

  behavesLikeScenesEndpoint(() => url);
});
