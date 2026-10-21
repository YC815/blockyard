#!/usr/bin/env node
// node viewer/scripts/tour-render.mjs <模型資料夾（有 scene.json）> <cams.json> <輸出資料夾>
// 導覽影片逐幀渲染（scan game tour 呼叫）：開 Vite dev server（同 vite.config.ts 的 /scenes）＋無頭 Chrome（用 GPU），
// 用網頁走動模式同一套 three.js 畫法畫 cams.json 的每一幀，寫成 <輸出資料夾>/<name>.jpg；每幀印「TOUR_FRAME <name>」給呼叫端算進度。
import { readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';
import { createServer } from 'vite';

const CHROME = process.env.TOUR_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const viewerRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const [modelDir, camsPath, outDir] = process.argv.slice(2);
if (!outDir) {
  console.error('用法：node viewer/scripts/tour-render.mjs <模型資料夾> <cams.json> <輸出資料夾>');
  process.exit(2);
}
const cams = JSON.parse(readFileSync(camsPath, 'utf8'));

// /scenes 掛在模型資料夾的上一層，場景就是 /scenes/<模型資料夾名>；SCAN_NO_JOBS：這個 server 不跑管理頁的排程
process.env.SCAN_BUILD_DIR = path.dirname(path.resolve(modelDir));
process.env.SCAN_NO_JOBS = '1';
const server = await createServer({
  configFile: path.join(viewerRoot, 'vite.config.ts'),
  root: viewerRoot,
  cacheDir: path.join(viewerRoot, 'node_modules/.vite-tour'), // 別跟同時開著的 dev server 搶同一份預打包
  logLevel: 'error',
  clearScreen: false,
  server: { host: '127.0.0.1', port: 0, hmr: false, watch: null },
});
let browser;
try {
  await server.listen();
  const { port } = server.httpServer.address();
  browser = await chromium.launch({
    executablePath: CHROME,
    headless: true,
    args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'],
  });
  const page = await browser.newPage({ viewport: { width: cams.width, height: cams.height }, deviceScaleFactor: 1 });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => m.type() === 'error' && console.error(`頁面：${m.text()}`));
  const q = new URLSearchParams({
    base: `/scenes/${encodeURIComponent(path.basename(path.resolve(modelDir)))}`,
    w: cams.width,
    h: cams.height,
    fx: cams.fx,
    cx: cams.cx,
    cy: cams.cy,
  });
  await page.goto(`http://127.0.0.1:${port}/tour-render.html?${q}`);
  await page.waitForFunction(() => window.tourReady !== undefined, null, { timeout: 60_000 }).catch(() => {
    throw new Error(`渲染頁沒有起來：${errors.join('；') || '逾時'}`);
  });
  const gpu = await page.evaluate(() => window.tourReady);
  console.log(`TOUR_GPU ${gpu}`);
  if (/swiftshader|llvmpipe|software/i.test(gpu)) console.error(`警告：Chrome 沒用到 GPU（${gpu}），會很慢`);
  const t0 = performance.now();
  for (const f of cams.frames) {
    const url = await page.evaluate((c2w) => window.renderFrame(c2w), f.c2w);
    writeFileSync(path.join(outDir, `${f.name}.jpg`), Buffer.from(url.slice(url.indexOf(',') + 1), 'base64'));
    console.log(`TOUR_FRAME ${f.name}`);
  }
  const ms = (performance.now() - t0) / Math.max(1, cams.frames.length);
  console.log(`TOUR_DONE ${cams.frames.length} 幀，每幀 ${ms.toFixed(0)} ms`);
} finally {
  await browser?.close();
  await server.close();
}
