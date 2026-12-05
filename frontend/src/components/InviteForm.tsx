import { useState, type FormEvent } from 'react';
import { ApiError } from '../api/client';
import type { Invite } from '../api/types';
import { APP_DISPLAY_NAME } from '../config';
import { inviteErrorMessage, isEmail } from '../lib/auth';
import { useSubmit } from '../lib/hooks';
import { shareLink, SHARE_MESSAGE } from '../lib/share';
import { Button, ErrorText } from './ui';

/**
 * "… davet et": e-posta alanı → davet. Başarıda "Davet maili gönderildi" ve
 * yanıttaki bağlantı için "Bağlantıyı paylaş" (Web Share API, yoksa panoya kopyala).
 */
export function InviteForm({
  id,
  label,
  shareText,
  send,
  onSent,
}: {
  id: string;
  label: string;
  shareText: string;
  send: (email: string) => Promise<Invite>;
  onSent: () => void;
}) {
  const [email, setEmail] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [link, setLink] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const { busy, run } = useSubmit();

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!isEmail(email)) {
      setError('Geçerli bir e-posta adresi girin.');
      return;
    }
    setError(null);
    setStatus(null);
    setLink(null);
    void run(async () => {
      try {
        const inv = await send(email.trim());
        setEmail('');
        setLink(inv.link);
        onSent();
      } catch (err) {
        if (!(err instanceof ApiError && (err.status === 401 || err.status === 403))) setError(inviteErrorMessage(err));
      }
    });
  };

  const share = async () => {
    if (!link) return;
    const r = await shareLink({ title: APP_DISPLAY_NAME, text: shareText, url: link });
    setStatus(SHARE_MESSAGE[r] || null);
  };

  return (
    <form className="invite-form" onSubmit={submit} noValidate>
      <label htmlFor={id} className="field-label">
        {label}
      </label>
      <div className="inline-form">
        <input
          id={id}
          className="input"
          type="email"
          autoComplete="off"
          inputMode="email"
          placeholder="E-posta adresi"
          value={email}
          disabled={busy}
          onChange={(e) => setEmail(e.target.value)}
          aria-invalid={!!error}
          aria-describedby={error ? `${id}-error` : undefined}
        />
        <Button type="submit" className="btn-small" busy={busy} busyLabel="Gönderiliyor…">
          Davet et
        </Button>
      </div>
      <ErrorText id={`${id}-error`}>{error}</ErrorText>
      {link && (
        <div className="invite-sent" role="status">
          <p>Davet maili gönderildi.</p>
          <Button variant="secondary" className="btn-small" onClick={() => void share()}>
            Bağlantıyı paylaş
          </Button>
          <p className="url-line">{link}</p>
        </div>
      )}
      <p className="status-line" role="status" aria-live="polite">
        {status}
      </p>
    </form>
  );
}
