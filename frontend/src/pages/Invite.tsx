import { useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { InviteInfo } from '../api/types';
import { Brand } from '../components/Brand';
import { Illustration } from '../components/Illustration';
import { Button, ErrorText, Loading } from '../components/ui';
import { INVITE_INVALID_MESSAGE, inviteErrorMessage, inviteTitle } from '../lib/auth';
import { useSubmit } from '../lib/hooks';
import { useFlow } from '../state/flow';
import { pathAfterSignIn, useSession } from '../state/session';

/** Kabul sonrası: veli ön tanımaya, öğretmen ve yönetici kendi sayfasına. */
const AFTER_ACCEPT = { parent: '/tanisma', teacher: '/ogretmen', admin: '/yonetim' } as const;

export default function InvitePage() {
  const { token = '' } = useParams();
  const navigate = useNavigate();
  const session = useSession();
  const { clearAll } = useFlow();
  const [info, setInfo] = useState<InviteInfo | null>(null);
  const [invalid, setInvalid] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [name, setName] = useState('');
  const [nameError, setNameError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const { busy, run } = useSubmit();

  useEffect(() => {
    let alive = true;
    setLoadError(null);
    api
      .getInvite(token)
      .then((i) => alive && setInfo(i))
      .catch((e: unknown) => {
        if (!alive) return;
        if (e instanceof ApiError && e.status === 404) setInvalid(true);
        else setLoadError(e instanceof Error ? e.message : 'Davet yüklenemedi.');
      });
    return () => {
      alive = false;
    };
  }, [token, attempt]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const n = name.trim();
    if (!n) {
      setNameError('Adınızı girin.');
      return;
    }
    setNameError(null);
    setFormError(null);
    void run(async () => {
      try {
        const res = await api.acceptInvite(token, n);
        const next = await pathAfterSignIn(AFTER_ACCEPT[res.role]);
        clearAll();
        session.signIn(res.role);
        session.setConsentRequired(next.consentRequired);
        navigate(next.path, { replace: true });
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) setInvalid(true);
        else if (err instanceof ApiError && err.status === 422) setNameError(err.message);
        else setFormError(inviteErrorMessage(err));
      }
    });
  };

  if (invalid) {
    return (
      <main className="page auth-page">
        <header className="auth-header">
          <Brand size={48} />
        </header>
        <h1 className="center">Davet geçersiz</h1>
        <p className="center" role="alert">
          {INVITE_INVALID_MESSAGE}
        </p>
        <p className="center">
          <Link to="/giris" className="text-link">
            Girişe dön
          </Link>
        </p>
      </main>
    );
  }

  if (loadError) {
    return (
      <main className="page center-page">
        <p role="alert">{loadError}</p>
        <Button onClick={() => setAttempt((n) => n + 1)}>Yeniden dene</Button>
      </main>
    );
  }

  if (!info) {
    return (
      <main className="page center-page">
        <Loading />
      </main>
    );
  }

  return (
    <main className="page auth-page">
      <header className="auth-header">
        <Brand size={48} />
      </header>
      <div className="center">
        <Illustration kind="done" size={110} />
      </div>
      <h1 className="center">{inviteTitle(info)}</h1>
      <form className="form" onSubmit={submit} noValidate>
        <label htmlFor="invite-email" className="field-label">
          E-posta
        </label>
        <input id="invite-email" className="input" type="email" value={info.email} readOnly aria-readonly="true" />

        <label htmlFor="invite-name" className="field-label">
          Adınız
        </label>
        <input
          id="invite-name"
          className="input"
          autoComplete="name"
          maxLength={80}
          value={name}
          onChange={(e) => setName(e.target.value)}
          aria-invalid={!!nameError}
          aria-describedby={nameError ? 'invite-name-error' : undefined}
        />
        <ErrorText id="invite-name-error">{nameError}</ErrorText>
        <ErrorText>{formError}</ErrorText>
        <Button type="submit" busy={busy} busyLabel="Kaydediliyor…">
          Daveti kabul et
        </Button>
      </form>
      <p className="muted small center">Sonraki girişlerde bu adrese gelen kodla girersiniz.</p>
    </main>
  );
}
