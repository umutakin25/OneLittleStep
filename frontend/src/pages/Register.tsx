import { useState, type FormEvent } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import { Brand } from '../components/Brand';
import { Illustration } from '../components/Illustration';
import { Button, ErrorText } from '../components/ui';
import { useSubmit } from '../lib/hooks';
import { useFlow } from '../state/flow';
import { useSession } from '../state/session';

export default function RegisterPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const session = useSession();
  const { clearAll } = useFlow();
  const [invite, setInvite] = useState(() => params.get('davet') ?? '');
  const [name, setName] = useState('');
  const [inviteError, setInviteError] = useState<string | null>(null);
  const [nameError, setNameError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [accessCode, setAccessCode] = useState<string | null>(null);
  const { busy, run } = useSubmit();

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setInviteError(invite.trim() ? null : 'Davet kodunu girin.');
    setNameError(name.trim() ? null : 'Adınızı girin.');
    setFormError(null);
    if (!invite.trim() || !name.trim()) return;
    void run(async () => {
      try {
        const res = await api.register(invite.trim(), name.trim());
        clearAll();
        session.signIn('parent');
        setAccessCode(res.access_code);
      } catch (err) {
        if (err instanceof ApiError && err.code === 'INVALID_INVITE_CODE') {
          setInviteError('Davet kodu geçersiz. Öğretmeninizden yeni bir bağlantı isteyin.');
        } else if (err instanceof ApiError && err.status === 422) {
          setNameError(err.message);
        } else if (err instanceof ApiError && err.status === 429) {
          setFormError('Çok fazla deneme yapıldı. Biraz bekleyip yeniden deneyin.');
        } else {
          setFormError(err instanceof Error ? err.message : 'Kayıt yapılamadı.');
        }
      }
    });
  };

  if (accessCode) {
    return (
      <main className="page auth-page">
        <Illustration kind="done" size={130} />
        <h1 className="center">Hoş geldiniz</h1>
        <div className="card card-soft">
          <p>
            Bu cihazda oturumunuz açık kalacak. Başka bir cihaz için yedek giriş kodunuz:{' '}
            <strong className="access-code" aria-label={`Yedek giriş kodu ${accessCode.split('').join(' ')}`}>
              {accessCode}
            </strong>
          </p>
          <p className="muted small">Bu kod yalnız bir kez gösterilir. Not almanızı öneririz.</p>
        </div>
        <Button onClick={() => navigate('/tanisma', { replace: true })}>Devam et</Button>
      </main>
    );
  }

  return (
    <main className="page auth-page">
      <header className="auth-header">
        <Brand size={48} />
      </header>
      <h1 className="center">Kaydolun</h1>
      <form className="form" onSubmit={submit} noValidate>
        <label htmlFor="invite" className="field-label">
          Davet kodu
        </label>
        <input
          id="invite"
          className="input"
          autoCapitalize="characters"
          autoComplete="off"
          value={invite}
          onChange={(e) => setInvite(e.target.value)}
          aria-invalid={!!inviteError}
          aria-describedby={inviteError ? 'invite-error' : undefined}
        />
        <ErrorText id="invite-error">{inviteError}</ErrorText>

        <label htmlFor="parent-name" className="field-label">
          Adınız
        </label>
        <input
          id="parent-name"
          className="input"
          autoComplete="name"
          maxLength={80}
          value={name}
          onChange={(e) => setName(e.target.value)}
          aria-invalid={!!nameError}
          aria-describedby={nameError ? 'name-error' : undefined}
        />
        <ErrorText id="name-error">{nameError}</ErrorText>
        <ErrorText>{formError}</ErrorText>

        <Button type="submit" busy={busy} busyLabel="Kaydediliyor…">
          Kaydol
        </Button>
      </form>
      <p className="center">
        <Link to="/giris" className="text-link">
          Giriş kodum var
        </Link>
      </p>
    </main>
  );
}
