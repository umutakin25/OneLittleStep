/// <reference types="node" />
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import kvkkJson from '@content/kvkk.v1.json';
import { ApiError, CONSENT_REQUIRED, onApiEvent, type ApiEvent } from '../api/client';
import { api } from '../api/endpoints';
import type { KvkkText } from '../api/types';
import { handle, resetMockDb, SEED_EMAILS, setMockKvkkEnforce } from '../mock/server';
import { pathAfterSignIn } from '../state/session';
import {
  afterConsentPath,
  canSubmitConsent,
  CONSENT_PATH,
  consentBody,
  consentBoxes,
  consentErrorView,
  VERSION_MISMATCH_MESSAGE,
} from './kvkk';
import { parseInline, parseMarkdown } from './markdown';
import { loadKvkk, resetKvkkCache } from './useKvkk';
import appSrc from '../App.tsx?raw';
import loginSrc from '../pages/Login.tsx?raw';
import consentSrc from '../pages/Consent.tsx?raw';
import photoSrc from '../pages/Photo.tsx?raw';
import kvkkPageSrc from '../pages/Kvkk.tsx?raw';

const TEXT = kvkkJson as KvkkText;
type Body = Record<string, any>;

async function call(method: 'GET' | 'POST', path: string, json?: unknown) {
  const res = await handle({ method, path, json, headers: {} });
  return { status: res.status, body: res.body as Body };
}

const consent = (over: Partial<Record<'version' | 'aydinlatma' | 'acik_riza' | 'taahhut', unknown>> = {}) => ({
  version: TEXT.version,
  aydinlatma: true,
  acik_riza: true,
  taahhut: true,
  ...over,
});

beforeEach(() => {
  resetMockDb();
  resetKvkkCache();
  setMockKvkkEnforce(true);
});

describe('onay kutuları (rol başına)', () => {
  it('veli: aydınlatma + açık rıza', () => {
    expect(consentBoxes('parent', TEXT)).toEqual([
      { key: 'aydinlatma', label: TEXT.aydinlatma_checkbox },
      { key: 'acik_riza', label: TEXT.parent_consent_text },
    ]);
  });

  it('öğretmen ve yönetici: aydınlatma + taahhüt', () => {
    for (const role of ['teacher', 'admin'] as const) {
      expect(consentBoxes(role, TEXT)).toEqual([
        { key: 'aydinlatma', label: TEXT.aydinlatma_checkbox },
        { key: 'taahhut', label: TEXT.staff_pledge_text },
      ]);
    }
  });

  it('"Onayla ve devam et" ancak tüm kutular işaretliyken ve istek sürmüyorken etkin', () => {
    const boxes = consentBoxes('parent', TEXT);
    expect(canSubmitConsent(boxes, {}, false)).toBe(false);
    expect(canSubmitConsent(boxes, { aydinlatma: true }, false)).toBe(false);
    expect(canSubmitConsent(boxes, { acik_riza: true }, false)).toBe(false);
    expect(canSubmitConsent(boxes, { aydinlatma: true, acik_riza: true }, false)).toBe(true);
    expect(canSubmitConsent(boxes, { aydinlatma: true, acik_riza: true }, true)).toBe(false); // kilitli
    // Öğretmende velinin kutusu sayılmaz.
    const staff = consentBoxes('teacher', TEXT);
    expect(canSubmitConsent(staff, { aydinlatma: true, acik_riza: true }, false)).toBe(false);
    expect(canSubmitConsent(staff, { aydinlatma: true, taahhut: true }, false)).toBe(true);
    expect(canSubmitConsent([], {}, false)).toBe(false);
  });

  it('gövde: gösterilmeyen kutu false gider', () => {
    const p = consentBoxes('parent', TEXT);
    expect(consentBody('v', p, { aydinlatma: true, acik_riza: true, taahhut: true })).toEqual({
      version: 'v',
      aydinlatma: true,
      acik_riza: true,
      taahhut: false,
    });
    const t = consentBoxes('admin', TEXT);
    expect(consentBody('v', t, { aydinlatma: true, taahhut: true })).toEqual({
      version: 'v',
      aydinlatma: true,
      acik_riza: false,
      taahhut: true,
    });
  });

  it('onay sonrası rolün ana sayfası', () => {
    expect(afterConsentPath('parent', true)).toBe('/ebeveyn');
    expect(afterConsentPath('parent', false)).toBe('/tanisma');
    expect(afterConsentPath('teacher')).toBe('/ogretmen');
    expect(afterConsentPath('admin')).toBe('/yonetim');
  });
});

