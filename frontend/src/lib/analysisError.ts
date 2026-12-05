import { ApiError, CLIENT_TIMEOUT, NETWORK_ERROR } from '../api/client';

export const ANALYZING_MESSAGE = 'Fotoğraf inceleniyor, bu 20 saniye kadar sürebilir.';

export const TIMEOUT_MESSAGE =
  'Fotoğraf incelemesi beklenenden uzun sürdü. Bağlantınızı kontrol edip yeniden deneyin ya da malzemeyi elle seçin.';

/** POST /parent/analyses hatasının 06 ekranında nasıl gösterileceği. */
export type AnalysisErrorView =
  | { kind: 'inline'; message: string; retry: boolean }
  | { kind: 'retry-screen' }
  | { kind: 'ignore' };

export function analysisErrorView(e: unknown): AnalysisErrorView {
  if (!(e instanceof ApiError)) {
    return { kind: 'inline', message: e instanceof Error ? e.message : 'Fotoğraf gönderilemedi.', retry: false };
  }
  switch (e.code) {
    case CLIENT_TIMEOUT:
      return { kind: 'inline', message: TIMEOUT_MESSAGE, retry: true };
    case NETWORK_ERROR:
      return { kind: 'inline', message: e.message, retry: true };
    case 'PHOTO_TOO_LARGE':
      return { kind: 'inline', message: 'Fotoğraf çok büyük (en fazla 5 MB). Daha küçük bir fotoğraf seçin.', retry: false };
    case 'PHOTO_TYPE_UNSUPPORTED':
      return { kind: 'inline', message: 'Bu dosya türü desteklenmiyor. JPEG, PNG ya da WebP fotoğraf seçin.', retry: false };
    case 'MODEL_UNAVAILABLE':
      return { kind: 'retry-screen' };
  }
  if (e.status === 401 || e.status === 403) return { kind: 'ignore' }; // olay köprüsü yönlendirir
  return { kind: 'inline', message: e.message, retry: false };
}
