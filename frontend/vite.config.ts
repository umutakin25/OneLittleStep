/// <reference types="vitest/config" />
import { defineConfig, loadEnv, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';

const DEFAULT_APP_NAME = 'OneLittleStep';

/** "OneLittleStep" → "One Little Step" */
function displayName(name: string): string {
  return name.replace(/([a-zçğıöşü0-9])([A-ZÇĞİÖŞÜ])/g, '$1 $2');
}

function manifest(appName: string) {
  const shown = displayName(appName);
  return {
    name: shown,
    short_name: shown.length > 12 ? appName : shown,
    description: 'Seanslar arasında evde kısa ve güvenli etkinlikler.',
    lang: 'tr',
    start_url: '/',
    scope: '/',
    display: 'standalone',
    background_color: '#FFFFFF',
    theme_color: '#1A9BE8',
    icons: [
      { src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
      { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
      { src: '/icons/maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
    ],
  };
}

const STATIC_PUBLIC_FILES = [
  '/favicon.svg',
  '/icons/icon-192.png',
  '/icons/icon-512.png',
  '/icons/maskable-512.png',
  '/icons/apple-touch-icon.png',
  '/manifest.webmanifest',
];

/**
 * Service worker: yalnız statik kabuk önbelleğe alınır.
 * - /api ve GET dışı istekler SW'ye hiç girmez (her zaman ağ).
 * - Sayfa gezintisi (index.html) önce ağa gider, çevrimdışıysa önbellekteki kabuk.
 * - Önbellek adı her derlemede değişir, eskiler silinir.
 */
function serviceWorkerSource(buildId: string, files: string[]): string {
  return `/* ${buildId} */
const CACHE = 'ols-shell-${buildId}';
const SHELL = ${JSON.stringify(['/', '/index.html', ...files])};

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith('ols-shell-') && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/api')) return;

  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req).catch(() => caches.open(CACHE).then((c) => c.match('/index.html')))
    );
    return;
  }

  if (SHELL.includes(url.pathname)) {
    event.respondWith(caches.open(CACHE).then((c) => c.match(url.pathname).then((hit) => hit || fetch(req))));
  }
});
`;
}

function pwaPlugin(appName: string): Plugin {
  const shown = displayName(appName);
  return {
    name: 'ols-pwa',
    configureServer(server) {
      server.middlewares.use('/manifest.webmanifest', (_req, res) => {
        res.setHeader('Content-Type', 'application/manifest+json');
        res.end(JSON.stringify(manifest(appName)));
      });
    },
    transformIndexHtml(html) {
      return html.replace(/%APP_DISPLAY_NAME%/g, shown);
    },
    generateBundle(_options, bundle) {
      const buildId = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
      const files = Object.keys(bundle)
        .filter((f) => !f.endsWith('.html') && !f.endsWith('.map'))
        .map((f) => `/${f}`);
      this.emitFile({ type: 'asset', fileName: 'manifest.webmanifest', source: JSON.stringify(manifest(appName), null, 2) });
      this.emitFile({ type: 'asset', fileName: 'sw.js', source: serviceWorkerSource(buildId, [...files, ...STATIC_PUBLIC_FILES]) });
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const apiMode =
    env.VITE_API_MODE === 'mock' || env.VITE_API_MODE === 'live'
      ? env.VITE_API_MODE
      : mode === 'live' || mode === 'production'
        ? 'live'
        : 'mock';
  const appName = env.VITE_APP_NAME || DEFAULT_APP_NAME;
  const apiTarget = env.VITE_API_PROXY_TARGET || 'http://localhost:8000';

  return {
    plugins: [react(), pwaPlugin(appName)],
    define: {
      __API_MODE__: JSON.stringify(apiMode),
      __APP_NAME__: JSON.stringify(appName),
    },
    resolve: {
      alias: {
        // Mock istemcisi katalog dosyalarını doğrudan backend/content'ten okur (tek kaynak).
        '@content': fileURLToPath(new URL('../backend/content', import.meta.url)),
      },
    },
    server: {
      host: true,
      port: 5173,
      allowedHosts: ['.trycloudflare.com'],
      fs: { allow: ['..'] },
      proxy: {
        '/api': { target: apiTarget, changeOrigin: false },
      },
    },
    preview: {
      host: true,
      port: 4173,
      allowedHosts: ['.trycloudflare.com'],
      proxy: {
        '/api': { target: apiTarget, changeOrigin: false },
      },
    },
    build: {
      target: 'es2020',
      sourcemap: false,
    },
    test: {
      environment: 'node',
      include: ['src/**/*.test.ts'],
    },
  };
});
