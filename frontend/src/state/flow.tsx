import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import type { AnalysisResult, Attempt, Plan, ReasonCode } from '../api/types';

// Etkinlik akışının bellekteki durumu. Fotoğraf yalnız bellekte, önizleme için tutulur.
export interface FlowState {
  photo: { file: File; url: string } | null;
  analysis: AnalysisResult | null;
  manual: boolean;
  retryReason: ReasonCode;
  selected: string[];
  confirmed: boolean;
  plan: Plan | null;
  attempt: Attempt | null;
  /** Bu oturumda sonucu kaydedilmiş planlar: geri gezinme yeni kayıt göndermesin. */
  recorded: Record<string, Attempt>;
  notice: string | null;
}

const empty: FlowState = {
  photo: null,
  analysis: null,
  manual: false,
  retryReason: null,
  selected: [],
  confirmed: false,
  plan: null,
  attempt: null,
  recorded: {},
  notice: null,
};

interface FlowCtx {
  flow: FlowState;
  update: (patch: Partial<FlowState>) => void;
  setPhoto: (file: File | null) => void;
  /** Yeni etkinlik için akışı sıfırla (kayıtlı plan listesi korunur). */
  resetFlow: () => void;
  clearAll: () => void;
}

const Ctx = createContext<FlowCtx | null>(null);

export function FlowProvider({ children }: { children: ReactNode }) {
  const [flow, setFlow] = useState<FlowState>(empty);

  const update = useCallback((patch: Partial<FlowState>) => setFlow((f) => ({ ...f, ...patch })), []);

  const setPhoto = useCallback((file: File | null) => {
    setFlow((f) => {
      if (f.photo) URL.revokeObjectURL(f.photo.url);
      return {
        ...f,
        photo: file ? { file, url: URL.createObjectURL(file) } : null,
        analysis: null,
        manual: false,
        selected: [],
        confirmed: false,
        plan: null,
        attempt: null,
        notice: null,
      };
    });
  }, []);

  const resetFlow = useCallback(() => {
    setFlow((f) => {
      if (f.photo) URL.revokeObjectURL(f.photo.url);
      return { ...empty, recorded: f.recorded };
    });
  }, []);

  const clearAll = useCallback(() => {
    setFlow((f) => {
      if (f.photo) URL.revokeObjectURL(f.photo.url);
      return empty;
    });
  }, []);

  const value = useMemo(() => ({ flow, update, setPhoto, resetFlow, clearAll }), [flow, update, setPhoto, resetFlow, clearAll]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useFlow(): FlowCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error('FlowProvider eksik');
  return c;
}
