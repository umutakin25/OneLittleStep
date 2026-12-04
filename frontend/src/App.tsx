import { useEffect, useState, type ReactNode } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { ApiError, onApiEvent } from './api/client';
import { api } from './api/endpoints';
import type { Role } from './api/types';
import { Button, Loading } from './components/ui';
import { useOnline } from './lib/hooks';
import { FlowProvider, useFlow } from './state/flow';
import { SessionProvider, useSession } from './state/session';
import LoginPage from './pages/Login';
import RegisterPage from './pages/Register';
import OnboardingPage from './pages/Onboarding';
import OnboardingSummaryPage from './pages/OnboardingSummary';
import ParentHomePage from './pages/ParentHome';
import WeeklyReportPage from './pages/WeeklyReport';
import PhotoPage from './pages/Photo';
import PhotoRetryPage from './pages/PhotoRetry';
import ActivityPage from './pages/Activity';
import OutcomePage from './pages/Outcome';
import SavedPage from './pages/Saved';
import HistoryPage from './pages/History';
import ProfilePage from './pages/Profile';
import TeacherPage from './pages/Teacher';

function OfflineBanner() {
  const online = useOnline();
  if (online) return null;
  return (
    <div className="offline-banner" role="status">
      Çevrimdışısınız. Bilgiler ve kayıtlar için internet bağlantısı gerekiyor.
    </div>
  );
}

/** API'den gelen 401 / 403 olaylarını gezinmeye çevirir. */
function ApiEventBridge() {
  const navigate = useNavigate();
  const session = useSession();
  const { clearAll } = useFlow();
  useEffect(
    () =>
      onApiEvent((e) => {
        if (e === 'unauthorized') {
          const hadSession = session.role !== null;
          session.clear();
          clearAll();
          navigate('/giris', { replace: true, state: { expired: hadSession } });
        } else if (e === 'onboarding-required') {
          navigate('/tanisma', { replace: true });
        } else if (e === 'forbidden') {
          session.clear();
          clearAll();
          navigate('/giris', { replace: true });
        }
      }),
    [navigate, session, clearAll],
  );
  return null;
}

/** Korumalı sayfa: sayfa yenilendiğinde rolü sunucudan, role ait GET isteğiyle denetler. */
function RequireRole({ role, allowIncomplete, children }: { role: Role; allowIncomplete?: boolean; children: ReactNode }) {
  const session = useSession();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const ok = session.verified === role;

  useEffect(() => {
    if (ok) return;
    let alive = true;
    setError(null);
    (async () => {
      try {
        if (role === 'parent') {
          const home = await api.parentHome();
          if (!alive) return;
          session.markVerified('parent');
          if (!home.onboarding_completed && !allowIncomplete) navigate('/tanisma', { replace: true });
        } else {
          await api.teacherDashboard();
          if (!alive) return;
          session.markVerified('teacher');
        }
      } catch (e) {
        if (!alive) return;
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) return; // olay köprüsü yönlendirir
        setError(e instanceof Error ? e.message : 'Bir sorun oluştu.');
      }
    })();
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ok, role, attempt]);

  if (ok) return <>{children}</>;
  if (error)
    return (
      <main className="page center-page">
        <p role="alert">{error}</p>
        <Button onClick={() => setAttempt((n) => n + 1)}>Yeniden dene</Button>
      </main>
    );
  return (
    <main className="page center-page">
      <Loading />
    </main>
  );
}

function RootRedirect() {
  const { role } = useSession();
  if (role === 'teacher') return <Navigate to="/ogretmen" replace />;
  if (role === 'parent') return <Navigate to="/ebeveyn" replace />;
  return <Navigate to="/giris" replace />;
}

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

const parent = (el: ReactNode, allowIncomplete = false) => (
  <RequireRole role="parent" allowIncomplete={allowIncomplete}>
    {el}
  </RequireRole>
);

export default function App() {
  return (
    <BrowserRouter>
      <SessionProvider>
        <FlowProvider>
          <OfflineBanner />
          <ApiEventBridge />
          <ScrollToTop />
          <Routes>
            <Route path="/" element={<RootRedirect />} />
            <Route path="/giris" element={<LoginPage />} />
            <Route path="/kayit" element={<RegisterPage />} />
            <Route path="/tanisma" element={parent(<OnboardingPage />, true)} />
            <Route path="/tanisma/ozet" element={parent(<OnboardingSummaryPage />, true)} />
            <Route path="/ebeveyn" element={parent(<ParentHomePage />)} />
            <Route path="/ebeveyn/rapor" element={parent(<WeeklyReportPage />)} />
            <Route path="/ebeveyn/fotograf" element={parent(<PhotoPage />)} />
            <Route path="/ebeveyn/fotograf/yeniden" element={parent(<PhotoRetryPage />)} />
            <Route path="/ebeveyn/etkinlik" element={parent(<ActivityPage />)} />
            <Route path="/ebeveyn/sonuc" element={parent(<OutcomePage />)} />
            <Route path="/ebeveyn/tamam" element={parent(<SavedPage />)} />
            <Route path="/ebeveyn/gecmis" element={parent(<HistoryPage />)} />
            <Route path="/ebeveyn/profil" element={parent(<ProfilePage />)} />
            <Route
              path="/ogretmen"
              element={
                <RequireRole role="teacher">
                  <TeacherPage />
                </RequireRole>
              }
            />
            <Route path="*" element={<RootRedirect />} />
          </Routes>
        </FlowProvider>
      </SessionProvider>
    </BrowserRouter>
  );
}
