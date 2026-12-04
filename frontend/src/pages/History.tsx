import { useEffect, useState } from 'react';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { Attempt } from '../api/types';
import { BottomNav } from '../components/Nav';
import { Button, ErrorText, Loading, Pill } from '../components/ui';
import { formatDateTime, OBSERVATION_LABEL, OUTCOME_LABEL } from '../lib/labels';

function HistoryItem({ a }: { a: Attempt }) {
  const [open, setOpen] = useState(false);
  const id = `att-${a.id}`;
  return (
    <li className="history-item">
      <button type="button" className="history-head" aria-expanded={open} aria-controls={id} onClick={() => setOpen((o) => !o)}>
        <span className="history-date">{formatDateTime(a.created_at)}</span>
        <span className="history-goal">{a.goal_title}</span>
        <span className="muted small">{a.method_title}</span>
        <span className={`badge badge-${a.outcome}`}>{OUTCOME_LABEL[a.outcome]}</span>
        {a.note && !open && <span className="clamp-2">{a.note}</span>}
      </button>
      {open && (
        <div id={id} className="history-body">
          {a.observations.length > 0 && (
            <ul className="pill-row" aria-label="Gözlemler">
              {a.observations.map((c) => (
                <li key={c}>
                  <Pill>{OBSERVATION_LABEL[c] ?? c}</Pill>
                </li>
              ))}
            </ul>
          )}
          {a.summary && (
            <>
              <h3 className="mini-heading">Otomatik özet</h3>
              <p>{a.summary}</p>
            </>
          )}
          {a.note && (
            <>
              <h3 className="mini-heading">Notunuz</h3>
              <p className="pre-line">{a.note}</p>
            </>
          )}
          {!a.note && !a.summary && <p className="muted small">Düğmeyle kaydedildi.</p>}
        </div>
      )}
    </li>
  );
}

export default function HistoryPage() {
  const [items, setItems] = useState<Attempt[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [n, setN] = useState(0);

  useEffect(() => {
    let alive = true;
    setError(null);
    api
      .parentAttempts()
      .then((a) => alive && setItems(a))
      .catch((e) => alive && !(e instanceof ApiError && (e.status === 401 || e.status === 403)) && setError(e.message));
    return () => {
      alive = false;
    };
  }, [n]);

  return (
    <>
      <main className="page has-bottom-nav">
        <h1>Geçmiş</h1>
        {error && (
          <>
            <ErrorText>{error}</ErrorText>
            <Button onClick={() => setN((x) => x + 1)}>Yeniden dene</Button>
          </>
        )}
        {!items && !error && <Loading />}
        {items && items.length === 0 && <p className="muted">Henüz etkinlik yok</p>}
        {items && items.length > 0 && (
          <ul className="history-list">
            {items.map((a) => (
              <HistoryItem key={a.id} a={a} />
            ))}
          </ul>
        )}
      </main>
      <BottomNav />
    </>
  );
}
