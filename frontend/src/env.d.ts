/// <reference types="vite/client" />

/** Derlemede sabitlenir (vite.config.ts → define). Mock kodu canlı derlemeden bu sayede ayıklanır. */
declare const __API_MODE__: 'mock' | 'live';
declare const __APP_NAME__: string;

interface ImportMetaEnv {
  readonly VITE_API_MODE?: 'mock' | 'live';
  readonly VITE_APP_NAME?: string;
  readonly VITE_MOCK_TEACHER_CODE?: string;
  readonly VITE_MOCK_PARENT_CODE?: string;
  readonly VITE_MOCK_INVITE_CODE?: string;
  readonly VITE_MOCK_INVITE_CODE_2?: string;
}
