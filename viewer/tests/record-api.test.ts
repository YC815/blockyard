import { spawn } from 'node:child_process';
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import type { AddressInfo } from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { apiHandler } from '../api-middleware';
import { JobRunner } from '../jobs';
import { asq, type Exec, osascriptArgs, PasswordCanceled, shq } from '../record-api';

const root = mkdtempSync(path.join(os.tmpdir(), 'rec-'));
const projects = path.join(root, 'data/projects');
const runDir = path.join(root, 'data/run/record');
mkdirSync(path.join(projects, '學校'), { recursive: true });
writeFileSync(path.join(projects, '.current'), '學校\n');
writeFileSync(path.join(projects, '學校/project.json'), '{}');

// 假的 scan：record 寫一個 status.json、等 control 檔出現 quit 才結束；doctor 印兩行
const scan = path.join(root, 'scan/.venv/bin/scan');
mkdirSync(path.dirname(scan), { recursive: true });
writeFileSync(
  scan,
  `#!/bin/bash
echo "args: $@"
if [[ "$1" == doctor ]]; then echo "[PASS] 相機：ok"; echo "[FAIL] 磁碟：滿了"; exit 1; fi
while [[ $# -gt 0 ]]; do [[ "$1" == --ui-dir ]] && UI="$2"; shift; done
echo '{"pid":'$$',"recording":"x-01","seconds":2,"frames":9,"drops":0,"warns":["暗"],"error":null}' > "$UI/status.json"
printf '\\xff\\xd8fake' > "$UI/preview.jpg"
for i in $(seq 100); do
  if [[ -f "$UI/control" ]]; then
    echo '{"pid":'$$',"done":true,"summary":"完成","exit_code":0}' > "$UI/status.json"; exit 0
  fi
  sleep 0.1
done
exit 3
`,
);
chmodSync(scan, 0o755);

const calls: { cmd: string; admin: boolean }[] = [];
let mode: 'real' | 'cancel' | 'fail' = 'real';
const exec: Exec = async (cmd, { admin }) => {
  calls.push({ cmd, admin });
  if (mode === 'cancel') throw new PasswordCanceled('x');
  if (mode === 'fail') throw new Error('boom');
  spawn('sh', ['-c', cmd], { stdio: 'ignore', detached: true }).unref();
};

const runner = new JobRunner({ root, caffeinate: false });
const server = createServer(apiHandler({ runner, exec, fakeCamera: undefined }));
let base = '';
beforeAll(async () => {
  await new Promise<void>((r) => server.listen(0, '127.0.0.1', r));
  base = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
});
afterAll(() => server.close());

