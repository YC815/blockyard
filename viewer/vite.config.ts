import path from 'node:path';
import { fileURLToPath } from 'node:url';
import type { Plugin } from 'vite';
import { defineConfig } from 'vitest/config';
import { scenesHandler } from './scenes-middleware.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const SCENES_DIR = process.env.SCAN_BUILD_DIR ?? path.resolve(here, '../data/build');

function scenes(): Plugin {
  return {
    name: 'campus-scenes',
    configureServer(server) {
      server.middlewares.use('/scenes', scenesHandler(SCENES_DIR));
    },
    configurePreviewServer(server) {
      server.middlewares.use('/scenes', scenesHandler(SCENES_DIR));
    },
  };
}

export default defineConfig({
  plugins: [scenes()],
  test: { environment: 'node' },
});
