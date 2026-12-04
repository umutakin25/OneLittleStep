import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { ParentHome } from '../api/types';
import { BottomNav } from '../components/Nav';
import { ObservationPills, OutcomeCounters } from '../components/Report';
import { Button, ErrorText, Loading, usePhotoInputs } from '../components/ui';
import { formatDateTime, initial } from '../lib/labels';
import { useFlow } from '../state/flow';
import { usePalette } from '../state/palette';

export function useParentHome() {
  const [home, setHome] = useState<ParentHome | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [n, setN] = useState(0);
  useEffect(() => {
    let alive = true;
    setError(null);
    api
      .parentHome()
      .then((h) => alive && setHome(h))
      .catch((e) => alive && !(e instanceof ApiError && (e.status === 401 || e.status === 403)) && setError(e.message));
    return () => {
      alive = false;
    };
  }, [n]);
  return { home, error, reload: () => setN((x) => x + 1) };
}

export default function ParentHomePage() {
  const navigate = useNavigate();
  const { home, error, reload } = useParentHome();
  const { setPhoto, resetFlow } = useFlow();
  usePalette(home?.age_band);

  const { inputs, openCamera, openGallery } = usePhotoInputs((file) => {
    resetFlow();
    setPhoto(file);
    navigate('/ebeveyn/fotograf');
  });

  useEffect(() => {
    if (home && !home.onboarding_completed) navigate('/tanisma', { replace: true });
  }, [home, navigate]);

  if (error)
    return (
      <main className="page center-page">
        <ErrorText>{error}</ErrorText>
        <Button onClick={reload}>Yeniden dene</Button>
      </main>
    );
  if (!home)
    return (
      <main className="page center-page">
        <Loading />
      </main>
    );

  const r = home.week_report;

  return (
    <>
      <main className="page has-bottom-nav">
        <header className="home-header">
          <span className="avatar" aria-hidden="true">
            {initial(home.student.label)}
          </span>
          <div>
            <h1 className="home-title">{home.student.label} · küçük adımlar</h1>
            <p className="muted">
              {home.center_name} · {home.teacher_name}
            </p>
          </div>
        </header>

        <section className="activity-card" aria-labelledby="hello">
          <h2 id="hello">Merhaba {home.parent_name}</h2>
          <p className="activity-lead">Bugün kısa bir etkinlik zamanı.</p>
          <p className="activity-sub">Evdeki malzemelerin fotoğrafını çekin, ne çalışacağınızı biz önerelim.</p>
          <Button variant="light" onClick={openCamera}>
            Fotoğraf çek
          </Button>
          <button type="button" className="link-btn link-on-blue" onClick={openGallery}>
            Galeriden yükle
          </button>
          {inputs}
        </section>

        {home.teacher_note && (
          <section className="card note-card" aria-labelledby="teacher-note">
            <h2 id="teacher-note" className="card-title">
              Öğretmeninden not
            </h2>
            <p className="pre-line">{home.teacher_note.text}</p>
            <p className="muted small">
              {home.teacher_name} · {formatDateTime(home.teacher_note.created_at)}
            </p>
          </section>
        )}

        <section className="card" aria-labelledby="this-week">
          <h2 id="this-week" className="card-title">
            Bu hafta
          </h2>
          {r.total === 0 ? (
            <p className="muted">Bu hafta henüz etkinlik yok. İlk etkinliği birlikte yapalım.</p>
          ) : (
            <>
              <p className="big-number">
                <strong>{r.total}</strong> etkinlik
              </p>
              <OutcomeCounters report={r} />
              <ul className="goal-rows" aria-label="Hedef bazında">
                {r.by_goal.map((g) => (
                  <li key={g.goal_id}>
                    <span>{g.goal_title}</span>
                    <strong>{g.total}</strong>
                  </li>
                ))}
              </ul>
              {r.top_observations.length > 0 && (
                <>
                  <h3 className="mini-heading">En çok görülen</h3>
                  <ObservationPills report={r} />
                </>
              )}
            </>
          )}
          <Link to="/ebeveyn/rapor" className="text-link block-link">
            Öğretmene giden haftalık rapor
          </Link>
        </section>
      </main>
      <BottomNav />
    </>
  );
}
