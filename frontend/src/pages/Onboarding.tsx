import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { OnboardingAnswers, OnboardingState } from '../api/types';
import { Illustration, areaKind } from '../components/Illustration';
import { Button, ErrorText, Loading } from '../components/ui';
import { useSubmit } from '../lib/hooks';

const DRAFT_KEY = 'ols_onb';

interface Draft {
  consented: boolean;
  answers: Record<string, string>;
}

function readDraft(): Draft | null {
  try {
    const raw = sessionStorage.getItem(DRAFT_KEY);
    return raw ? (JSON.parse(raw) as Draft) : null;
  } catch {
    return null;
  }
}
function writeDraft(d: Draft) {
  try {
    sessionStorage.setItem(DRAFT_KEY, JSON.stringify(d));
  } catch {
    /* yok say */
  }
}

/** GET yanıtındaki cevaplar sözlük ya da liste olabilir. */
function normalizeAnswers(a: OnboardingAnswers): Record<string, string> {
  if (!a) return {};
  if (Array.isArray(a)) return Object.fromEntries(a.map((x) => [x.question_id, x.value]));
  return { ...a };
}

export default function OnboardingPage() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [data, setData] = useState<OnboardingState | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft>(() => readDraft() ?? { consented: false, answers: {} });
  const [submitError, setSubmitError] = useState<string | null>(null);
  const { busy, run } = useSubmit();

  useEffect(() => {
    let alive = true;
    api
      .getOnboarding()
      .then((d) => {
        if (!alive) return;
        setData(d);
        // Güncellemede cevaplar dolu gelir; taslak varsa o önceliklidir.
        setDraft((cur) => {
          const prev = normalizeAnswers(d.answers);
          const next = { consented: cur.consented || d.completed, answers: { ...prev, ...cur.answers } };
          writeDraft(next);
          return next;
        });
      })
      .catch((e) => alive && !(e instanceof ApiError && e.status === 401) && setLoadError(e.message));
    return () => {
      alive = false;
    };
  }, []);

  const save = (d: Draft) => {
    setDraft(d);
    writeDraft(d);
  };

  if (loadError)
    return (
      <main className="page center-page">
        <ErrorText>{loadError}</ErrorText>
        <Button onClick={() => window.location.reload()}>Yeniden dene</Button>
      </main>
    );
  if (!data)
    return (
      <main className="page center-page">
        <Loading />
      </main>
    );

  const questions = data.questions;
  const total = questions.length;
  let step = Number(params.get('adim') ?? '0');
  if (!Number.isInteger(step) || step < 0 || step > total) step = 0;
  if (step > 0 && !draft.consented) step = 0;

  const go = (n: number) => setParams(n === 0 ? {} : { adim: String(n) });

  if (busy) {
    return (
      <main className="page center-page onboarding">
        <Illustration kind="notes" />
        <h1 className="center">Hazırlanıyor</h1>
        <Loading label="Cevaplarınız kaydediliyor…" />
      </main>
    );
  }

  // ---------------------------------------------------- onay ekranı
  if (step === 0) {
    return (
      <main className="page onboarding">
        <div className="onboarding-hero">
          <Illustration kind="hello" size={170} />
          <h1 className="center">Biraz tanışalım</h1>
          <p className="center muted">{total} kısa soru</p>
        </div>
        <div className="card card-soft">
          <p>{data.consent_text}</p>
        </div>
        <label className="check-row">
          <input
            type="checkbox"
            checked={draft.consented}
            onChange={(e) => save({ ...draft, consented: e.target.checked })}
          />
          <span>Okudum, onaylıyorum.</span>
        </label>
        <Button disabled={!draft.consented} onClick={() => go(1)}>
          Başlayalım
        </Button>
      </main>
    );
  }

  // ---------------------------------------------------- soru ekranları
  const q = questions[step - 1];
  const value = draft.answers[q.id];
  const isLast = step === total;
  const options = [...q.options].sort((a, b) => Number(a.value === 'unknown') - Number(b.value === 'unknown'));
  const qId = `q-${q.id}`;

  const next = () => {
    if (!value) return;
    if (!isLast) {
      go(step + 1);
      return;
    }
    setSubmitError(null);
    void run(async () => {
      try {
        const answers = questions.map((qq) => ({ question_id: qq.id, value: draft.answers[qq.id] }));
        const missing = answers.findIndex((a) => !a.value);
        if (missing >= 0) {
          go(missing + 1);
          return;
        }
        const res = await api.postOnboarding(answers);
        try {
          sessionStorage.setItem('ols_profile', JSON.stringify(res.profile));
          sessionStorage.removeItem(DRAFT_KEY);
        } catch {
          /* yok say */
        }
        navigate('/tanisma/ozet', { replace: true, state: { profile: res.profile } });
      } catch (e) {
        setSubmitError(e instanceof Error ? e.message : 'Kaydedilemedi, yeniden deneyin.');
      }
    });
  };

  return (
    <main className="page onboarding">
      <div className="onboarding-top">
        <button type="button" className="icon-btn" onClick={() => go(step - 1)} aria-label="Önceki adım">
          <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M15 5l-7 7 7 7" stroke="currentColor" strokeWidth="2.4" fill="none" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
        <div
          className="progress"
          role="progressbar"
          aria-label="Soru ilerlemesi"
          aria-valuemin={1}
          aria-valuemax={total}
          aria-valuenow={step}
          aria-valuetext={`${total} sorudan ${step}.`}
        >
          <div className="progress-fill" style={{ width: `${(step / total) * 100}%` }} />
        </div>
        <span className="progress-text">
          {step}/{total}
        </span>
      </div>

      <p className="area-label">{q.area.toLocaleUpperCase('tr-TR')}</p>
      <Illustration kind={areaKind(q.area)} size={140} />
      <h1 className="question-text center" id={qId}>
        {q.text}
      </h1>

      <div className="option-list" role="radiogroup" aria-labelledby={qId}>
        {options.map((o) => (
          <label key={o.value} className={`option-row${value === o.value ? ' selected' : ''}`}>
            <input
              type="radio"
              name={q.id}
              value={o.value}
              checked={value === o.value}
              onChange={() => save({ ...draft, answers: { ...draft.answers, [q.id]: o.value } })}
            />
            <span>{o.label}</span>
          </label>
        ))}
      </div>

      <ErrorText>{submitError}</ErrorText>
      <Button disabled={!value} onClick={next}>
        Devam et
      </Button>
    </main>
  );
}
