import { ApiError } from '../api/client';
import type { InviteInfo } from '../api/types';

/** "Kodu tekrar gönder" bağlantısı bu kadar saniye sonra etkinleşir. */
export const RESEND_SECONDS = 60;

export const CODE_SENT_MESSAGE =
  'Bu adres kayıtlıysa 6 haneli bir kod gönderdik. Gelen kutunuzu ve spam klasörünü kontrol edin.';
export const INVALID_CODE_MESSAGE = 'Kod hatalı ya da süresi dolmuş.';
export const RATE_LIMITED_MESSAGE = 'Çok fazla deneme, biraz sonra tekrar deneyin.';
export const INVITE_INVALID_MESSAGE = 'Bu davet geçersiz ya da süresi dolmuş. Yeni davet isteyin.';
export const EMAIL_IN_USE_MESSAGE = 'Bu adres başka bir hesapta kullanılıyor.';

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** İstemci tarafı ön denetim; asıl doğrulama sunucudadır. */
export function isEmail(v: string): boolean {
  return EMAIL_RE.test(v.trim());
}

/** Giriş ekranındaki hata mesajı (401 INVALID_CODE, 429 RATE_LIMITED, diğerleri). */
export function loginErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 401) return INVALID_CODE_MESSAGE;
    if (err.status === 429) return RATE_LIMITED_MESSAGE;
    return err.message;
  }
  return err instanceof Error ? err.message : 'Giriş yapılamadı.';
}

/** Davet ekranı başlığı: davet türüne göre. */
export function inviteTitle(info: InviteInfo): string {
  if (info.kind === 'parent') return `${info.inviter_name} sizi ${info.student_label ?? ''} için davet etti`;
  if (info.kind === 'teacher') return `${info.center_name} sizi öğretmen olarak davet etti`;
  return `${info.center_name} yönetimine davet edildiniz`;
}

/** 14 · "Erişimi kapat" onay metni. */
export function deactivateMessage(name: string): string {
  return `${name} artık giriş yapamayacak. Öğrencileri merkezde kalır.`;
}

/** Davet işlemlerindeki hata mesajı (409 EMAIL_IN_USE, 404 INVITE_INVALID). */
export function inviteErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code === 'EMAIL_IN_USE') return EMAIL_IN_USE_MESSAGE;
    if (err.code === 'INVITE_INVALID') return INVITE_INVALID_MESSAGE;
    return err.message;
  }
  return err instanceof Error ? err.message : 'İşlem tamamlanamadı.';
}
