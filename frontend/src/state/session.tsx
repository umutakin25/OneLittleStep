import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { Role } from '../api/types';

// Yalnız arayüz ipucu: hangi rolle giriş yapıldığı. Yetkiyi her zaman sunucu denetler.
const ROLE_KEY = 'ols_role';

const isRole = (v: unknown): v is Role => v === 'admin' || v === 'teacher' || v === 'parent';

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
  /** Açılıştaki GET /session tamamlandı mı (başarılı ya da değil) */
  ready: boolean;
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

  // Uygulama açılışında rol sunucudan öğrenilir (GET /session).
  useEffect(() => {
    let alive = true;
    api
      .getSession()
      .then((s) => {
        if (!alive) return;
        writeRole(s.role);
        setRole(s.role);
        setServerRole(s.role);
        // Velide ön tanıma durumu da gerekir; onu ilk korumalı sayfa GET /parent/home ile denetler.
        if (s.role !== 'parent') setVerified(s.role);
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
  }, []);

  const value = useMemo(
    () => ({ role, verified, serverRole, ready, signIn, markVerified, clear }),
    [role, verified, serverRole, ready, signIn, markVerified, clear],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession(): SessionCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error('SessionProvider eksik');
  return c;
}
