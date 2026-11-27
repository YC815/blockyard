import path from 'node:path';
import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import type { Connect, Plugin } from 'vite';
import { defineConfig } from 'vitest/config';
import { apiHandler } from './api-middleware.ts';
import { JobRunner } from './jobs.ts';
import { scenesHandler } from './scenes-middleware.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(here, '..');
// 網頁漫遊的場景（/scenes）與管理頁的專案都在這裡；SCAN_BUILD_DIR 可以換成別的資料夾
const PROJECTS_DIR = process.env.SCAN_BUILD_DIR ? path.resolve(process.env.SCAN_BUILD_DIR) : path.resolve(ROOT, 'data/projects');

function scenes(): Plugin {
  return {
    name: 'campus-scenes',
    configureServer(server) {
      server.middlewares.use('/scenes', scenesHandler(PROJECTS_DIR));
    },
    configurePreviewServer(server) {
      server.middlewares.use('/scenes', scenesHandler(PROJECTS_DIR));
    },
  };
}

/** 掛 /api（管理頁），並開始排程背景工作；伺服器關掉（含改設定後 Vite 自己重啟）就停排程，正在跑的工作不受影響。 */
function mountAdmin(middlewares: Connect.Server, httpServer: { once(e: 'close', f: () => void): unknown } | null): void {
  const runner = new JobRunner({ root: ROOT, projectsDir: PROJECTS_DIR });
  middlewares.use('/api', apiHandler({ runner }));
  // 測試會開真的 dev server（scenes-mount.test.ts）、導覽影片渲染（scripts/tour-render.mjs，本身就是管理頁排的工作）也會開，
  // 都不能讓它去跑工作紀錄裡排隊的工作
  if (process.env.VITEST || process.env.SCAN_NO_JOBS) return;
  runner.start();
  httpServer?.once('close', () => runner.stop());
}

function admin(): Plugin {
  return {
    name: 'campus-admin',
    configureServer(server) {
      mountAdmin(server.middlewares, server.httpServer);
    },
    configurePreviewServer(server) {
      mountAdmin(server.middlewares, server.httpServer);
    },
  };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), scenes(), admin()],
  resolve: { alias: { '@': path.join(here, 'src') } },
  server: { port: 5273, strictPort: true },  // 5173 起跳是 tschool_gta 的；port 被佔就報錯，不要自己跳去別的 port
  build: {
    // three 本身就約 700 kB，而且這個 viewer 一開場就要用到全部程式，拆包沒有好處；不要為了預設的 500 kB 門檻一直警告。
    chunkSizeWarningLimit: 1024,
    // tour-render.html：導覽影片逐幀渲染用的頁面（scripts/tour-render.mjs 開）
    rolldownOptions: { input: { main: path.join(here, 'index.html'), tour: path.join(here, 'tour-render.html'), draw: path.join(here, 'draw.html') } },
  },
  test: { environment: 'node' },
});
