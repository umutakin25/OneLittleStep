import { useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { Role } from '../api/types';
import { Brand } from '../components/Brand';
import { Button, ErrorText, Notice } from '../components/ui';
import { useSubmit } from '../lib/hooks';
import { useFlow } from '../state/flow';
import { useSession } from '../state/session';

export default function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const expired = (location.state as { expired?: boolean } | null)?.expired;
  const session = useSession();
  const { clearAll } = useFlow();
  const [role, setRole] = useState<Role>('parent');
  const [code, setCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const { busy, run } = useSubmit();

  const switchRole = (r: Role) => {
    setRole(r);
    setCode('');
    setError(null);
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const value = code.trim();
    if (role === 'parent' && !/^\d{6}$/.test(value)) {
      setError('6 haneli giriş kodunuzu girin.');
      return;
    }
    if (!value) {
      setError('Erişim kodunu girin.');
      return;
    }
    setError(null);
    void run(async () => {
      try {
        const res = await api.login(role, value);
        clearAll();
        session.signIn(res.role);
        navigate(res.role === 'teacher' ? '/ogretmen' : '/ebeveyn', { replace: true });
      } catch (err) {
        if (err instanceof ApiError && (err.code === 'INVALID_ACCESS_CODE' || err.status === 401)) {
          setError(role === 'parent' ? 'Giriş kodu hatalı.' : 'Erişim kodu hatalı.');
        } else if (err instanceof ApiError && err.status === 429) {
          setError('Çok fazla deneme yapıldı. Biraz bekleyip yeniden deneyin.');
        } else {
          setError(err instanceof Error ? err.message : 'Giriş yapılamadı.');
        }
      }
    });
  };

  const fieldId = role === 'parent' ? 'parent-code' : 'teacher-code';
  const errId = `${fieldId}-error`;

  return (
    <main className="page auth-page">
      <header className="auth-header">
        <Brand size={56} />
      </header>

      {expired && <Notice tone="warn">Oturum süresi doldu. Lütfen yeniden giriş yapın.</Notice>}

      <div className="segmented" role="tablist" aria-label="Giriş türü">
        <button
          type="button"
          role="tab"
          aria-selected={role === 'parent'}
          className={role === 'parent' ? 'active' : ''}
          onClick={() => switchRole('parent')}
        >
          Veli
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={role === 'teacher'}
          className={role === 'teacher' ? 'active' : ''}
          onClick={() => switchRole('teacher')}
        >
          Öğretmen
        </button>
      </div>

      {role === 'parent' && (
        <div className="card card-soft info-card">
          <p>Öğretmeninizin verdiği QR kodu okutun ya da gönderdiği bağlantıya dokunun, kayıt kendiliğinden açılır.</p>
        </div>
      )}

      <form className="form" onSubmit={submit} noValidate>
        <label htmlFor={fieldId} className="field-label">
          {role === 'parent' ? 'Giriş kodum var' : 'Erişim kodu'}
        </label>
        {role === 'parent' ? (
          <input
            id={fieldId}
            className="input input-code"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="\d{6}"
            maxLength={6}
            placeholder="6 haneli kod"
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
            aria-invalid={!!error}
            aria-describedby={error ? errId : undefined}
          />
        ) : (
          <input
            id={fieldId}
            className="input"
            type="password"
            autoComplete="current-password"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            aria-invalid={!!error}
            aria-describedby={error ? errId : undefined}
          />
        )}
        <ErrorText id={errId}>{error}</ErrorText>
        <Button type="submit" busy={busy} busyLabel="Giriş yapılıyor…">
          Giriş yap
        </Button>
      </form>

      {role === 'parent' && (
        <p className="center">
          <Link to="/kayit" className="text-link">
            Davet kodunu elle gir
          </Link>
        </p>
      )}
    </main>
  );
}
