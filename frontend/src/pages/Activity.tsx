import { useEffect, useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { Material, Plan } from '../api/types';
import { BackButton } from '../components/Nav';
import { Button, ErrorText, LinkButton, Loading, Notice, Pill } from '../components/ui';
import { approachLabel, canSwitchToCatalog, catalogSwitchPatch, planRequestBody, planTitle } from '../lib/activity';
import { useSpeechSynthesis, useSubmit } from '../lib/hooks';
import { SOURCE_TEXT, SUPPORT_LABEL } from '../lib/labels';
import { useFlow } from '../state/flow';

const MAX_MATERIALS = 3;

function MaterialChips({
  items,
  selected,
  locked,
  onToggle,
}: {
  items: Material[];
  selected: string[];
  locked: boolean;
  onToggle: (id: string) => void;
}) {
  const full = selected.length >= MAX_MATERIALS;
  return (
    <ul className="chip-list">
      {items.map((m, i) => {
        const on = selected.includes(m.id);
        return (
          <li key={m.id}>
            <button
              type="button"
              className={`chip chip-c${(i % 3) + 1}${on ? ' on' : ''}`}
              aria-pressed={on}
              disabled={locked || (!on && full)}
              onClick={() => onToggle(m.id)}
            >
              <span className="chip-mark" aria-hidden="true">
                {on ? '✓' : '+'}
              </span>
              {m.label}
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function PlanCard({ plan }: { plan: Plan }) {
  const approach = approachLabel(plan);
  return (
    <article className="plan-card" aria-labelledby="plan-title">
      <h2 id="plan-title">{planTitle(plan)}</h2>
      {approach && <p className="plan-approach">{approach}</p>}
      {plan.based_on_note && (
        <p className="plan-note-badge">
          <Pill tone="coral">Öğretmeninizin notuna göre</Pill>
        </p>
      )}
      <ul className="pill-row" aria-label="Etkinlik bilgileri">
        <li>
          <Pill>{plan.goal_title}</Pill>
        </li>
        <li>
          <Pill tone="gray">{plan.duration_min} dk</Pill>
        </li>
        <li>
          <Pill tone="gray">{SUPPORT_LABEL[plan.support_level] ?? plan.support_level}</Pill>
        </li>
        {plan.source === 'fallback' && (
          <li>
            <Pill tone="coral">Hazır etkinlik</Pill>
          </li>
        )}
      </ul>
      <ol className="steps">
        {plan.steps.map((s, i) => (
          <li key={i}>
            <span className={`step-num step-c${(i % 3) + 1}`} aria-hidden="true">
              {i + 1}
            </span>
            <span>{s}</span>
          </li>
        ))}
      </ol>
      <details className="why">
        <summary>Neden bu etkinlik?</summary>
        <ul>
          <li>{plan.goal_reason}</li>
          <li>{plan.reason}</li>
          <li className="muted">{SOURCE_TEXT[plan.source] ?? ''}</li>
        </ul>
      </details>
    </article>
  );
}

export default function ActivityPage() {
  const navigate = useNavigate();
  const { flow, update, setPhoto } = useFlow();
  const [catalog, setCatalog] = useState<Material[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [altMessage, setAltMessage] = useState<string | null>(null);
  const planSubmit = useSubmit();
  const altSubmit = useSubmit();
  const tts = useSpeechSynthesis();

  const manual = flow.manual;
  const analysis = flow.analysis;
  const valid = manual || analysis?.status === 'ready';

  useEffect(() => {
    if (!manual) return;
    let alive = true;
    api
      .materials()
      .then((m) => alive && setCatalog(m))
      .catch((e) => alive && !(e instanceof ApiError && (e.status === 401 || e.status === 403)) && setError(e.message));
    return () => {
      alive = false;
    };
  }, [manual]);

  // Bellekte geçerli bir akış yoksa (ör. sayfa yenilendi) ana sayfaya dön.
  if (!valid) return <Navigate to="/ebeveyn" replace />;

  const plan = flow.plan;
  const items = manual ? catalog : analysis!.candidates;
  const locked = !!plan || planSubmit.busy;

  const toggle = (id: string) => {
    const sel = flow.selected.includes(id) ? flow.selected.filter((x) => x !== id) : [...flow.selected, id].slice(0, MAX_MATERIALS);
    update({ selected: sel });
  };

  const handlePlanError = (e: unknown, isAlternative: boolean) => {
    if (!(e instanceof ApiError)) {
      setError('Etkinlik hazırlanamadı. Yeniden deneyin.');
      return;
    }
    if (e.code === 'STALE_ANALYSIS') {
      setPhoto(null);
      update({ notice: 'Fotoğrafın süresi doldu. Lütfen yeniden fotoğraf çekin.' });
      navigate('/ebeveyn/fotograf', { replace: true });
    } else if (e.code === 'NO_ELIGIBLE_METHOD') {
      if (isAlternative) setAltMessage('Bu malzemelerle başka uygun yöntem yok.');
      else setError('Bu malzemelerle uygun etkinlik bulamadık. Başka malzeme seçin ya da yeni fotoğraf çekin.');
    } else if (e.code === 'MODEL_UNAVAILABLE') {
      setError('Etkinlik şu anda hazırlanamadı. Biraz sonra yeniden deneyin.');
    } else if (e.status === 401 || e.status === 403) {
      /* olay köprüsü yönlendirir */
    } else {
      setError(e.message);
    }
  };

  const prepare = () => {
    setError(null);
    setAltMessage(null);
    void planSubmit.run(async () => {
      try {
        const p = await api.createPlan(planRequestBody(flow));
        update({ plan: p });
      } catch (e) {
        handlePlanError(e, false);
      }
    });
  };

  const alternative = () => {
    if (!plan) return;
    setError(null);
    setAltMessage(null);
    tts.cancel();
    void altSubmit.run(async () => {
      try {
        const p = await api.createPlan(planRequestBody(flow, plan.method_id));
        update({ plan: p });
      } catch (e) {
        handlePlanError(e, true);
      }
    });
  };

  // "Yanlış mı tanındı? Listeden seç": aynı ekranda katalogdan elle seçime geç.
  const switchToCatalog = () => {
    setError(null);
    setAltMessage(null);
    update(catalogSwitchPatch());
  };

  const changeMaterials = () => {
    tts.cancel();
    setAltMessage(null);
    update({ plan: null });
  };

  const title = manual && !plan ? 'Malzemeleri seç' : 'Bugünün etkinliği';
  const subtitle = plan ? `Çalışılan beceri: ${plan.goal_title}` : 'Malzemeleri onaylayın, uygun etkinliği seçelim';

  return (
    <main className={`page${plan ? ' has-action-bar' : ''}`}>
      <BackButton fallback="/ebeveyn" />
      <h1>{title}</h1>
      <p className="subtitle">{subtitle}</p>

      <section className="card" aria-labelledby="materials-title">
        <div className="materials-head">
          {!manual && flow.photo && <img className="thumb" src={flow.photo.url} alt="Fotoğrafın küçük önizlemesi" />}
          <div>
            <h2 id="materials-title" className="card-title">
              {manual ? 'Malzemeler' : 'Tanınan malzemeler'}
            </h2>
            {!plan && <p className="muted small">Dokunarak düzelt · en fazla {MAX_MATERIALS}</p>}
          </div>
        </div>
        {items === null ? (
          <Loading />
        ) : (
          <MaterialChips items={items} selected={flow.selected} locked={locked} onToggle={toggle} />
        )}
        {!manual && analysis!.excluded.length > 0 && (
          <ul className="excluded">
            {analysis!.excluded.map((h) => (
              <li key={h.id}>
                <s>{h.label}</s> güvenlik için etkinliğe alınmadı.
              </li>
            ))}
          </ul>
        )}
        {canSwitchToCatalog(flow) && (
          <p className="center">
            <LinkButton onClick={switchToCatalog} disabled={planSubmit.busy}>
              Yanlış mı tanındı? Listeden seç
            </LinkButton>
          </p>
        )}
        {plan && (
          <LinkButton onClick={changeMaterials} disabled={altSubmit.busy}>
            Malzemeleri değiştir
          </LinkButton>
        )}
      </section>

      {!plan && (
        <>
          <label className="check-row">
            <input type="checkbox" checked={flow.confirmed} onChange={(e) => update({ confirmed: e.target.checked })} disabled={planSubmit.busy} />
            <span>Malzemeler evde var, uygun boyutta ve etkinlik boyunca yanında olacağım.</span>
          </label>
          <ErrorText>{error}</ErrorText>
          <Button
            onClick={prepare}
            disabled={!flow.confirmed || flow.selected.length === 0}
            busy={planSubmit.busy}
            busyLabel="Etkinlik hazırlanıyor…"
          >
            Etkinliği hazırla
          </Button>
        </>
      )}

      {plan && (
        <>
          <div aria-live="polite">
            <PlanCard plan={plan} />
          </div>
          {altMessage && <Notice>{altMessage}</Notice>}
          <ErrorText>{error}</ErrorText>
          <p className="center">
            <LinkButton onClick={alternative} disabled={altSubmit.busy} aria-busy={altSubmit.busy || undefined}>
              {altSubmit.busy ? 'Başka yöntem aranıyor…' : 'Başka yöntem dene'}
            </LinkButton>
          </p>
          <div className="action-bar">
            {tts.supported && (
              <button
                type="button"
                className="speaker-btn"
                aria-label={tts.speaking ? 'Okumayı durdur' : 'Adımları sesli oku'}
                aria-pressed={tts.speaking}
                onClick={() => (tts.speaking ? tts.cancel() : tts.speak([planTitle(plan), ...plan.steps]))}
              >
                <svg width="26" height="26" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M4 9v6h4l5 4V5L8 9z" fill="currentColor" />
                  {tts.speaking ? <path d="M16 9l5 6M21 9l-5 6" /> : <path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12" />}
                </svg>
              </button>
            )}
            <Button
              className="grow"
              disabled={altSubmit.busy}
              onClick={() => {
                tts.cancel();
                navigate('/ebeveyn/sonuc');
              }}
            >
              Etkinliği bitirdik
            </Button>
          </div>
        </>
      )}
    </main>
  );
}
