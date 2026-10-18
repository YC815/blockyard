import { closeSync, createReadStream, mkdirSync, mkdtempSync, type ReadStream, rmSync, writeFileSync } from 'node:fs';
import { createServer, request } from 'node:http';
import type { AddressInfo } from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { Readable } from 'node:stream';
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { scenesHandler } from '../scenes-middleware';

// 包一層 createReadStream：可以偷看 handler 開出來的串流，也可以在單次請求換成會出錯的假串流。
vi.mock('node:fs', async (importOriginal) => {
  const actual = await importOriginal<typeof import('node:fs')>();
  return { ...actual, createReadStream: vi.fn(actual.createReadStream) };
});

const realCreateReadStream = (await vi.importActual<typeof import('node:fs')>('node:fs')).createReadStream;
const created = () => vi.mocked(createReadStream).mock.results.map((r) => r.value as ReadStream);

describe('scenesHandler streaming errors', () => {
  const tmp = mkdtempSync(path.join(os.tmpdir(), 'scenes-stream-'));
  const root = path.join(tmp, 'build');
  const server = createServer(scenesHandler(root));
  let port = 0;

  beforeAll(async () => {
    mkdirSync(path.join(root, 'a'), { recursive: true });
    writeFileSync(path.join(root, 'a', 'scene.json'), '{}');
    writeFileSync(path.join(root, 'a', 'scene.glb'), Buffer.alloc(1024, 1));
    writeFileSync(path.join(root, 'a', 'big.glb'), Buffer.alloc(32 * 1024 * 1024, 2));
    await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
    port = (server.address() as AddressInfo).port;
  });
  afterAll(async () => {
    server.closeAllConnections();
    await new Promise<void>((resolve) => server.close(() => resolve()));
    rmSync(tmp, { recursive: true, force: true });
  });
  beforeEach(() => {
    vi.mocked(createReadStream).mockReset();
    vi.mocked(createReadStream).mockImplementation(realCreateReadStream);
  });

  /** 假串流：handler 已經開好 fd 了，假串流用不到，先關掉免得漏 fd。 */
  const fake = (readable: Readable) => (_file: unknown, opts: { fd: number }) => {
    closeSync(opts.fd);
    return readable;
  };

  const get = (urlPath: string, { stopAfterFirstChunk = false } = {}) =>
    new Promise<{ status: number; complete: boolean; bytes: number; abort: () => void }>((resolve, reject) => {
      const req = request({ host: '127.0.0.1', port, path: urlPath }, (res) => {
        let bytes = 0;
        const done = () => resolve({ status: res.statusCode!, complete: res.complete, bytes, abort: () => req.destroy() });
        res.on('data', (c: Buffer) => {
          bytes += c.length;
          if (stopAfterFirstChunk) {
            res.pause(); // 不再讀：伺服器那邊會因為塞住而停在檔案中間
            done();
          }
        });
        res.on('end', done);
        res.on('close', done);
        res.on('error', () => {}); // 連線被切斷時會有 ECONNRESET，交給 close 回報
      });
      req.on('error', reject);
      req.end();
    });

  it('closes the file once the download is complete', async () => {
    const res = await get('/a/scene.glb');
    expect([res.status, res.complete, res.bytes]).toEqual([200, true, 1024]);
    const [stream] = created();
    await vi.waitFor(() => expect(stream.closed).toBe(true));
  });

  it('answers 500 when the very first read fails, and keeps serving', async () => {
    vi.mocked(createReadStream).mockImplementationOnce(
      fake(new Readable({ read() { this.destroy(new Error('EIO')); } })) as never,
    );
    expect((await get('/a/scene.glb')).status).toBe(500);
    expect((await get('/a/scene.json')).status).toBe(200);
  });

  it('cuts the connection when a read fails after the first chunk was sent, and keeps serving', async () => {
    let sent = false;
    vi.mocked(createReadStream).mockImplementationOnce(
      fake(
        new Readable({
          read() {
            if (!sent) {
              sent = true;
              this.push(Buffer.alloc(1024, 7));
            } else setTimeout(() => this.destroy(new Error('EIO')), 50); // 讓第一塊先送出去
          },
        }),
      ) as never,
    );
    const res = await get('/a/scene.glb');
    expect([res.status, res.complete]).toEqual([200, false]);
    expect((await get('/a/scene.json')).status).toBe(200);
  });

  it('closes the file when the client goes away in the middle of a download', async () => {
    const res = await get('/a/big.glb', { stopAfterFirstChunk: true });
    expect(res.status).toBe(200);
    const [stream] = created();
    expect(stream.destroyed).toBe(false); // 檔案還沒讀完
    res.abort();
    await vi.waitFor(() => expect(stream.closed).toBe(true));
    expect((await get('/a/scene.json')).status).toBe(200);
  });
});
