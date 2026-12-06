import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/endpoints';
import { Illustration } from '../components/Illustration';
import { BackButton } from '../components/Nav';
import { Button, ErrorText, LinkButton, Notice, usePhotoInputs } from '../components/ui';
import { ANALYZING_MESSAGE, analysisErrorView } from '../lib/analysisError';
import { useSubmit } from '../lib/hooks';
import { shrinkIfNeeded } from '../lib/photo';
import { useKvkk } from '../lib/useKvkk';
import { useFlow } from '../state/flow';

export default function PhotoPage() {
  const navigate = useNavigate();
  const { flow, setPhoto, update } = useFlow();
  const [error, setError] = useState<string | null>(null);
  const [retryable, setRetryable] = useState(false);
  const { busy, run } = useSubmit();
  // KVKK: fotoğrafta yüz, isim ya da belge olmaması uyarısı (kvkk.v1.json photo_warning).
  const { text: kvkk } = useKvkk();

  const { inputs, openCamera, openGallery } = usePhotoInputs((file) => {
    if (busy) return; // analiz sürerken yeni fotoğraf alınmaz
    setError(null);
    setRetryable(false);
    setPhoto(file);
  });

  const remove = () => {
    setError(null);
    setRetryable(false);
    setPhoto(null);
  };

  const manual = () => {
    setPhoto(null);
    update({ manual: true, analysis: null, selected: [], confirmed: false, plan: null });
    navigate('/ebeveyn/etkinlik');
  };

  const analyze = () => {
    const photo = flow.photo;
    if (!photo) return;
    setError(null);
    setRetryable(false);
    void run(async () => {
      try {
        const file = await shrinkIfNeeded(photo.file);
        const res = await api.analyze(file);
        if (res.status === 'ready') {
          update({
            analysis: res,
            manual: false,
            selected: res.candidates.slice(0, 3).map((m) => m.id),
            confirmed: false,
            plan: null,
            notice: null,
          });
          navigate('/ebeveyn/etkinlik');
        } else {
          // Reddedilen ya da doğrulanamayan fotoğraf kaldırılır.
          setPhoto(null);
          update({ retryReason: res.reason_code });
          navigate('/ebeveyn/fotograf/yeniden', { replace: true });
        }
      } catch (e) {
        const view = analysisErrorView(e);
        if (view.kind === 'inline') {
          setError(view.message);
          setRetryable(view.retry);
        } else if (view.kind === 'retry-screen') {
          setPhoto(null);
          update({ retryReason: 'MODEL_UNAVAILABLE' });
          navigate('/ebeveyn/fotograf/yeniden', { replace: true });
        }
      }
    });
  };

  return (
    <main className="page">
      <BackButton fallback="/ebeveyn" />
      <h1>Neleri kullanabiliriz?</h1>

      {flow.notice && <Notice tone="warn">{flow.notice}</Notice>}

      {inputs}
      {!flow.photo ? (
        <div className="photo-empty">
          <Illustration kind="camera" size={140} />
          <Button onClick={openCamera} disabled={busy}>
            Fotoğraf çek
          </Button>
          <Button variant="secondary" onClick={openGallery} disabled={busy}>
            Galeriden yükle
          </Button>
          <ErrorText>{error}</ErrorText>
        </div>
      ) : (
        <div className="photo-preview">
          <img src={flow.photo.url} alt="Seçilen fotoğrafın önizlemesi" />
          <LinkButton onClick={remove} disabled={busy}>
            Kaldır
          </LinkButton>
          <ErrorText>{error}</ErrorText>
          <Button onClick={analyze} busy={busy} busyLabel="Fotoğraf inceleniyor…">
            {retryable ? 'Yeniden dene' : 'Malzemeleri bul'}
          </Button>
          <p className="center" role="status" aria-live="polite">
            {busy ? ANALYZING_MESSAGE : ''}
          </p>
        </div>
      )}

      <p className="privacy-note">
        Fotoğraf yapay zekâ ile incelenir, saklanmaz.
        {kvkk?.photo_warning && (
          <>
            <br />
            <span className="photo-warning">{kvkk.photo_warning}</span>
          </>
        )}
      </p>

      <p className="center">
        <LinkButton onClick={manual} disabled={busy}>
          Malzemeyi elle seç
        </LinkButton>
      </p>
    </main>
  );
}