describe('409 sürüm uyuşmazlığı ve diğer hatalar', () => {
  it('409 CONSENT_VERSION_MISMATCH → "Metin güncellendi" ve metin yeniden yüklenir', () => {
    const v = consentErrorView(new ApiError(409, 'CONSENT_VERSION_MISMATCH', 'x'));
    expect(v).toEqual({ kind: 'version-mismatch', message: VERSION_MISMATCH_MESSAGE });
    expect(VERSION_MISMATCH_MESSAGE).toMatch(/^Metin güncellendi/);
  });

  it('422 satır içi mesaj', () => {
    expect(consentErrorView(new ApiError(422, 'VALIDATION_ERROR', 'Eksik.'))).toEqual({ kind: 'inline', message: 'Eksik.' });
  });

  it('onay ekranı 409 gelince işaretleri sıfırlayıp metni önbelleksiz yeniden ister', () => {
    expect(consentSrc).toMatch(/version-mismatch[\s\S]*setChecked\(\{\}\)[\s\S]*reload\(true\)/);
  });

  it('mock: eski sürümle onay 409 döner, güncel sürümle kabul edilir', async () => {
    await call('POST', '/auth/demo', { account: 'parent' });
    const r = await call('POST', '/consent', consent({ version: '2020-01-v0' }));
    expect(r.status).toBe(409);
    expect(r.body.error.code).toBe('CONSENT_VERSION_MISMATCH');
    expect(r.body.error.message).toMatch(/^Metin güncellendi/);
    await expect(api.postConsent({ version: 'eski', aydinlatma: true, acik_riza: true, taahhut: false })).rejects.toSatisfy(
      (e: unknown) => consentErrorView(e).kind === 'version-mismatch',
    );
  });
});

