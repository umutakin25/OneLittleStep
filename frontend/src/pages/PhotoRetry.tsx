import { Navigate, useNavigate } from 'react-router-dom';
import { Illustration } from '../components/Illustration';
import { BackButton } from '../components/Nav';
import { Button, usePhotoInputs } from '../components/ui';
import { retryMessage } from '../lib/labels';
import { useFlow } from '../state/flow';

export default function PhotoRetryPage() {
  const navigate = useNavigate();
  const { flow, setPhoto, update } = useFlow();
  // retryReason burada temizlenmez: router gezinmeyi geçiş (transition) olarak işlediği için
  // temizlemek bu ekranı bir kez daha çizdirip aşağıdaki yönlendirmeyi tetikler.
  // Değer yeni etkinlikte resetFlow ile sıfırlanır.
  const { inputs, openCamera } = usePhotoInputs((file) => {
    setPhoto(file);
    navigate('/ebeveyn/fotograf', { replace: true });
  });

  if (!flow.retryReason) return <Navigate to="/ebeveyn/fotograf" replace />;

  const manual = () => {
    setPhoto(null);
    update({ manual: true, analysis: null, selected: [], confirmed: false, plan: null });
    navigate('/ebeveyn/etkinlik', { replace: true });
  };

  return (
    <main className="page">
      <BackButton fallback="/ebeveyn" />
      <h1>Fotoğraf kullanılamadı</h1>
      <div className="retry-box">
        <Illustration kind="camera" size={120} />
        <p className="retry-message" role="alert">
          {retryMessage(flow.retryReason)}
        </p>
        <p className="muted small">Fotoğraf kaldırıldı.</p>
      </div>
      {inputs}
      <div className="stack">
        <Button onClick={openCamera}>Yeniden çek</Button>
        <Button variant="secondary" onClick={manual}>
          Listeden seç
        </Button>
      </div>
    </main>
  );
}
