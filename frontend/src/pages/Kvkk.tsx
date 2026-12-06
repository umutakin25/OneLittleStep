import { Link } from 'react-router-dom';
import { Brand } from '../components/Brand';
import { Markdown } from '../components/Markdown';
import { Button, Loading } from '../components/ui';
import { useKvkk } from '../lib/useKvkk';

/** /kvkk: tam aydınlatma metni; oturumsuz açılır. */
export default function KvkkPage() {
  const { text, error, reload } = useKvkk();

  if (error)
    return (
      <main className="page center-page">
        <p role="alert">{error}</p>
        <Button onClick={() => reload()}>Yeniden dene</Button>
      </main>
    );
  if (!text)
    return (
      <main className="page center-page">
        <Loading />
      </main>
    );

  return (
    <main className="page kvkk-page">
      <header className="auth-header">
        <Brand size={40} />
      </header>
      <article className="card card-soft">
        <Markdown source={text.aydinlatma_md} baseLevel={1} />
      </article>
      <p className="small">
        Sorularınız ve başvurularınız için:{' '}
        <a className="text-link" href={`mailto:${text.contact_email}`}>
          {text.contact_email}
        </a>
      </p>
      <p className="center">
        <Link to="/" className="text-link">
          Uygulamaya dön
        </Link>
      </p>
    </main>
  );
}
