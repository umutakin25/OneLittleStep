import type { Approach, Outcome, PlanSource, ReasonCode, SupportLevel } from '../api/types';

// Sözleşmedeki sabit etiket tabloları.
export const OUTCOME_LABEL: Record<Outcome, string> = {
  independent: 'Tamamen kendi yaptı',
  assisted: 'Yardımla yaptı',
  not_done: 'Yapamadı',
  unclear: 'Not analiz edilemedi',
};

export const OBSERVATION_LABEL: Record<string, string> = {
  needed_modeling: 'Gösterme gerekti',
  needed_verbal_prompt: 'Sözel ipucu gerekti',
  partial_success: 'Kısmen yaptı',
  quick_success: 'Hızlı başardı',
  distracted: 'Dikkati dağıldı',
  refused: 'İstemedi',
  enjoyed: 'Keyif aldı',
  material_issue: 'Malzeme uygun değildi',
};

export const SUPPORT_LABEL: Record<SupportLevel, string> = {
  verbal: 'Sözel yönerge',
  modeling_allowed: 'Gösterme serbest',
};

/** v5: plan kartındaki küçük yaklaşım etiketi. */
export const APPROACH_LABEL: Record<Approach, string> = {
  verbal: 'Sözel yönerge',
  model: 'Model olma',
  choice: 'Seçim yapma',
  imitation: 'Taklit',
  play: 'Oyun içinde',
};

export const SOURCE_TEXT: Record<PlanSource, string> = {
  spark: 'Son denemelere göre seçildi',
  fallback: 'Hazır etkinlik',
  mock: 'Demo verisi',
};

export function retryMessage(code: ReasonCode): string {
  switch (code) {
    case 'UNSAFE_OBJECT':
      return 'Bu fotoğrafta küçük ve yutulabilir bir nesne olabilir';
    case 'MODEL_UNAVAILABLE':
      return 'Fotoğraf şu anda incelenemedi';
    default:
      return 'Malzemeleri doğrulayamadık';
  }
}

const dateFmt = new Intl.DateTimeFormat('tr-TR', {
  timeZone: 'Europe/Istanbul',
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
});
const dayFmt = new Intl.DateTimeFormat('tr-TR', { timeZone: 'Europe/Istanbul', day: 'numeric', month: 'long' });

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : dateFmt.format(d);
}

export function formatDay(iso: string | null | undefined): string {
  if (!iso) return '';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : dayFmt.format(d);
}

export function initial(name: string): string {
  return (name.trim()[0] ?? '?').toLocaleUpperCase('tr-TR');
}
