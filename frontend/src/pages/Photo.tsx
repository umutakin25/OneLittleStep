import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import { Illustration } from '../components/Illustration';
import { BackButton } from '../components/Nav';
import { Button, ErrorText, LinkButton, Notice, usePhotoInputs } from '../components/ui';
import { useSubmit } from '../lib/hooks';
import { shrinkIfNeeded } from '../lib/photo';
import { useFlow } from '../state/flow';

export default function PhotoPage() {
  const navigate = useNavigate();
  const { flow, setPhoto, update } = useFlow();
  const [error, setError] = useState<string | null>(null);
  const { busy, run } = useSubmit();

  const { inputs, openCamera, openGallery } = usePhotoInputs((file) => {
    setError(null);
    setPhoto(file);
  });

  const remove = () => {
    setError(null);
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
        if (e instanceof ApiError && e.code === 'PHOTO_TOO_LARGE') {
          setError('Fotoğraf çok büyük (en fazla 5 MB). Daha küçük bir fotoğraf seçin.');
        } else if (e instanceof ApiError && e.code === 'PHOTO_TYPE_UNSUPPORTED') {
          setError('Bu dosya türü desteklenmiyor. JPEG, PNG ya da WebP fotoğraf seçin.');
        } else if (e instanceof ApiError && e.code === 'MODEL_UNAVAILABLE') {
          setPhoto(null);
          update({ retryReason: 'MODEL_UNAVAILABLE' });
          navigate('/ebeveyn/fotograf/yeniden', { replace: true });
        } else if (e instanceof ApiError && (e.status === 401 || e.status === 403)) {
          /* olay köprüsü yönlendirir */
        } else {
          setError(e instanceof Error ? e.message : 'Fotoğraf gönderilemedi.');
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
          <Button onClick={openCamera}>Fotoğraf çek</Button>
          <Button variant="secondary" onClick={openGallery}>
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
          <Button onClick={analyze} busy={busy} busyLabel="Malzemeler aranıyor…">
            Malzemeleri bul
          </Button>
        </div>
      )}

      <p className="privacy-note">Fotoğraf analiz için OpenRouter'a gönderilir, uygulamada saklanmaz.</p>

      <p className="center">
        <LinkButton onClick={manual} disabled={busy}>
          Malzemeyi elle seç
        </LinkButton>
      </p>
    </main>
  );
}