const post = (p: string, body: unknown = {}) =>
  fetch(base + p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
const getJson = async (p: string) => (await fetch(base + p)).json();
const until = async (f: () => Promise<boolean>, ms = 5000) => {
  const t = Date.now();
  while (Date.now() - t < ms) {
    if (await f()) return;
    await new Promise((r) => setTimeout(r, 50));
  }
  throw new Error('timeout');
};

describe('shell / osascript quoting', () => {
  it('quotes single quotes for sh and double quotes/backslashes for AppleScript', () => {
    expect(shq("a'b c")).toBe(`'a'\\''b c'`);
    expect(asq('a"b\\c')).toBe('"a\\"b\\\\c"');
    const args = osascriptArgs(`echo "hi" 'x'`, 'p');
    expect(args[0]).toBe('-e');
    expect(args[1]).toBe(`do shell script "echo \\"hi\\" 'x'" with administrator privileges with prompt "p"`);
  });

  it('a name with quotes cannot escape the shell command', async () => {
    // 名稱被 validName 擋掉，不會走到 shell
    expect((await post('/record/start', { name: `x'; rm -rf ~ #` })).status).toBe(400);
    expect((await post('/record/start', { name: '' })).status).toBe(400);
  });
});

describe('record api', () => {
  it('cancelled password: 409, nothing left behind', async () => {
    mode = 'cancel';
    const res = await post('/record/start', { name: '二樓' });
    expect(res.status).toBe(409);
    expect((await res.json()).error).toBe('沒有輸入密碼，沒開始錄');
    expect(existsSync(path.join(runDir, 'log'))).toBe(false);
    expect((await getJson('/record/status')).started).toBe(false);
    mode = 'fail';
    expect((await post('/record/start', { name: '二樓' })).status).toBe(500);
    mode = 'real';
  });

  it('start -> status -> preview -> control -> done', async () => {
    expect((await post('/record/control', { cmd: 'toggle' })).status).toBe(409); // 沒在跑
    const res = await post('/record/start', { name: '二樓' });
    expect(res.status).toBe(200);
    const last = calls[calls.length - 1];
    expect(last.admin).toBe(true);
    expect(last.cmd).toContain(`'${path.join(root, 'scan/.venv/bin/scan')}' 'record' '--project' '${path.join(projects, '學校')}' '--name' '二樓' '--ae-max-ratio' '0.3' '--auto-start' '--ui-dir' '${runDir}'`);
    expect(last.cmd).not.toContain('--fake');

    await until(async () => (await getJson('/record/status')).status?.frames === 9);
    const st = await getJson('/record/status');
    expect([st.running, st.done, st.status.warns]).toEqual([true, false, ['暗']]);
    expect(st.log).toContain('args: record');
    expect((await post('/record/start', { name: 'b' })).status).toBe(409); // 已經在跑

    const img = await fetch(`${base}/record/preview.jpg`);
    expect([img.status, img.headers.get('content-type'), img.headers.get('cache-control')]).toEqual([200, 'image/jpeg', 'no-store']);
    expect(new Uint8Array(await img.arrayBuffer()).slice(0, 2)).toEqual(new Uint8Array([0xff, 0xd8]));

    expect((await post('/record/control', { cmd: 'nope' })).status).toBe(400);
    expect((await post('/record/control', { cmd: 'quit' })).status).toBe(200);
    expect(readFileSync(path.join(runDir, 'control'), 'utf8')).toBe('quit\n');
    await until(async () => (await getJson('/record/status')).done);
    const done = await getJson('/record/status');
    expect([done.running, done.status.summary, done.status.exit_code, done.error]).toEqual([false, '完成', 0, null]);
    expect(done.log).not.toContain('[EXIT');
  }, 15000);

  it('a process that dies without writing done is reported as an error', async () => {
    writeFileSync(path.join(runDir, 'log'), 'args\n[EXIT:137]\n');
    writeFileSync(path.join(runDir, 'status.json'), '{"pid":1,"recording":"x","frames":3}');
    const st = await getJson('/record/status');
    expect([st.running, st.done, st.error]).toEqual([false, true, '錄影行程意外結束']);
  });

  it('no project selected: 400', async () => {
    writeFileSync(path.join(projects, '.current'), '不存在\n');
    expect((await post('/record/start', { name: 'a' })).status).toBe(400);
    writeFileSync(path.join(projects, '.current'), '學校\n');
  });

  it('SCAN_FAKE_CAMERA style fakeCamera: no admin, adds --fake', async () => {
    const s2 = createServer(apiHandler({ runner, exec, fakeCamera: '/tum/dir' }));
    await new Promise<void>((r) => s2.listen(0, '127.0.0.1', r));
    const b2 = `http://127.0.0.1:${(s2.address() as AddressInfo).port}`;
    const res = await fetch(`${b2}/record/start`, { method: 'POST', body: JSON.stringify({ name: 'f' }) });
    expect(res.status).toBe(200);
    const last = calls[calls.length - 1];
    expect(last.admin).toBe(false);
    expect(last.cmd).toContain(`'--fake' '/tum/dir'`);
    await until(async () => (await getJson('/record/status')).status?.frames === 9);
    writeFileSync(path.join(runDir, 'control'), 'quit\n');
    await until(async () => (await getJson('/record/status')).done);
    s2.close();
  }, 15000);
});

describe('doctor api', () => {
  it('runs scan doctor, counts PASS/FAIL, knows when finished', async () => {
    expect(await getJson('/doctor')).toMatchObject({ started: false, done: false });
    expect((await post('/doctor')).status).toBe(200);
    await until(async () => (await getJson('/doctor')).done);
    const d = await getJson('/doctor');
    expect([d.pass, d.fail, d.ok, d.running]).toEqual([1, 1, false, false]);
    expect(d.log).toContain('[FAIL] 磁碟：滿了');
    expect(d.log).not.toContain('[EXIT');
    expect(calls[calls.length - 1].cmd).toContain(`'doctor'`);
  });

  it('cancelled password: 409', async () => {
    mode = 'cancel';
    expect((await post('/doctor')).status).toBe(409);
    mode = 'real';
  });
});
