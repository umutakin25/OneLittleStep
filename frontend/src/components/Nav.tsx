import { NavLink, useNavigate } from 'react-router-dom';
import type { ReactNode } from 'react';

/** Etkinlik akışında başlığın üstündeki tek Geri düğmesi. */
export function BackButton({ fallback, label = 'Geri' }: { fallback: string; label?: string }) {
  const navigate = useNavigate();
  const onClick = () => {
    const idx = (window.history.state as { idx?: number } | null)?.idx ?? 0;
    if (idx > 0) navigate(-1);
    else navigate(fallback, { replace: true });
  };
  return (
    <button type="button" className="back-btn" onClick={onClick}>
      <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M15 5l-7 7 7 7" stroke="currentColor" strokeWidth="2.4" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {label}
    </button>
  );
}

const icons: Record<string, ReactNode> = {
  home: <path d="M4 11l8-7 8 7v8a1 1 0 0 1-1 1h-4v-6h-6v6H5a1 1 0 0 1-1-1z" />,
  history: (
    <>
      <circle cx="12" cy="12" r="8" />
      <path d="M12 7v5l3 2" />
    </>
  ),
  profile: (
    <>
      <circle cx="12" cy="8.5" r="3.8" />
      <path d="M4.5 20c1.2-4 4-6 7.5-6s6.3 2 7.5 6" />
    </>
  ),
};

function NavIcon({ name }: { name: keyof typeof icons }) {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      {icons[name]}
    </svg>
  );
}

export function BottomNav() {
  return (
    <nav className="bottom-nav" aria-label="Ana menü">
      <NavLink to="/ebeveyn" end>
        <NavIcon name="home" />
        <span>Ana sayfa</span>
      </NavLink>
      <NavLink to="/ebeveyn/gecmis">
        <NavIcon name="history" />
        <span>Geçmiş</span>
      </NavLink>
      <NavLink to="/ebeveyn/profil">
        <NavIcon name="profile" />
        <span>Profil</span>
      </NavLink>
    </nav>
  );
}
