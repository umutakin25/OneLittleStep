import { useCallback, useEffect, useState } from 'react';
import { api } from '../api/endpoints';
import type { KvkkText } from '../api/types';

// GET /kvkk sekme boyunca bir kez istenir; sürüm uyuşmazlığında (409) yeniden yüklenir.
let cache: Promise<KvkkText> | null = null;

export function loadKvkk(force = false): Promise<KvkkText> {
  if (force || !cache) {
    const p = api.getKvkk();
    cache = p;
    p.catch(() => {
      if (cache === p) cache = null; // hata önbellekte kalmasın
    });
  }
  return cache;
}

/** Yalnız testler için. */
export function resetKvkkCache() {
  cache = null;
}

/** KVKK metni; `reload(true)` önbelleği atlayıp yeniden ister. */
export function useKvkk() {
  const [text, setText] = useState<KvkkText | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState<{ n: number; force: boolean }>({ n: 0, force: false });

  useEffect(() => {
    let alive = true;
    setError(null);
    loadKvkk(attempt.force)
      .then((t) => alive && setText(t))
      .catch((e: unknown) => alive && setError(e instanceof Error ? e.message : 'Metin yüklenemedi.'));
    return () => {
      alive = false;
    };
  }, [attempt]);

  const reload = useCallback((force = false) => setAttempt((a) => ({ n: a.n + 1, force })), []);
  return { text, error, reload };
}
