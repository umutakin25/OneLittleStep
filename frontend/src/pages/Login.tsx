import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { api } from '../api/endpoints';
import type { AuthResult, DemoAccount } from '../api/types';
import { Brand } from '../components/Brand';
import { Button, ErrorText, LinkButton, Notice } from '../components/ui';
import { KvkkLink } from '../components/KvkkLink';
import { CODE_SENT_MESSAGE, isEmail, loginErrorMessage, RESEND_SECONDS } from '../lib/auth';
import { useSubmit } from '../lib/hooks';
import { CONSENT_PATH } from '../lib/kvkk';
import { useFlow } from '../state/flow';
import { homePath, pathAfterSignIn, useSession } from '../state/session';

const DEMO_ACCOUNTS: { account: DemoAccount; label: string }[] = [
  { account: 'admin', label: 'Yönetici' },
  { account: 'teacher', label: 'Öğretmen' },
  { account: 'parent', label: 'Veli' },
];

/** Saniye sayacı: 0'a inince durur. */
function useCountdown() {
  const [left, setLeft] = useState(0);
  useEffect(() => {
    if (left <= 0) return;
    const t = setTimeout(() => setLeft((n) => n - 1), 1000);
    return () => clearTimeout(t);
  }, [left]);
  return [left, setLeft] as const;
}

export default function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const expired = (location.state as { expired?: boolean } | null)?.expired;
  const session = useSession();
  const { clearAll } = useFlow();

  const [step, setStep] = useState<'email' | 'code'>('email');
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [resendInfo, setResendInfo] = useState<string | null>(null);
  const [demoMode, setDemoMode] = useState(false);
  const [left, setLeft] = useCountdown();
  const send = useSubmit();
  const verify = useSubmit();
  const demo = useSubmit();
  const codeRef = useRef<HTMLInputElement>(null);
  const emailRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let alive = true;
    api
      .health()
      .then((h) => alive && setDemoMode(h.demo_mode === true))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (step === 'code') codeRef.current?.focus();
    else emailRef.current?.focus();
  }, [step]);

  // Oturum zaten açıksa rolün ana sayfasına git.
  if (session.ready && session.serverRole)
    return <Navigate to={session.consentRequired ? CONSENT_PATH : homePath(session.serverRole)} replace />;

  // Onay durumu oturum bilgisi yazılmadan önce öğrenilir; yoksa bu sayfa ana sayfaya yönlenir.
  const done = async (res: AuthResult) => {
    const next = await pathAfterSignIn(homePath(res.role));
    clearAll();
    session.signIn(res.role);
    session.setConsentRequired(next.consentRequired);
    navigate(next.path, { replace: true });
  };

  const requestCode = (resend: boolean) =>
    send.run(async () => {
      setError(null);
      setResendInfo(null);
      try {
        await api.requestCode(email.trim());
        setStep('code');
        setLeft(RESEND_SECONDS);
        if (resend) setResendInfo('Yeni kod gönderildi.');
      } catch (err) {
        setError(loginErrorMessage(err));
      }
    });

  const submitEmail = (e: FormEvent) => {
    e.preventDefault();
    if (!isEmail(email)) {
      setError('Geçerli bir e-posta adresi girin.');
      return;
    }
    void requestCode(false);
  };

  const submitCode = (e: FormEvent) => {
    e.preventDefault();
    if (!/^\d{6}$/.test(code)) {
      setError('6 haneli kodu girin.');
      return;
    }
    setError(null);
    void verify.run(async () => {
      try {
        await done(await api.verifyCode(email.trim(), code));
      } catch (err) {
        setError(loginErrorMessage(err));
      }
    });
  };

  const changeEmail = () => {
    setStep('email');
    setCode('');
    setError(null);
    setResendInfo(null);
  };

  const demoLogin = (account: DemoAccount) =>
    void demo.run(async () => {
      setError(null);
      try {
        await done(await api.demoLogin(account));
      } catch (err) {
        setError(loginErrorMessage(err));
      }
    });

  return (
    <main className="page auth-page">
      <header className="auth-header">
        <Brand size={56} />
      </header>

      {expired && <Notice tone="warn">Oturum süresi doldu. Lütfen yeniden giriş yapın.</Notice>}

      {step === 'email' ? (
        <form className="form" onSubmit={submitEmail} noValidate>
          <label htmlFor="login-email" className="field-label">
            E-posta adresiniz
          </label>
          <input
            ref={emailRef}
            id="login-email"
            className="input"
            type="email"
            autoComplete="email"
            inputMode="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            aria-invalid={!!error}
            aria-describedby={error ? 'login-error' : undefined}
          />
          <ErrorText id="login-error">{error}</ErrorText>
          <Button type="submit" busy={send.busy} busyLabel="Gönderiliyor…">
            Kod gönder
          </Button>
        </form>
      ) : (
        <form className="form" onSubmit={submitCode} noValidate>
          <p className="muted" role="status">
            {CODE_SENT_MESSAGE}
          </p>
          <p className="small">
            <strong>{email.trim()}</strong>
          </p>
          <label htmlFor="login-code" className="field-label">
            6 haneli kod
          </label>
          <input
            ref={codeRef}
            id="login-code"
            className="input input-code"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="\d{6}"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
            aria-invalid={!!error}
            aria-describedby={error ? 'login-error' : undefined}
          />
          <ErrorText id="login-error">{error}</ErrorText>
          <Button type="submit" busy={verify.busy} busyLabel="Giriş yapılıyor…">
            Giriş yap
          </Button>
          <div className="auth-links">
            <LinkButton onClick={() => void requestCode(true)} disabled={left > 0 || send.busy}>
              {left > 0 ? `Kodu tekrar gönder (${left} sn)` : 'Kodu tekrar gönder'}
            </LinkButton>
            <LinkButton onClick={changeEmail}>E-postayı değiştir</LinkButton>
          </div>
          <p className="status-line" role="status" aria-live="polite">
            {resendInfo}
          </p>
        </form>
      )}

      <p className="muted small center">Hesabınız yoksa merkezinizden ya da öğretmeninizden davet isteyin.</p>

      {demoMode && (
        <section className="demo-accounts" aria-labelledby="demo-title">
          <h2 id="demo-title">Demo hesapları</h2>
          <div className="demo-links">
            {DEMO_ACCOUNTS.map((d) => (
              <LinkButton key={d.account} onClick={() => demoLogin(d.account)} disabled={demo.busy}>
                {d.label}
              </LinkButton>
            ))}
          </div>
        </section>
      )}

      <KvkkLink />
    </main>
  );
}
