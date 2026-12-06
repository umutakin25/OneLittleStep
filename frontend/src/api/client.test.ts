import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ANALYZING_MESSAGE, TIMEOUT_MESSAGE, analysisErrorView } from '../lib/analysisError';
import { resetMockDb, setMockKvkkEnforce } from '../mock/server';
import { ANALYZE_TIMEOUT_MS, ApiError, CLIENT_TIMEOUT, NETWORK_ERROR, onApiEvent, withTimeout, type ApiEvent } from './client';
import { api } from './endpoints';

// KVKK onayı dışındaki istemci davranışı; onay akışı kvkk.test.ts'te.
beforeEach(() => setMockKvkkEnforce(false));

afterEach(() => {
  vi.useRealTimers();
});

describe('analiz zaman aşımı', () => {
  it('en az 25 saniye', () => {
    expect(ANALYZE_TIMEOUT_MS).toBeGreaterThanOrEqual(25_000);
  });

  it('süre dolunca CLIENT_TIMEOUT verir ve sinyali iptal eder', async () => {
    vi.useFakeTimers();
    let seen: AbortSignal | null = null;
    const p = withTimeout((signal) => {
      seen = signal;
      return new Promise<never>(() => {});
    }, ANALYZE_TIMEOUT_MS);
    const caught = p.catch((e: unknown) => e);
    await vi.advanceTimersByTimeAsync(ANALYZE_TIMEOUT_MS - 1);
    expect(seen!.aborted).toBe(false);
    await vi.advanceTimersByTimeAsync(1);
    const err = await caught;
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).code).toBe(CLIENT_TIMEOUT);
    expect(seen!.aborted).toBe(true);
  });

  it('süre içinde biten iş sonucunu döndürür, hatası olduğu gibi geçer', async () => {
    await expect(withTimeout(async () => 42, 1000)).resolves.toBe(42);
    const boom = new ApiError(413, 'PHOTO_TOO_LARGE', 'x');
    await expect(withTimeout(async () => Promise.reject(boom), 1000)).rejects.toBe(boom);
  });

  it('20 saniyelik bir analiz zaman aşımına uğramaz', async () => {
    vi.useFakeTimers();
    const p = withTimeout(() => new Promise<string>((r) => setTimeout(() => r('ok'), 20_000)), ANALYZE_TIMEOUT_MS);
    await vi.advanceTimersByTimeAsync(20_000);
    await expect(p).resolves.toBe('ok');
  });
});

describe('mock timeout_ öneki', () => {
  it('istemci zaman aşımıyla da manual_required / MODEL_UNAVAILABLE döner', async () => {
    expect((await api.demoLogin('parent')).role).toBe('parent');
    const res = await api.analyze(new File([new Uint8Array(10)], 'timeout_1.jpg', { type: 'image/jpeg' }));
    expect(res.status).toBe('manual_required');
    expect(res.reason_code).toBe('MODEL_UNAVAILABLE');
    expect(res.analysis_id).toBeNull();
  });
});

describe('v4 istemci: oturum ve hata olayları', () => {
  it('GET /session 401 sessizdir; diğer 401 "unauthorized" olayı yayar', async () => {
    resetMockDb();
    const seen: ApiEvent[] = [];
    const off = onApiEvent((e) => seen.push(e));
    try {
      await expect(api.getSession()).rejects.toMatchObject({ status: 401, code: 'UNAUTHENTICATED' });
      await expect(api.getInvite('yok')).rejects.toMatchObject({ status: 404, code: 'INVITE_INVALID' });
      expect(seen).toEqual([]);
      await expect(api.teacherDashboard()).rejects.toMatchObject({ status: 401 });
      expect(seen).toEqual(['unauthorized']);
    } finally {
      off();
    }
  });

  it('INVALID_CODE olay yaymaz; 429 Retry-After ApiError.retryAfter olur', async () => {
    resetMockDb();
    const seen: ApiEvent[] = [];
    const off = onApiEvent((e) => seen.push(e));
    try {
      await api.requestCode('elif@demo.test');
      await expect(api.verifyCode('elif@demo.test', '111111')).rejects.toMatchObject({ status: 401, code: 'INVALID_CODE' });
      await api.requestCode('elif@demo.test');
      await api.requestCode('elif@demo.test');
      const err = await api.requestCode('elif@demo.test').catch((e: unknown) => e);
      expect(err).toBeInstanceOf(ApiError);
      expect((err as ApiError).status).toBe(429);
      expect((err as ApiError).retryAfter).toBeGreaterThan(0);
      expect(seen).toEqual([]);
    } finally {
      off();
    }
  });

  it('kodla giriş → GET /session rolü döner', async () => {
    resetMockDb();
    expect(await api.requestCode('yonetici@demo.test')).toEqual({ ok: true });
    expect(await api.verifyCode('yonetici@demo.test', '000000')).toEqual({ role: 'admin', name: 'Merkez Yöneticisi' });
    expect(await api.getSession()).toEqual({ role: 'admin', name: 'Merkez Yöneticisi', email: 'yonetici@demo.test' });
  });
});

describe('analiz hatasının ekrandaki karşılığı', () => {
  it('bekleme mesajı', () => {
    expect(ANALYZING_MESSAGE).toContain('Fotoğraf inceleniyor, bu 20 saniye kadar sürebilir');
  });

  it('istemci zaman aşımı: anlaşılır mesaj ve yeniden deneme', () => {
    expect(analysisErrorView(new ApiError(0, CLIENT_TIMEOUT, 'x'))).toEqual({
      kind: 'inline',
      message: TIMEOUT_MESSAGE,
      retry: true,
    });
  });

  it('bağlantı hatası yeniden denenebilir', () => {
    const v = analysisErrorView(new ApiError(0, NETWORK_ERROR, 'Bağlantı kurulamadı.'));
    expect(v).toEqual({ kind: 'inline', message: 'Bağlantı kurulamadı.', retry: true });
  });

  it('413 / 415 yükleyicinin yanında, yeniden deneme yok', () => {
    expect(analysisErrorView(new ApiError(413, 'PHOTO_TOO_LARGE', 'x'))).toMatchObject({ kind: 'inline', retry: false });
    expect(analysisErrorView(new ApiError(415, 'PHOTO_TYPE_UNSUPPORTED', 'x'))).toMatchObject({
      kind: 'inline',
      retry: false,
    });
  });

  it('sunucu MODEL_UNAVAILABLE → 07 ekranı; 401/403 → yok sayılır', () => {
    expect(analysisErrorView(new ApiError(503, 'MODEL_UNAVAILABLE', 'x'))).toEqual({ kind: 'retry-screen' });
    expect(analysisErrorView(new ApiError(401, 'UNAUTHENTICATED', 'x'))).toEqual({ kind: 'ignore' });
  });
});
