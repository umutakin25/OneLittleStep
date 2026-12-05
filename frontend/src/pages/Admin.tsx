import { useNavigate } from 'react-router-dom';
import { api } from '../api/endpoints';
import { LogoMark } from '../components/Brand';
import { LinkButton } from '../components/ui';
import { useSubmit } from '../lib/hooks';
import { useFlow } from '../state/flow';
import { useSession } from '../state/session';

// 14 · Öğretmenler (yönetici). Öğretmen listesi ve davetler sonraki adımda eklenir.
export default function AdminPage() {
  const navigate = useNavigate();
  const session = useSession();
  const { clearAll } = useFlow();
  const logout = useSubmit();

  const signOut = () =>
    void logout.run(async () => {
      try {
        await api.logout();
      } catch {
        /* oturum zaten kapalıysa da yerelde temizle */
      }
      session.clear();
      clearAll();
      navigate('/giris', { replace: true });
    });

  return (
    <main className="page teacher-page">
      <header className="teacher-top">
        <LogoMark size={34} />
        <h1>Öğretmenler</h1>
        <LinkButton onClick={signOut} disabled={logout.busy}>
          {logout.busy ? 'Çıkış yapılıyor…' : 'Çıkış'}
        </LinkButton>
      </header>
    </main>
  );
}