describe('403 consent_required → /onay yönlendirmesi (istemci katmanı)', () => {
  let seen: ApiEvent[];
  let off: () => void;
  beforeEach(() => {
    seen = [];
    off = onApiEvent((e) => seen.push(e));
  });
  afterEach(() => off());

  it('korumalı uç 403 consent_required → "consent-required" olayı', async () => {
    await api.demoLogin('teacher');
    const err = await api.teacherDashboard().catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(403);
    expect((err as ApiError).code).toBe(CONSENT_REQUIRED);
    expect(seen).toEqual(['consent-required']);
  });

  it('olay köprüsü tek yerde: App /onay\'a yönlendirir', () => {
    expect(appSrc).toMatch(/e === 'consent-required'[\s\S]{0,200}navigate\(CONSENT_PATH/);
    expect(appSrc).toMatch(/path=\{CONSENT_PATH\}/);
    expect(appSrc).toMatch(/path=\{KVKK_PATH\}/);
    expect(CONSENT_PATH).toBe('/onay');
  });

  it('onaydan sonra korumalı uçlar açılır, olay yayılmaz', async () => {
    await api.demoLogin('teacher');
    expect(await api.postConsent(consent({ acik_riza: false }) as never)).toEqual({ required: false });
    await expect(api.teacherDashboard()).resolves.toBeTruthy();
    expect(seen).toEqual([]);
  });

  it('girişten sonra GET /consent: onay yoksa /onay, varsa ana sayfa', async () => {
    await api.demoLogin('admin');
    expect(await pathAfterSignIn('/yonetim')).toEqual({ path: '/onay', consentRequired: true });
    await api.postConsent({ version: TEXT.version, aydinlatma: true, acik_riza: false, taahhut: true });
    expect(await pathAfterSignIn('/yonetim')).toEqual({ path: '/yonetim', consentRequired: false });
  });

  it('girişte ve açılışta GET /consent kullanılır', () => {
    expect(loginSrc).toContain('pathAfterSignIn(');
    expect(appSrc).toMatch(/consentRequired \? CONSENT_PATH/);
  });
});

describe('mock KVKK uçları', () => {
  it('GET /kvkk oturumsuz, dosya olduğu gibi', async () => {
    const r = await call('GET', '/kvkk');
    expect(r.status).toBe(200);
    expect(r.body).toEqual(kvkkJson);
    expect(r.body.version).toBe('2026-12-v1');
    const t = await loadKvkk();
    expect(t.photo_warning).toBe(TEXT.photo_warning);
  });

  it('GET /consent oturum ister; seed hesaplarında onay başta yok', async () => {
    expect((await call('GET', '/consent')).status).toBe(401);
    expect((await call('POST', '/consent', consent())).status).toBe(401);
    for (const account of ['admin', 'teacher', 'parent'] as const) {
      await call('POST', '/auth/demo', { account });
      expect((await call('GET', '/consent')).body).toEqual({ required: true, version: TEXT.version, role: account });
    }
  });

  it('kodla giriş de onay ister; onaysız korumalı uçlar 403 consent_required', async () => {
    await call('POST', '/auth/request-code', { email: SEED_EMAILS.parent });
    await call('POST', '/auth/verify-code', { email: SEED_EMAILS.parent, code: '000000' });
    for (const path of ['/parent/home', '/materials', '/parent/onboarding', '/parent/attempts']) {
      const r = await call('GET', path);
      expect(r.status, path).toBe(403);
      expect(r.body.error.code, path).toBe('consent_required');
    }
    // Oturum uçları onay istemez.
    expect((await call('GET', '/session')).status).toBe(200);
  });

  it('POST /consent: eksik kutu 422 (rol başına)', async () => {
    await call('POST', '/auth/demo', { account: 'parent' });
    expect((await call('POST', '/consent', consent({ aydinlatma: false }))).status).toBe(422);
    const noRiza = await call('POST', '/consent', consent({ acik_riza: false }));
    expect(noRiza.status).toBe(422);
    expect(noRiza.body.error.code).toBe('VALIDATION_ERROR');
    // Veliden taahhüt istenmez.
    expect((await call('POST', '/consent', consent({ taahhut: false }))).body).toEqual({ required: false });
    expect((await call('GET', '/consent')).body.required).toBe(false);
    expect((await call('GET', '/parent/home')).status).toBe(200);

    await call('POST', '/auth/demo', { account: 'teacher' });
    expect((await call('POST', '/consent', consent({ taahhut: false }))).status).toBe(422);
    expect((await call('POST', '/consent', consent({ acik_riza: false }))).status).toBe(200);
    expect((await call('GET', '/teacher/dashboard')).status).toBe(200);

    await call('POST', '/auth/demo', { account: 'admin' });
    expect((await call('POST', '/consent', consent({ taahhut: 'evet' }))).status).toBe(422);
    expect((await call('GET', '/admin/teachers')).body.error.code).toBe('consent_required');
  });

  it('onay kullanıcıya bağlıdır: velinin onayı öğretmeni açmaz', async () => {
    await call('POST', '/auth/demo', { account: 'parent' });
    await call('POST', '/consent', consent());
    await call('POST', '/auth/demo', { account: 'teacher' });
    expect((await call('GET', '/consent')).body.required).toBe(true);
  });

  it('KVKK_ENFORCE kapalıyken korumalı uçlar onaysız açılır', async () => {
    setMockKvkkEnforce(false);
    await call('POST', '/auth/demo', { account: 'teacher' });
    expect((await call('GET', '/teacher/dashboard')).status).toBe(200);
  });
});

describe('güvenli markdown', () => {
  it('başlık, paragraf, liste ve kalın', () => {
    const blocks = parseMarkdown('# Başlık\n\nBir **kalın** söz.\nDevamı.\n\n## Alt\n- bir\n- **iki** üç\n');
    expect(blocks).toEqual([
      { type: 'heading', level: 1, inlines: [{ text: 'Başlık', bold: false }] },
      {
        type: 'paragraph',
        inlines: [
          { text: 'Bir ', bold: false },
          { text: 'kalın', bold: true },
          { text: ' söz. Devamı.', bold: false },
        ],
      },
      { type: 'heading', level: 2, inlines: [{ text: 'Alt', bold: false }] },
      {
        type: 'list',
        items: [[{ text: 'bir', bold: false }], [{ text: 'iki', bold: true }, { text: ' üç', bold: false }]],
      },
    ]);
  });

  it('ham HTML metin olarak kalır; kapanmayan ** düz metindir', () => {
    expect(parseInline('<img src=x onerror=alert(1)> **a')).toEqual([{ text: '<img src=x onerror=alert(1)> **a', bold: false }]);
    const [p] = parseMarkdown('<script>alert(1)</script>');
    expect(p).toEqual({ type: 'paragraph', inlines: [{ text: '<script>alert(1)</script>', bold: false }] });
  });

  it('gerçek aydınlatma metni: 1 ana başlık, 6 alt başlık, liste ve kalın', () => {
    const blocks = parseMarkdown(TEXT.aydinlatma_md);
    expect(blocks.filter((b) => b.type === 'heading' && b.level === 1)).toHaveLength(1);
    expect(blocks.filter((b) => b.type === 'heading' && b.level === 2)).toHaveLength(6);
    expect(blocks.some((b) => b.type === 'list' && b.items.length === 5)).toBe(true);
    expect(JSON.stringify(blocks)).toContain('{"text":"Veri sorumlusu:","bold":true}');
  });

  it('kaynakta dangerouslySetInnerHTML yok', () => {
    const root = fileURLToPath(new URL('..', import.meta.url));
    const walk = (dir: string): string[] =>
      readdirSync(dir).flatMap((n) => {
        const p = join(dir, n);
        return statSync(p).isDirectory() ? walk(p) : /\.tsx?$/.test(n) && !n.endsWith('.test.ts') ? [p] : [];
      });
    for (const f of walk(root)) expect(readFileSync(f, 'utf8'), f).not.toContain('dangerouslySetInnerHTML');
  });
});

describe('sayfalar', () => {
  it('/giris ve /onay altında "KVKK Aydınlatma Metni" bağlantısı', () => {
    expect(loginSrc).toContain('<KvkkLink />');
    expect(consentSrc).toContain('<KvkkLink />');
  });

  it('/kvkk: tam metin ve iletişim e-postası', () => {
    expect(kvkkPageSrc).toContain('text.aydinlatma_md');
    expect(kvkkPageSrc).toContain('mailto:${text.contact_email}');
  });

  it('06 Fotoğraf: mevcut satır korunur, altına photo_warning', () => {
    expect(photoSrc).toContain('Fotoğraf yapay zekâ ile incelenir, saklanmaz.');
    expect(photoSrc).toContain('kvkk.photo_warning');
    expect(TEXT.photo_warning).toBe('Fotoğrafta yüz, isim ya da belge olmasın.');
  });

  it('onay düğmesi tüm kutular işaretlenmeden pasif, istek sürerken kilitli', () => {
    expect(consentSrc).toMatch(/disabled=\{!ready\}\s+busy=\{submit\.busy\}/);
    expect(consentSrc).toContain('canSubmitConsent(boxes, checked, submit.busy)');
  });
});
