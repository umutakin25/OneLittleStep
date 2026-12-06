import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { Role } from '../api/types';
import { CONSENT_PATH } from '../lib/kvkk';

// Yalnız arayüz ipucu: hangi rolle giriş yapıldığı. Yetkiyi her zaman sunucu denetler.
const ROLE_KEY = 'ols_role';

const isRole = (v: unknown): v is Role => v === 'admin' || v === 'teacher' || v === 'parent';

/**
 * GET /consent → onay gerekiyor mu. Uç yoksa ya da ulaşılamıyorsa akış durdurulmaz (false);
 * onay gerçekten gerekiyorsa korumalı uçlar 403 consent_required ile yine /onay'a yönlendirir.
 */
export async function fetchConsentRequired(): Promise<boolean> {
  try {
    return (await api.getConsent()).required === true;
  } catch {
    return false;
  }
}

/** Girişten sonra gidilecek yer: onay gerekiyorsa /onay, yoksa verilen sayfa. */
export async function pathAfterSignIn(target: string): Promise<{ path: string; consentRequired: boolean }> {
  const consentRequired = await fetchConsentRequired();
  return { path: consentRequired ? CONSENT_PATH : target, consentRequired };
}

/** Başarılı giriş ya da davet kabulü sonrası rolün ana sayfası. */
export function homePath(role: Role): string {
  return role === 'admin' ? '/yonetim' : role === 'teacher' ? '/ogretmen' : '/ebeveyn';
}

function readRole(): Role | null {
  try {
    const v = localStorage.getItem(ROLE_KEY);
    return isRole(v) ? v : null;
  } catch {
    return null;
  }
}

function writeRole(r: Role | null) {
  try {
    if (r) localStorage.setItem(ROLE_KEY, r);
    else localStorage.removeItem(ROLE_KEY);
  } catch {
    /* depolama kapalıysa yalnız bellekte tut */
  }
}

interface SessionCtx {
  role: Role | null;
  /** Bu sayfa yüklemesinde sunucunun doğruladığı rol */
  verified: Role | null;
  /** Sunucunun bildirdiği rol (GET /session ya da giriş yanıtı); bilinmiyorsa null */
  serverRole: Role | null;
  /** Açılıştaki GET /session (ve oturum varsa GET /consent) tamamlandı mı (başarılı ya da değil) */
  ready: boolean;
  /** KVKK onayı gerekiyor mu (GET /consent). Bilinmiyorsa false; korumalı uç 403 ile yakalar. */
  consentRequired: boolean;
  setConsentRequired: (required: boolean) => void;
  signIn: (role: Role) => void;
  markVerified: (role: Role) => void;
  clear: () => void;
}

const Ctx = createContext<SessionCtx | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [role, setRole] = useState<Role | null>(readRole);
  const [verified, setVerified] = useState<Role | null>(null);
  const [ready, setReady] = useState(false);
  const [serverRole, setServerRole] = useState<Role | null>(null);
  const [consentRequired, setConsentRequired] = useState(false);

  // Uygulama açılışında rol sunucudan öğrenilir (GET /session), ardından KVKK onayı (GET /consent).
  useEffect(() => {
    let alive = true;
    api
      .getSession()
      .then(async (s) => {
        if (!alive) return;
        writeRole(s.role);
        setRole(s.role);
        setServerRole(s.role);
        // Velide ön tanıma durumu da gerekir; onu ilk korumalı sayfa GET /parent/home ile denetler.
        if (s.role !== 'parent') setVerified(s.role);
        const required = await fetchConsentRequired();
        if (alive) setConsentRequired(required);
      })
      .catch((e: unknown) => {
        if (!alive) return;
        // 401: oturum yok. Ağ hatasında yerel ipucu korunur, korumalı sayfa yeniden dener.
        if (e instanceof ApiError && e.status === 401) {
          writeRole(null);
          setRole(null);
        }
      })
      .finally(() => {
        if (alive) setReady(true);
      });
    return () => {
      alive = false;
    };
  }, []);

  const signIn = useCallback((r: Role) => {
    writeRole(r);
    setRole(r);
    setVerified(r);
    setServerRole(r);
  }, []);

  const markVerified = useCallback((r: Role) => {
    setVerified(r);
    setRole(r);
    setServerRole(r);
  }, []);

  const clear = useCallback(() => {
    writeRole(null);
    try {
      sessionStorage.removeItem('ols_onb');
      sessionStorage.removeItem('ols_profile');
    } catch {
      /* yok say */
    }
    setRole(null);
    setVerified(null);
    setServerRole(null);
    setConsentRequired(false);
  }, []);

  const value = useMemo(
    () => ({ role, verified, serverRole, ready, consentRequired, setConsentRequired, signIn, markVerified, clear }),
    [role, verified, serverRole, ready, consentRequired, signIn, markVerified, clear],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession(): SessionCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error('SessionProvider eksik');
  return c;
}
