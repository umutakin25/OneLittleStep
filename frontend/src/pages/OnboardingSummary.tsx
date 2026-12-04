import { useEffect, useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { api } from '../api/endpoints';
import type { Goal, Profile, Question } from '../api/types';
import { Illustration } from '../components/Illustration';
import { Button, Loading, Pill } from '../components/ui';

function storedProfile(): Profile | null {
  try {
    const raw = sessionStorage.getItem('ols_profile');
    return raw ? (JSON.parse(raw) as Profile) : null;
  } catch {
    return null;
  }
}

/**
 * Özet satırları soru sırasıyla, "Bilmiyorum" olmayan her cevap için birer satır üretilir.
 * Sayı tutarsa satırlar alan etiketleriyle eşlenir; tutmazsa etiketsiz gösterilir.
 */
export function summaryWithAreas(profile: Profile, questions: Question[]): { area: string | null; text: string }[] {
  const areas = questions.filter((q) => profile.answers[q.id] && profile.answers[q.id] !== 'unknown').map((q) => q.area);
  const matched = areas.length === profile.summary.length;
  return profile.summary.map((text, i) => ({ area: matched ? areas[i] : null, text }));
}

export default function OnboardingSummaryPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const profile = (location.state as { profile?: Profile } | null)?.profile ?? storedProfile();
  const [goals, setGoals] = useState<Goal[] | null>(null);
  const [questions, setQuestions] = useState<Question[]>([]);

  useEffect(() => {
    if (!profile) return;
    let alive = true;
    Promise.all([api.parentHome(), api.getOnboarding()])
      .then(([home, onb]) => {
        if (!alive) return;
        setGoals(home.goals);
        setQuestions(onb.questions);
      })
      .catch(() => alive && setGoals([]));
    return () => {
      alive = false;
    };
  }, [profile]);

  if (!profile) return <Navigate to="/ebeveyn" replace />;
  if (!goals)
    return (
      <main className="page center-page">
        <Loading />
      </main>
    );

  const lines = summaryWithAreas(profile, questions);
  const suggested = goals.filter((g) => g.suggested);

  const finish = () => {
    try {
      sessionStorage.removeItem('ols_profile');
    } catch {
      /* yok say */
    }
    navigate('/ebeveyn', { replace: true });
  };

  return (
    <main className="page onboarding">
      <Illustration kind="notes" size={120} />
      <h1 className="center">Başlangıç notları</h1>

      <section className="card" aria-label="Başlangıç notları">
        {lines.length === 0 ? (
          <p className="muted">Not oluşturacak cevap yok.</p>
        ) : (
          <ul className="summary-list">
            {lines.map((l, i) => (
              <li key={i}>
                {l.area && <span className="area-tag">{l.area}</span>}
                <span>{l.text}</span>
              </li>
            ))}
          </ul>
        )}

        {suggested.length > 0 && (
          <div className="suggested">
            <h2 className="mini-heading">Önerilen çalışma alanları</h2>
            <ul className="pill-row">
              {suggested.map((g) => (
                <li key={g.id}>
                  <Pill>{g.title}</Pill>
                </li>
              ))}
            </ul>
            <p className="muted small">Etkinlik seçerken bunlara öncelik veririz.</p>
          </div>
        )}
      </section>

      <p className="info-line">Bu bir değerlendirme değildir. Etkinlikleri ayarlamamıza yardım eder.</p>
      <Button onClick={finish}>Ana sayfaya geç</Button>
    </main>
  );
}
