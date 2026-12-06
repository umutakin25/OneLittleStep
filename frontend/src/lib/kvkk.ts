import { ApiError } from '../api/client';
import type { ConsentBody, KvkkText, Role } from '../api/types';

/** Onay ekranının yolu; korumalı uçlardan 403 consent_required gelince buraya gidilir. */
export const CONSENT_PATH = '/onay';
export const KVKK_PATH = '/kvkk';
export const KVKK_LINK_LABEL = 'KVKK Aydınlatma Metni';
export const CONSENT_SUBMIT_LABEL = 'Onayla ve devam et';

export const VERSION_MISMATCH_MESSAGE = 'Metin güncellendi. Lütfen yeni metni okuyup yeniden onaylayın.';

export type ConsentKey = 'aydinlatma' | 'acik_riza' | 'taahhut';

export interface ConsentBox {
  key: ConsentKey;
  label: string;
}

/**
 * Role göre gösterilecek onay kutuları. Aydınlatma herkes için; açık rıza yalnız veli,
 * taahhüt öğretmen ve yönetici içindir (backend/app/consent.py ile aynı kural).
 */
export function consentBoxes(role: Role, text: KvkkText): ConsentBox[] {
  const boxes: ConsentBox[] = [{ key: 'aydinlatma', label: text.aydinlatma_checkbox }];
  if (role === 'parent') boxes.push({ key: 'acik_riza', label: text.parent_consent_text });
  else boxes.push({ key: 'taahhut', label: text.staff_pledge_text });
  return boxes;
}

export type ConsentChecks = Partial<Record<ConsentKey, boolean>>;

/** "Onayla ve devam et": tüm kutular işaretli ve istek sürmüyorsa etkin. */
export function canSubmitConsent(boxes: ConsentBox[], checked: ConsentChecks, busy: boolean): boolean {
  return !busy && boxes.length > 0 && boxes.every((b) => checked[b.key] === true);
}

/** POST /consent gövdesi: gösterilmeyen kutu her zaman false gider. */
export function consentBody(version: string, boxes: ConsentBox[], checked: ConsentChecks): ConsentBody {
  const on = (k: ConsentKey) => boxes.some((b) => b.key === k) && checked[k] === true;
  return { version, aydinlatma: on('aydinlatma'), acik_riza: on('acik_riza'), taahhut: on('taahhut') };
}

/** Onay sonrası rolün ana sayfası: veli ön tanıma tamamlanmadıysa /tanisma. */
export function afterConsentPath(role: Role, onboardingCompleted = true): string {
  if (role === 'teacher') return '/ogretmen';
  if (role === 'admin') return '/yonetim';
  return onboardingCompleted ? '/ebeveyn' : '/tanisma';
}

export type ConsentErrorView = { kind: 'version-mismatch'; message: string } | { kind: 'inline'; message: string };

/** POST /consent hatasının ekrandaki karşılığı: 409 metni yeniden yükletir. */
export function consentErrorView(err: unknown): ConsentErrorView {
  if (err instanceof ApiError) {
    if (err.status === 409 && err.code === 'CONSENT_VERSION_MISMATCH')
      // Metin ekranda kendiliğinden yenilendiği için "sayfayı yenileyin" yerine bu mesaj gösterilir.
      return { kind: 'version-mismatch', message: VERSION_MISMATCH_MESSAGE };
    return { kind: 'inline', message: err.message };
  }
  return { kind: 'inline', message: err instanceof Error ? err.message : 'Onay kaydedilemedi.' };
}
