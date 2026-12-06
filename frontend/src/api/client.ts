import { API_BASE } from '../config';
import type { ApiErrorBody } from './types';

export interface TransportRequest {
  method: 'GET' | 'POST' | 'DELETE';
  /** /api/v1 sonrası yol, ör. "/parent/home" */
  path: string;
  json?: unknown;
  form?: FormData;
  headers: Record<string, string>;
  /** İstemci zaman aşımında isteği iptal etmek için (yalnız canlı taşıyıcı kullanır). */
  signal?: AbortSignal;
}

export interface TransportResponse {
  status: number;
  body: unknown;
  /** Yalnız 429 yanıtında: Retry-After (saniye). */
  retryAfter?: number;
}

export type Transport = (req: TransportRequest) => Promise<TransportResponse>;

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  /** 429 yanıtında Retry-After başlığından (saniye). */
  readonly retryAfter?: number;
  constructor(status: number, code: string, message: string, retryAfter?: number) {
    super(message);
    this.status = status;
    this.code = code;
    this.retryAfter = retryAfter;
  }
}

export const NETWORK_ERROR = 'NETWORK_ERROR';
export const CLIENT_TIMEOUT = 'CLIENT_TIMEOUT';

/**
 * Fotoğraf analizi için istemci zaman aşımı. Glimmer bütçesi 20 sn; yükleme payıyla
 * birlikte 25 sn'nin altına inmemeli.
 */
export const ANALYZE_TIMEOUT_MS = 30_000;

/**
 * İş `ms` içinde bitmezse sinyali iptal eder ve CLIENT_TIMEOUT hatasıyla reddeder.
 * İş kendi hatasıyla biterse o hata olduğu gibi geçer.
 */
export function withTimeout<T>(work: (signal: AbortSignal) => Promise<T>, ms: number): Promise<T> {
  const ctrl = new AbortController();
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => {
      ctrl.abort();
      reject(new ApiError(0, CLIENT_TIMEOUT, 'Fotoğraf incelemesi beklenenden uzun sürdü.'));
    }, ms);
    work(ctrl.signal).then(
      (v) => {
        clearTimeout(timer);
        resolve(v);
      },
      (e) => {
        clearTimeout(timer);
        reject(e);
      },
    );
  });
}

const liveTransport: Transport = async (req) => {
  const headers: Record<string, string> = { Accept: 'application/json', ...req.headers };
  let body: BodyInit | undefined;
  if (req.form) {
    body = req.form;
  } else if (req.json !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(req.json);
  }
  let res: Response;
  try {
    res = await fetch(API_BASE + req.path, {
      method: req.method,
      headers,
      body,
      credentials: 'same-origin',
      cache: 'no-store',
      signal: req.signal,
    });
  } catch {
    throw new ApiError(0, NETWORK_ERROR, 'Bağlantı kurulamadı. İnternet bağlantınızı kontrol edip yeniden deneyin.');
  }
  if (res.status === 204) return { status: 204, body: null };
  const ra = Number(res.headers.get('Retry-After'));
  const retryAfter = Number.isFinite(ra) && ra > 0 ? ra : undefined;
  const text = await res.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = null;
    }
  }
  return { status: res.status, body: parsed, retryAfter };
};

// Mock istemcisi yalnız mock derlemesine girer: __API_MODE__ derlemede sabitlenir,
// canlı derlemede bu dal ve mock kodu tamamen ayıklanır.
const transport: Transport =
  __API_MODE__ === 'mock'
    ? async (req) => {
        const mod = await import('../mock/server');
        return mod.handle(req);
      }
    : liveTransport;

/** Test kancası: ?test_fault=spark_timeout gibi bir değer oturum boyunca X-Test-Fault olarak gider. */
function testFaultHeader(): Record<string, string> {
  try {
    const v = sessionStorage.getItem('ols_test_fault');
    return v ? { 'X-Test-Fault': v } : {};
  } catch {
    return {};
  }
}

export type ApiEvent = 'unauthorized' | 'onboarding-required' | 'forbidden' | 'consent-required';

/** KVKK onayı yoksa korumalı uçların 403 hata kodu (backend/app/consent.py). */
export const CONSENT_REQUIRED = 'consent_required';
const listeners = new Set<(e: ApiEvent) => void>();
export function onApiEvent(fn: (e: ApiEvent) => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
function emit(e: ApiEvent) {
  listeners.forEach((fn) => fn(e));
}

function isErrorBody(b: unknown): b is ApiErrorBody {
  return (
    typeof b === 'object' &&
    b !== null &&
    'error' in b &&
    typeof (b as ApiErrorBody).error?.code === 'string'
  );
}

export interface RequestOptions {
  json?: unknown;
  form?: FormData;
  withFault?: boolean;
  /** Verilirse istek bu sürede bitmezse CLIENT_TIMEOUT ile reddedilir. */
  timeoutMs?: number;
  /** true ise 401/403 olayları yayınlanmaz (ör. açılıştaki GET /session). */
  silent?: boolean;
}

export async function request<T>(
  method: TransportRequest['method'],
  path: string,
  opts: RequestOptions = {},
): Promise<{ status: number; data: T }> {
  const headers = opts.withFault ? testFaultHeader() : {};
  const send = (signal?: AbortSignal) =>
    transport({ method, path, json: opts.json, form: opts.form, headers, signal });
  const res = opts.timeoutMs ? await withTimeout(send, opts.timeoutMs) : await send();
  if (res.status >= 200 && res.status < 300) {
    return { status: res.status, data: res.body as T };
  }
  const code = isErrorBody(res.body) ? res.body.error.code : `HTTP_${res.status}`;
  const message = isErrorBody(res.body)
    ? res.body.error.message
    : 'Sunucuya şu anda ulaşılamıyor. Biraz sonra yeniden deneyin.';
  const err = new ApiError(res.status, code, message, res.retryAfter);
  if (opts.silent) throw err;
  if (res.status === 401 && code === 'UNAUTHENTICATED') emit('unauthorized');
  if (res.status === 403 && code === 'ONBOARDING_REQUIRED') emit('onboarding-required');
  if (res.status === 403 && code === 'FORBIDDEN') emit('forbidden');
  if (res.status === 403 && code === CONSENT_REQUIRED) emit('consent-required');
  throw err;
}
