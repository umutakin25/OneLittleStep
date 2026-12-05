import { startTransition } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/endpoints';
import { BottomNav } from '../components/Nav';
import { Button, ErrorText, LinkButton, Loading } from '../components/ui';
import { IS_MOCK } from '../config';
import { useInstall, useSubmit } from '../lib/hooks';
import { initial } from '../lib/labels';
import { useFlow } from '../state/flow';
import { PALETTES, usePalette, type PaletteId } from '../state/palette';
import { useSession } from '../state/session';
import { useParentHome } from './ParentHome';

function InstallSection() {
  const { canPrompt, standalone, ios, secure, install } = useInstall();
  if (standalone) return <p className="muted small">Uygulama ana ekranınızda.</p>;
  if (canPrompt) {
    return (
      <Button variant="secondary" onClick={() => void install()}>
        Ana ekrana ekle
      </Button>
    );
  }
  if (ios) return <p className="muted small">Ana ekrana eklemek için Safari'de Paylaş düğmesine, ardından "Ana Ekrana Ekle"ye dokunun.</p>;
  if (!secure) return <p className="muted small">Ana ekrana eklemek için uygulamayı güvenli (https) adresten açın.</p>;
  return <p className="muted small">Tarayıcı menüsünden "Ana ekrana ekle" ya da "Uygulamayı yükle"yi seçebilirsiniz.</p>;
}

export default function ProfilePage() {
  const navigate = useNavigate();
  const session = useSession();
  const { clearAll } = useFlow();
  const { home, error, reload } = useParentHome();
  const palette = usePalette(home?.age_band);
  const logout = useSubmit();

  const signOut = () =>
    void logout.run(async () => {
      try {
        await api.logout();
      } catch {
        /* oturum zaten kapanmış olabilir; yerel durumu yine temizle */
      }
      // Temizlik ve gezinme aynı geçişte: korumalı sayfa boş oturumla yeniden çizilip
      // gereksiz bir yetki isteği (401) göndermesin.
      startTransition(() => {
        session.clear();
        clearAll();
        navigate('/giris', { replace: true });
      });
    });

  const resetDemo = async () => {
    if (__API_MODE__ !== 'mock') return;
    const mod = await import('../mock/server');
    mod.resetMockDb();
    session.clear();
    clearAll();
    navigate('/giris', { replace: true });
  };

  return (
    <>
      <main className="page has-bottom-nav">
        <h1>Profil</h1>
        {error && (
          <>
            <ErrorText>{error}</ErrorText>
            <Button onClick={reload}>Yeniden dene</Button>
          </>
        )}
        {!home && !error && <Loading />}
        {home && (
          <section className="card profile-card" aria-label="Bilgiler">
            <span className="avatar avatar-lg" aria-hidden="true">
              {initial(home.parent_name)}
            </span>
            <dl className="info-list">
              <div>
                <dt>Veli</dt>
                <dd>{home.parent_name}</dd>
              </div>
              <div>
                <dt>Öğrenci</dt>
                <dd>{home.student.label}</dd>
              </div>
              <div>
                <dt>Öğretmen</dt>
                <dd>{home.teacher_name}</dd>
              </div>
              <div>
                <dt>Merkez</dt>
                <dd>{home.center_name}</dd>
              </div>
            </dl>
          </section>
        )}

        <section className="card" aria-labelledby="palette-title">
          <h2 id="palette-title" className="card-title">
            Etkinlik renkleri
          </h2>
          <div className="palette-options" role="radiogroup" aria-labelledby="palette-title">
            {(Object.keys(PALETTES) as PaletteId[]).map((id) => (
              <label key={id} className={`palette-option${palette.active === id ? ' selected' : ''}`}>
                <input type="radio" name="palette" checked={palette.active === id} onChange={() => palette.choose(id)} />
                <span className="swatches" aria-hidden="true">
                  {PALETTES[id].colors.map((c) => (
                    <span key={c} style={{ background: c }} />
                  ))}
                </span>
                <span>{PALETTES[id].label}</span>
              </label>
            ))}
          </div>
        </section>

        <section className="card" aria-labelledby="install-title">
          <h2 id="install-title" className="card-title">
            Ana ekran
          </h2>
          <InstallSection />
        </section>

        <div className="stack">
          <Button variant="secondary" onClick={() => navigate('/tanisma')}>
            Ön tanımayı güncelle
          </Button>
          <Button variant="danger" onClick={signOut} busy={logout.busy} busyLabel="Çıkış yapılıyor…">
            Çıkış
          </Button>
          {IS_MOCK && (
            <p className="center">
              <LinkButton onClick={() => void resetDemo()}>Demo verisini sıfırla</LinkButton>
            </p>
          )}
        </div>
      </main>
      <BottomNav />
    </>
  );
}
