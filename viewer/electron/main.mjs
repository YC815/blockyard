// Blockyard：Electron 主行程。包住 vite preview（前端＋/api 背景工作），不改任何 UI。
import { app, BrowserWindow, dialog, Menu, Notification, powerSaveBlocker, shell } from 'electron';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { build, preview } from 'vite';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const PORT = 5273;
const ORIGIN = `http://localhost:${PORT}`;

// 從 Finder 開的 app 沒有 shell 的 PATH；背景工作要 uv、pnpm、ffmpeg 等
process.env.PATH = ['/opt/homebrew/bin', `${process.env.HOME}/.local/bin`, '/usr/local/bin', process.env.PATH].filter(Boolean).join(':');

app.setName('Blockyard');

let mainWin = null;
let server = null;
let blockerId = null;
let pollTimer = null;
const lastStatus = new Map();

function showMain() {
  if (!mainWin || mainWin.isDestroyed()) return;
  if (mainWin.isMinimized()) mainWin.restore();
  mainWin.show();
  mainWin.focus();
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', showMain);
  app.whenReady().then(main).catch(fail);
}

function fail(err) {
  console.error(err);
  dialog.showErrorBox('Blockyard 啟動失敗', String(err?.stack ?? err));
  app.exit(1);
}

async function isUp() {
  try {
    const r = await fetch(`${ORIGIN}/`, { signal: AbortSignal.timeout(1500) });
    return r.status < 500;
  } catch {
    return false;
  }
}

function newestMtime(p) {
  let st;
  try { st = fs.statSync(p); } catch { return 0; }
  if (!st.isDirectory()) return st.mtimeMs;
  let m = st.mtimeMs;
  for (const f of fs.readdirSync(p)) if (f !== 'node_modules' && f !== 'dist') m = Math.max(m, newestMtime(path.join(p, f)));
  return m;
}
function needsBuild() {
  const out = path.join(ROOT, 'dist/index.html');
  if (!fs.existsSync(out)) return true;
  const built = fs.statSync(out).mtimeMs;
  const srcs = ['src', 'index.html', 'draw.html', 'tour-render.html', 'vite.config.ts', 'package.json'];
  return srcs.some((s) => newestMtime(path.join(ROOT, s)) > built);
}

function openWindowHandler({ url }) {
  if (url.startsWith(`${ORIGIN}/`) || url === ORIGIN) {
    return { action: 'allow', overrideBrowserWindowOptions: { width: 1400, height: 900, title: 'Blockyard' } };
  }
  if (/^https?:|^mailto:/.test(url)) shell.openExternal(url);
  return { action: 'deny' };
}

app.on('web-contents-created', (_e, contents) => {
  contents.setWindowOpenHandler(openWindowHandler);
});

async function main() {
  buildMenu();
  let loading = new BrowserWindow({ width: 420, height: 200, frame: true, resizable: false, title: 'Blockyard', show: true });
  loading.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(
    '<body style="font:16px -apple-system;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;background:#16202a;color:#dff">準備中…</body>'));

  if (!(await isUp())) {
    if (needsBuild()) await build({ root: ROOT, logLevel: 'warn' });
    server = await preview({ root: ROOT, logLevel: 'warn', preview: { port: PORT, strictPort: true } });
  }

  mainWin = new BrowserWindow({ width: 1400, height: 900, title: 'Blockyard', show: false, webPreferences: { backgroundThrottling: false } });
  mainWin.once('ready-to-show', () => {
    mainWin.show();
    if (loading && !loading.isDestroyed()) loading.destroy();
    loading = null;
  });
  mainWin.on('page-title-updated', (e) => e.preventDefault());
  await mainWin.loadURL(`${ORIGIN}/`);
  pollTimer = setInterval(poll, 5000);
  poll();
}

async function poll() {
  let jobs;
  try {
    const r = await fetch(`${ORIGIN}/api/state`, { signal: AbortSignal.timeout(4000) });
    jobs = (await r.json()).jobs ?? [];
  } catch {
    return;
  }
  const running = jobs.some((j) => j.status === 'running');
  if (running && blockerId === null) blockerId = powerSaveBlocker.start('prevent-app-suspension');
  if (!running && blockerId !== null) {
    powerSaveBlocker.stop(blockerId);
    blockerId = null;
  }
  for (const j of jobs) {
    const prev = lastStatus.get(j.id);
    lastStatus.set(j.id, j.status);
    if (prev === 'running' && (j.status === 'done' || j.status === 'failed')) {
      const n = new Notification({ title: j.title || 'Blockyard', body: j.status === 'done' ? '完成' : '失敗' });
      n.on('click', showMain);
      n.show();
    }
  }
}

app.on('window-all-closed', () => app.quit());
app.on('activate', showMain);
app.on('before-quit', () => {
  if (pollTimer) clearInterval(pollTimer);
  if (blockerId !== null) powerSaveBlocker.stop(blockerId);
  server?.close();
});

function buildMenu() {
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { label: 'Blockyard', submenu: [{ role: 'about', label: '關於 Blockyard' }, { type: 'separator' }, { role: 'quit', label: '結束 Blockyard' }] },
    { label: 'Edit', submenu: [{ role: 'undo' }, { role: 'redo' }, { type: 'separator' }, { role: 'cut' }, { role: 'copy' }, { role: 'paste' }, { role: 'selectAll' }] },
    { label: 'View', submenu: [{ role: 'reload' }, { role: 'forceReload' }, { role: 'toggleDevTools' }, { type: 'separator' }, { role: 'togglefullscreen' }] },
    { role: 'windowMenu' },
  ]));
}
