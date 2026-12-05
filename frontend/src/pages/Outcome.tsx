import { useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { ButtonOutcome } from '../api/types';
import { BackButton } from '../components/Nav';
import { Button, ErrorText, Notice } from '../components/ui';
import { planTitle } from '../lib/activity';
import { useSpeechRecognition, useSubmit } from '../lib/hooks';
import { useFlow } from '../state/flow';

type Choice = ButtonOutcome | 'note';

const OPTIONS: { value: Choice; title: string; sub: string }[] = [
  { value: 'independent', title: 'Tamamen kendi yaptı', sub: 'Yardım olmadan' },
  { value: 'assisted', title: 'Yardımla yaptı', sub: 'Gösterme ya da ipucuyla' },
  { value: 'not_done', title: 'Yapamadı', sub: 'Bugün olmadı' },
  { value: 'note', title: 'Kendi cümlelerimle anlatayım', sub: 'Sesle ya da yazarak' },
];

const NOTE_MAX = 1000;

export default function OutcomePage() {
  const navigate = useNavigate();
  const { flow, update } = useFlow();
  const [choice, setChoice] = useState<Choice | null>(null);
  const [note, setNote] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [already, setAlready] = useState(false);
  const { busy, run } = useSubmit();
  const speech = useSpeechRecognition((text) =>
    setNote((cur) => {
      const joined = cur.trim() ? `${cur.trimEnd()} ${text}` : text;
      return joined.slice(0, NOTE_MAX);
    }),
  );

  const plan = flow.plan;
  if (!plan) return <Navigate to="/ebeveyn" replace />;
  // Sonuç kaydedildiyse geri gezinme yeni kayıt göndermez.
  if (flow.recorded[plan.id]) return <Navigate to="/ebeveyn/tamam" replace />;

  const canSubmit = choice !== null && (choice !== 'note' || note.trim().length > 0);

  const submit = () => {
    if (!canSubmit) return;
    if (speech.listening) speech.stop();
    setError(null);
    void run(async () => {
      try {
        const attempt = await api.recordAttempt(
          choice === 'note' ? { plan_id: plan.id, note: note.trim() } : { plan_id: plan.id, outcome: choice! },
        );
        update({ attempt, recorded: { ...flow.recorded, [plan.id]: attempt } });
        navigate('/ebeveyn/tamam', { replace: true });
      } catch (e) {
        if (e instanceof ApiError && e.code === 'ATTEMPT_ALREADY_RECORDED') {
          setAlready(true);
        } else if (e instanceof ApiError && (e.status === 401 || e.status === 403)) {
          /* olay köprüsü yönlendirir */
        } else {
          // Seçim ve yazı korunur; aynı istekle yeniden denemek güvenlidir.
          setError(e instanceof Error ? e.message : 'Kaydedilemedi. Yeniden deneyin.');
        }
      }
    });
  };

  if (already) {
    return (
      <main className="page">
        <h1>Nasıl geçti?</h1>
        <Notice tone="warn">Bu etkinlik için sonuç zaten kaydedildi.</Notice>
        <Button onClick={() => navigate('/ebeveyn', { replace: true })}>Ana sayfaya dön</Button>
      </main>
    );
  }

  return (
    <main className="page has-action-bar">
      <BackButton fallback="/ebeveyn/etkinlik" />
      <h1 id="outcome-title">Nasıl geçti?</h1>
      <p className="subtitle">
        {planTitle(plan)} · {plan.duration_min} dk
      </p>

      <div className="outcome-list" role="radiogroup" aria-labelledby="outcome-title">
        {OPTIONS.map((o) => (
          <label key={o.value} className={`outcome-card oc-${o.value}${choice === o.value ? ' selected' : ''}`}>
            <input
              type="radio"
              name="outcome"
              value={o.value}
              checked={choice === o.value}
              disabled={busy}
              onChange={() => setChoice(o.value)}
            />
            <span className="oc-text">
              <strong>{o.title}</strong>
              <span>{o.sub}</span>
            </span>
          </label>
        ))}
      </div>

      {choice === 'note' && (
        <section className="note-box" aria-label="Kendi cümlelerinizle">
          <label htmlFor="note" className="field-label">
            Nasıl geçtiğini anlatın
          </label>
          <div className="note-row">
            <textarea
              id="note"
              className="input textarea"
              rows={5}
              maxLength={NOTE_MAX}
              value={note}
              disabled={busy}
              onChange={(e) => setNote(e.target.value)}
              aria-describedby="note-help note-count"
            />
            {speech.supported && (
              <button
                type="button"
                className={`mic-btn${speech.listening ? ' listening' : ''}`}
                aria-pressed={speech.listening}
                aria-label={speech.listening ? 'Dinlemeyi durdur' : 'Sesle anlat'}
                disabled={busy}
                onClick={() => (speech.listening ? speech.stop() : speech.start())}
              >
                <svg width="30" height="30" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                  <rect x="9" y="3" width="6" height="11" rx="3" fill="currentColor" />
                  <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" />
                </svg>
              </button>
            )}
          </div>
          {speech.listening && (
            <p className="listening-text" role="status">
              Dinliyorum…
            </p>
          )}
          {!speech.supported && <p className="muted small">Klavyenizdeki mikrofonla da yazdırabilirsiniz.</p>}
          {speech.error && <ErrorText>{speech.error}</ErrorText>}
          <div className="note-meta">
            <span id="note-help">Çocuğunuzun adını yazmanıza gerek yok</span>
            <span id="note-count" aria-live="polite">
              {note.length}/{NOTE_MAX}
            </span>
          </div>
        </section>
      )}

      <ErrorText>{error}</ErrorText>

      <div className="action-bar">
        <Button
          className="grow"
          disabled={!canSubmit}
          busy={busy}
          busyLabel={choice === 'note' ? 'Notunuz inceleniyor' : 'Kaydediliyor…'}
          onClick={submit}
        >
          {choice === 'note' ? 'Öğretmene gönder' : 'Kaydet'}
        </Button>
      </div>
    </main>
  );
}
