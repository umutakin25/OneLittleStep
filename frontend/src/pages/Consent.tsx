import { startTransition, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { Role } from '../api/types';
import { Brand } from '../components/Brand';
import { KvkkLink } from '../components/KvkkLink';
import { Markdown } from '../components/Markdown';
import { Button, ErrorText, LinkButton, Loading, Notice } from '../components/ui';
import { useSubmit } from '../lib/hooks';
import {
  afterConsentPath,
  canSubmitConsent,
  CONSENT_SUBMIT_LABEL,
  consentBody,
  consentBoxes,
  consentErrorView,
  type ConsentChecks,
} from '../lib/kvkk';
import { useKvkk } from '../lib/useKvkk';
import { useFlow } from '../state/flow';
import { useSession } from '../state/session';

/** /onay: KVKK aydınlatma metni ve role göre onay kutuları. */
export default function ConsentPage() {
  const navigate = useNavigate();
  const session = useSession();
  const { clearAll } = useFlow();
  const { text, error: textError, reload } = useKvkk();
  const [role, setRole] = useState<Role | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [checked, setChecked] = useState<ConsentChecks>({});
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const submit = useSubmit();
  const logout = useSubmit();

  const goHome = async (r: Role) => {
    let completed = true;
    if (r === 'parent') {
      try {
        completed = (await api.parentHome()).onboarding_completed;
      } catch {
        /* korumalı sayfa yeniden denetler */
      }
    }
    navigate(afterConsentPath(r, completed), { replace: true });
  };

  // Oturum ve onay durumu: oturum yoksa girişe, onay zaten verilmişse ana sayfaya.
  useEffect(() => {
    let alive = true;
    setLoadError(null);
    api
      .getConsent()
      .then((c) => {
        if (!alive) return;
        if (!c.required) {
          session.setConsentRequired(false);
          void goHome(c.role);
          return;
        }
        session.setConsentRequired(true);
        setRole(c.role);
      })
      .catch((e: unknown) => {
        if (!alive) return;
        if (e instanceof ApiError && e.status === 401) {
          session.clear();
          clearAll();
          navigate('/giris', { replace: true });
        } else setLoadError(e instanceof Error ? e.message : 'Bir sorun oluştu.');
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt]);

  const boxes = useMemo(() => (role && text ? consentBoxes(role, text) : []), [role, text]);

  // Metin sürümü değişince işaretler sıfırlanır: yeni metin yeniden onaylanmalı.
  useEffect(() => {
    setChecked({});
  }, [text?.version]);

  const onSubmit = () => {
    if (!role || !text || !canSubmitConsent(boxes, checked, submit.busy)) return;
    setError(null);
    setNotice(null);
    void submit.run(async () => {
      try {
        await api.postConsent(consentBody(text.version, boxes, checked));
        session.setConsentRequired(false);
        await goHome(role);
      } catch (e) {
        const view = consentErrorView(e);
        if (view.kind === 'version-mismatch') {
          setNotice(view.message);
          setChecked({});
          reload(true);
        } else if (!(e instanceof ApiError && e.status === 401)) {
          setError(view.message);
        }
      }
    });
  };

  const signOut = () =>
    void logout.run(async () => {
      try {
        await api.logout();
      } catch {
        /* oturum zaten kapanmış olabilir */
      }
      startTransition(() => {
        session.clear();
        clearAll();
        navigate('/giris', { replace: true });
      });
    });

  const failure = loadError ?? textError;
  if (failure)
    return (
      <main className="page center-page">
        <p role="alert">{failure}</p>
        <Button
          onClick={() => {
            if (loadError) setAttempt((n) => n + 1);
            if (textError) reload();
          }}
        >
          Yeniden dene
        </Button>
      </main>
    );

  if (!role || !text)
    return (
      <main className="page center-page">
        <Loading />
      </main>
    );

  const ready = canSubmitConsent(boxes, checked, submit.busy);

  return (
    <main className="page consent-page">
      <header className="auth-header">
        <Brand size={40} />
      </header>
      <h1>Kişisel verileriniz</h1>
      <p className="muted">Devam etmeden önce lütfen aydınlatma metnini okuyun.</p>

      {notice && <Notice tone="warn">{notice}</Notice>}

      <section className="kvkk-box" tabIndex={0} aria-label="KVKK Aydınlatma Metni">
        <Markdown source={text.aydinlatma_md} baseLevel={2} />
      </section>

      <div className="consent-checks">
        {boxes.map((b) => (
          <label key={b.key} className="check-row">
            <input
              type="checkbox"
              name={b.key}
              checked={checked[b.key] === true}
              disabled={submit.busy}
              onChange={(e) => setChecked((c) => ({ ...c, [b.key]: e.target.checked }))}
            />
            <span>{b.label}</span>
          </label>
        ))}
      </div>

      <ErrorText>{error}</ErrorText>
      <Button onClick={onSubmit} disabled={!ready} busy={submit.busy} busyLabel="Kaydediliyor…">
        {CONSENT_SUBMIT_LABEL}
      </Button>

      <p className="center">
        <LinkButton onClick={signOut} disabled={logout.busy || submit.busy}>
          Çıkış yap
        </LinkButton>
      </p>

      <KvkkLink />
    </main>
  );
}
