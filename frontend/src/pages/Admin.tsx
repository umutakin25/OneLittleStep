import { startTransition, useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { AdminTeachers, Invite, Teacher } from '../api/types';
import { LogoMark } from '../components/Brand';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { InviteForm } from '../components/InviteForm';
import { Button, ErrorText, LinkButton, Loading } from '../components/ui';
import { APP_DISPLAY_NAME } from '../config';
import { deactivateMessage } from '../lib/auth';
import { useSubmit } from '../lib/hooks';
import { formatDateTime, formatDay } from '../lib/labels';
import { useFlow } from '../state/flow';
import { useSession } from '../state/session';

const ignorable = (e: unknown) => e instanceof ApiError && (e.status === 401 || e.status === 403);

// 14 · Öğretmenler (yönetici). Öğrenci verisi bu sayfada gösterilmez.
export default function AdminPage() {
  const navigate = useNavigate();
  const session = useSession();
  const { clearAll } = useFlow();
  const [data, setData] = useState<AdminTeachers | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [closing, setClosing] = useState<Teacher | null>(null);
  const [closeError, setCloseError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);
  const logout = useSubmit();
  const deactivate = useSubmit();
  const revoke = useSubmit();

  const load = useCallback(() => {
    api
      .adminTeachers()
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e) => !ignorable(e) && setError(e instanceof Error ? e.message : 'Yüklenemedi.'));
  }, []);

  // Sayfaya dönüldüğünde ve pencere odaklandığında liste güncellenir.
  useEffect(() => {
    load();
    const onFocus = () => load();
    const onVisible = () => document.visibilityState === 'visible' && load();
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      window.removeEventListener('focus', onFocus);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [load]);

  const signOut = () =>
    void logout.run(async () => {
      try {
        await api.logout();
      } catch {
        /* yine de yerel durumu temizle */
      }
      startTransition(() => {
        session.clear();
        clearAll();
        navigate('/giris', { replace: true });
      });
    });

  const confirmDeactivate = () => {
    if (!closing) return;
    setCloseError(null);
    void deactivate.run(async () => {
      try {
        await api.adminDeactivateTeacher(closing.id);
        setClosing(null);
        load();
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) {
          setClosing(null);
          load();
        } else if (!ignorable(e)) setCloseError(e instanceof Error ? e.message : 'Erişim kapatılamadı.');
      }
    });
  };

  const cancelInvite = (inv: Invite) => {
    setRowError(null);
    void revoke.run(async () => {
      try {
        await api.adminRevokeInvite(inv.id);
        load();
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) load();
        else if (!ignorable(e)) setRowError(e instanceof Error ? e.message : 'İptal edilemedi.');
      }
    });
  };

  return (
    <div className="teacher">
      <header className="teacher-bar">
        <div className="teacher-bar-inner">
          <LogoMark size={36} />
          <div className="grow">
            <p className="teacher-name">Yönetim</p>
          </div>
          <LinkButton onClick={signOut} disabled={logout.busy}>
            {logout.busy ? 'Çıkış yapılıyor…' : 'Çıkış'}
          </LinkButton>
        </div>
      </header>
      <main className="page page-wide admin-page">
        <h1>{data?.center_name ?? 'Öğretmenler'}</h1>
        {error && (
          <>
            <ErrorText>{error}</ErrorText>
            <Button onClick={load}>Yeniden dene</Button>
          </>
        )}
        {!data && !error && <Loading />}
        {data && (
          <>
            <section className="sub-card" aria-labelledby="teachers-title">
              <h2 id="teachers-title" className="mini-heading">
                Öğretmenler
              </h2>
              {data.teachers.length === 0 ? (
                <p className="muted">Henüz öğretmen yok</p>
              ) : (
                <ul className="people-list" aria-label="Öğretmenler">
                  {data.teachers.map((t) => (
                    <li key={t.id} className="person-row">
                      <div className="person-main">
                        <strong>{t.name}</strong>
                        <span className="muted small">{t.email}</span>
                        <span className="person-meta muted small">
                          <span>Öğrenci: {t.student_count}</span>
                          <span>Son giriş: {t.last_login_at ? formatDateTime(t.last_login_at) : 'Henüz yok'}</span>
                        </span>
                      </div>
                      <LinkButton
                        onClick={() => {
                          setCloseError(null);
                          setClosing(t);
                        }}
                        aria-label={`${t.name} için erişimi kapat`}
                      >
                        Erişimi kapat
                      </LinkButton>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="sub-card" aria-labelledby="invite-title">
              <h2 id="invite-title" className="mini-heading">
                Öğretmen davet et
              </h2>
              <InviteForm
                id="teacher-invite"
                label="Öğretmenin e-posta adresi"
                shareText={`${data.center_name} · ${APP_DISPLAY_NAME} öğretmen daveti:`}
                send={api.adminInvite}
                onSent={load}
              />
            </section>

            <section className="sub-card" aria-labelledby="pending-title">
              <h2 id="pending-title" className="mini-heading">
                Bekleyen davetler
              </h2>
              {data.invites.length === 0 ? (
                <p className="muted">Bekleyen davet yok</p>
              ) : (
                <ul className="people-list" aria-label="Bekleyen davetler">
                  {data.invites.map((inv) => (
                    <li key={inv.id} className="person-row">
                      <div className="person-main">
                        <span>{inv.email}</span>
                        <span className="muted small">Son geçerlilik: {formatDay(inv.expires_at)}</span>
                      </div>
                      <LinkButton
                        onClick={() => cancelInvite(inv)}
                        disabled={revoke.busy}
                        aria-label={`${inv.email} davetini iptal et`}
                      >
                        İptal
                      </LinkButton>
                    </li>
                  ))}
                </ul>
              )}
              <ErrorText>{rowError}</ErrorText>
            </section>
          </>
        )}
      </main>
      {closing && (
        <ConfirmDialog
          title="Erişimi kapat"
          message={deactivateMessage(closing.name)}
          confirmLabel="Erişimi kapat"
          busy={deactivate.busy}
          error={closeError}
          onConfirm={confirmDeactivate}
          onClose={() => !deactivate.busy && setClosing(null)}
        />
      )}
    </div>
  );
}
