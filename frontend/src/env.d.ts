/// <reference types="vite/client" />

/** Derlemede sabitlenir (vite.config.ts → define). Mock kodu canlı derlemeden bu sayede ayıklanır. */
declare const __API_MODE__: 'mock' | 'live';
declare const __APP_NAME__: string;

interface ImportMetaEnv {
  readonly VITE_API_MODE?: 'mock' | 'live';
  readonly VITE_APP_NAME?: string;
  /** Yalnız mock: "false" ise demo girişi kapalı (GET /health demo_mode: false). */
  readonly VITE_MOCK_DEMO_MODE?: string;
}
