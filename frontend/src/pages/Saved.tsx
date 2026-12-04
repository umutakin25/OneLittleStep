import { useEffect, useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { api } from '../api/endpoints';
import { Illustration } from '../components/Illustration';
import { Button, Pill } from '../components/ui';
import { OBSERVATION_LABEL, OUTCOME_LABEL } from '../lib/labels';
import { useFlow } from '../state/flow';

export default function SavedPage() {
  const navigate = useNavigate();
  const { flow, resetFlow } = useFlow();
  const [total, setTotal] = useState<number | null>(null);
  const attempt = flow.attempt;

  useEffect(() => {
    if (!attempt) return;
    let alive = true;
    api
      .parentHome()
      .then((h) => alive && setTotal(h.week_report.total))
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [attempt]);

  if (!attempt) return <Navigate to="/ebeveyn" replace />;

  const home = () => {
    resetFlow();
    navigate('/ebeveyn', { replace: true });
  };

  const unclear = attempt.outcome === 'unclear';

  return (
    <main className="page">
      <div className="saved-hero">
        <Illustration kind="done" size={130} />
        <h1 className="center">Kaydedildi</h1>
      </div>

      <section className="card" aria-labelledby="summary-title">
        <h2 id="summary-title" className="card-title">
          Öğretmene giden özet
        </h2>
        <p>
          <span className="muted">Beceri: </span>
          <strong>{attempt.goal_title}</strong>
        </p>
        {unclear ? (
          <p>Notunuz kaydedildi, otomatik özet oluşturulamadı.</p>
        ) : (
          <p>
            <span className="muted">Sonuç: </span>
            <span className={`badge badge-${attempt.outcome}`}>{OUTCOME_LABEL[attempt.outcome]}</span>
          </p>
        )}
        {attempt.input === 'note' && (
          <>
            {attempt.observations.length > 0 && (
              <ul className="pill-row" aria-label="Gözlemler">
                {attempt.observations.map((c) => (
                  <li key={c}>
                    <Pill>{OBSERVATION_LABEL[c] ?? c}</Pill>
                  </li>
                ))}
              </ul>
            )}
            {attempt.summary && (
              <div className="sub-block">
                <h3 className="mini-heading">Otomatik özet</h3>
                <p>{attempt.summary}</p>
              </div>
            )}
            {attempt.note && (
              <div className="sub-block">
                <h3 className="mini-heading">Notunuz</h3>
                <p className="pre-line">{attempt.note}</p>
              </div>
            )}
          </>
        )}
      </section>

      {total !== null && <p className="center muted">Bu hafta {total} etkinlik</p>}

      <Button onClick={home}>Ana sayfaya dön</Button>
    </main>
  );
}
