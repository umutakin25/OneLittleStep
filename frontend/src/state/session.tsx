import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import type { Role } from '../api/types';

// Yalnız arayüz ipucu: hangi rolle giriş yapıldığı. Yetkiyi her zaman sunucu denetler.
const ROLE_KEY = 'ols_role';

function readRole(): Role | null {
  try {
    const v = localStorage.getItem(ROLE_KEY);
    return v === 'teacher' || v === 'parent' ? v : null;
  } catch {
    return null;
  }
}

interface SessionCtx {
  role: Role | null;
  /** Bu sayfa yüklemesinde sunucunun doğruladığı rol */
  verified: Role | null;
  signIn: (role: Role) => void;
  markVerified: (role: Role) => void;
  clear: () => void;
}

const Ctx = createContext<SessionCtx | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [role, setRole] = useState<Role | null>(readRole);
  const [verified, setVerified] = useState<Role | null>(null);

  const signIn = useCallback((r: Role) => {
    try {
      localStorage.setItem(ROLE_KEY, r);
    } catch {
      /* depolama kapalıysa yalnız bellekte tut */
    }
    setRole(r);
    setVerified(r);
  }, []);

  const markVerified = useCallback((r: Role) => {
    setVerified(r);
    setRole(r);
  }, []);

  const clear = useCallback(() => {
    try {
      localStorage.removeItem(ROLE_KEY);
      sessionStorage.removeItem('ols_onb');
      sessionStorage.removeItem('ols_profile');
    } catch {
      /* yok say */
    }
    setRole(null);
    setVerified(null);
  }, []);

  const value = useMemo(() => ({ role, verified, signIn, markVerified, clear }), [role, verified, signIn, markVerified, clear]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession(): SessionCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error('SessionProvider eksik');
  return c;
}
