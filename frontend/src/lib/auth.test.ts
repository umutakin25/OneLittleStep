import { describe, expect, it } from 'vitest';
import { ApiError } from '../api/client';
import { homePath } from '../state/session';
import {
  deactivateMessage,
  EMAIL_IN_USE_MESSAGE,
  INVALID_CODE_MESSAGE,
  INVITE_INVALID_MESSAGE,
  inviteErrorMessage,
  inviteTitle,
  isEmail,
  loginErrorMessage,
  RATE_LIMITED_MESSAGE,
  RESEND_SECONDS,
} from './auth';

describe('01 · Giriş', () => {
  it('e-posta ön denetimi', () => {
    expect(isEmail(' ayse@demo.test ')).toBe(true);
    expect(isEmail('ayse@demo')).toBe(false);
    expect(isEmail('')).toBe(false);
  });

  it('401 → "Kod hatalı ya da süresi dolmuş.", 429 → çok fazla deneme', () => {
    expect(loginErrorMessage(new ApiError(401, 'INVALID_CODE', 'x'))).toBe(INVALID_CODE_MESSAGE);
    expect(INVALID_CODE_MESSAGE).toBe('Kod hatalı ya da süresi dolmuş.');
    expect(loginErrorMessage(new ApiError(429, 'RATE_LIMITED', 'x', 60))).toBe(RATE_LIMITED_MESSAGE);
    expect(RATE_LIMITED_MESSAGE).toBe('Çok fazla deneme, biraz sonra tekrar deneyin.');
    expect(loginErrorMessage(new ApiError(0, 'NETWORK_ERROR', 'Bağlantı kurulamadı.'))).toBe('Bağlantı kurulamadı.');
  });

  it('tekrar gönder 60 saniye sonra', () => {
    expect(RESEND_SECONDS).toBe(60);
  });

  it('rol → ana sayfa', () => {
    expect(homePath('admin')).toBe('/yonetim');
    expect(homePath('teacher')).toBe('/ogretmen');
    expect(homePath('parent')).toBe('/ebeveyn');
  });
});

describe('02 · Davet', () => {
  const base = { inviter_name: 'Elif Hanım', center_name: 'Demo Rehabilitasyon Merkezi', email: 'a@b.test' };

  it('başlık role göre', () => {
    expect(inviteTitle({ ...base, kind: 'parent', student_label: 'Ela' })).toBe('Elif Hanım sizi Ela için davet etti');
    expect(inviteTitle({ ...base, kind: 'teacher', student_label: null })).toBe(
      'Demo Rehabilitasyon Merkezi sizi öğretmen olarak davet etti',
    );
    expect(inviteTitle({ ...base, kind: 'admin', student_label: null })).toBe('Demo Rehabilitasyon Merkezi yönetimine davet edildiniz');
  });

  it('14 · Erişimi kapat onay metni', () => {
    expect(deactivateMessage('Elif Hanım')).toBe('Elif Hanım artık giriş yapamayacak. Öğrencileri merkezde kalır.');
  });

  it('hata mesajları: 409 EMAIL_IN_USE, 404 INVITE_INVALID', () => {
    expect(inviteErrorMessage(new ApiError(409, 'EMAIL_IN_USE', 'x'))).toBe(EMAIL_IN_USE_MESSAGE);
    expect(EMAIL_IN_USE_MESSAGE).toBe('Bu adres başka bir hesapta kullanılıyor.');
    expect(inviteErrorMessage(new ApiError(404, 'INVITE_INVALID', 'x'))).toBe(INVITE_INVALID_MESSAGE);
  });
});
