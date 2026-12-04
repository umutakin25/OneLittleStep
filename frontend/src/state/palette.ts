import { useEffect, useState } from 'react';

export type PaletteId = '0_4' | '5_8';

export const PALETTES: Record<PaletteId, { label: string; colors: [string, string, string] }> = {
  '0_4': { label: '0–4 yaş', colors: ['#4289DC', '#EE6856', '#FFE065'] },
  '5_8': { label: '5–8 yaş', colors: ['#FF9F55', '#82D2C5', '#C8DF89'] },
};

const KEY = 'ols_palette';

export function paletteForAgeBand(ageBand: string | null | undefined): PaletteId {
  return ageBand === '0_2' || ageBand === '3_4' ? '0_4' : ageBand ? '5_8' : '0_4';
}

export function storedPalette(): PaletteId | null {
  try {
    const v = localStorage.getItem(KEY);
    return v === '0_4' || v === '5_8' ? v : null;
  } catch {
    return null;
  }
}

export function applyPalette(id: PaletteId) {
  const [a, b, c] = PALETTES[id].colors;
  const s = document.documentElement.style;
  s.setProperty('--act-1', a);
  s.setProperty('--act-2', b);
  s.setProperty('--act-3', c);
  document.documentElement.dataset.palette = id;
}

const AGE_KEY = 'ols_age_band';

/** Açılışta: kayıtlı tercih, yoksa son bilinen yaş grubu. */
export function applyInitialPalette() {
  let age: string | null = null;
  try {
    age = localStorage.getItem(AGE_KEY);
  } catch {
    /* yok say */
  }
  applyPalette(storedPalette() ?? paletteForAgeBand(age));
}

/** Yaş grubuna göre varsayılan palet; velinin cihazda kaydettiği tercih önce gelir. */
export function usePalette(ageBand: string | null | undefined) {
  const [pref, setPref] = useState<PaletteId | null>(storedPalette);
  const active = pref ?? paletteForAgeBand(ageBand);
  useEffect(() => {
    try {
      if (ageBand) localStorage.setItem(AGE_KEY, ageBand);
    } catch {
      /* yok say */
    }
  }, [ageBand]);
  useEffect(() => applyPalette(active), [active]);
  const choose = (id: PaletteId) => {
    try {
      localStorage.setItem(KEY, id);
    } catch {
      /* yok say */
    }
    setPref(id);
  };
  return { active, choose };
}
