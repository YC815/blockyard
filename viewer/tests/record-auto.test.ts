import { spawn } from 'node:child_process';
import { chmodSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import type { AddressInfo } from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { apiHandler } from '../api-middleware';
import { JobRunner } from '../jobs';
import type { Exec } from '../record-api';

// 錄影正常結束時，這次新出現的段自動排正式模型。假的 scan：start 時建一段（錄完才有 raw/frames.csv），收到 quit 就以 FAIL 環境變數決定結束碼。
const root = mkdtempSync(path.join(os.tmpdir(), 'rec-auto-'));
const projects = path.join(root, 'data/projects');
const segs = path.join(projects, '學校/段');
mkdirSync(path.join(segs, '20260101-000000_舊的/raw'), { recursive: true });
writeFileSync(path.join(segs, '20260101-000000_舊的/raw/frames.csv'), 'h\n');
writeFileSync(path.join(projects, '.current'), '學校\n');
writeFileSync(path.join(projects, '學校/project.json'), '{}');

const scan = path.join(root, 'scan/.venv/bin/scan');
mkdirSync(path.dirname(scan), { recursive: true });
writeFileSync(
  scan,
  `#!/bin/bash
while [[ $# -gt 0 ]]; do [[ "$1" == --ui-dir ]] && UI="$2"; [[ "$1" == --project ]] && P="$2"; [[ "$1" == --name ]] && N="$2"; shift; done
SEG="$P/段/20261111-1111$RANDOM""_$N"
mkdir -p "$SEG/raw"
echo '{"pid":'$$',"recording":"x"}' > "$UI/status.json"
for i in $(seq 100); do
  if [[ -f "$UI/control" ]]; then
    [[ "$N" == crash ]] && exit 3
    [[ "$N" != noframes ]] && echo h > "$SEG/raw/frames.csv"
    exit 0
  fi
  sleep 0.1
done
exit 4
`,
);
chmodSync(scan, 0o755);

const exec: Exec = async (cmd) => void spawn('sh', ['-c', cmd], { stdio: 'ignore', detached: true }).unref();
const runner = new JobRunner({ root, caffeinate: false });
const server = createServer(apiHandler({ runner, exec }));
let base = '';
beforeAll(async () => {
  await new Promise<void>((r) => server.listen(0, '127.0.0.1', r));
  base = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
});
afterAll(() => {
  server.close();
  rmSync(root, { recursive: true, force: true });
});

const post = (p: string, body: unknown = {}) => fetch(base + p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function recordAndQuit(name: string): Promise<void> {
  expect((await post('/record/start', { name })).status).toBe(200);
  await sleep(500);
  expect((await post('/record/control', { cmd: 'quit' })).status).toBe(200);
  for (let i = 0; i < 40; i++) {
    await sleep(100);
    if (!(await (await fetch(base + '/record/status')).json()).running) break;
  }
}

describe('錄完自動量尺寸', () => {
  it('不正常結束或沒錄完的段不排', async () => {
    await recordAndQuit('crash');
    await sleep(2500); // 輪詢間隔 2 秒
    expect(runner.list()).toEqual([]);
    await recordAndQuit('noframes');
    await sleep(2500);
    expect(runner.list()).toEqual([]);
  }, 20000);

  it('正常結束：新出現的段排一次正式模型，舊的段不動', async () => {
    await recordAndQuit('教室');
    await sleep(2500);
    const jobs = runner.list();
    expect(jobs).toHaveLength(1);
    expect(jobs[0]).toMatchObject({ kind: 'build', project: '學校', status: 'queued' });
    expect(jobs[0].segment).toMatch(/_教室$/);
    await fetch(base + '/record/status'); // 之後看狀態也不會重複排
    await sleep(300);
    expect(runner.list()).toHaveLength(1);
  }, 20000);
});
