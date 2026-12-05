export type ShareResult = 'shared' | 'copied' | 'cancelled' | 'failed';

interface ShareEnv {
  share?: (data: ShareData) => Promise<void>;
  clipboard?: { writeText: (text: string) => Promise<void> };
}

/**
 * Davet bağlantısını paylaşır: Web Share API varsa onunla, yoksa panoya kopyalar.
 * Kullanıcı paylaşımı iptal ederse 'cancelled' döner.
 */
export async function shareLink(
  data: { title: string; text: string; url: string },
  env: ShareEnv = typeof navigator === 'undefined' ? {} : (navigator as ShareEnv),
): Promise<ShareResult> {
  if (env.share) {
    try {
      await env.share.call(env, data);
      return 'shared';
    } catch (e) {
      if ((e as DOMException)?.name === 'AbortError') return 'cancelled';
      // Paylaşım açılamadıysa panoya düş.
    }
  }
  if (env.clipboard) {
    try {
      await env.clipboard.writeText(data.url);
      return 'copied';
    } catch {
      return 'failed';
    }
  }
  return 'failed';
}

export const SHARE_MESSAGE: Record<ShareResult, string> = {
  shared: 'Paylaşım açıldı.',
  copied: 'Bağlantı panoya kopyalandı.',
  cancelled: '',
  failed: 'Kopyalanamadı. Bağlantıyı seçip elle kopyalayın.',
};
