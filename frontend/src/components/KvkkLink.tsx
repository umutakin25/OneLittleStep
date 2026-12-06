import { Link } from 'react-router-dom';
import { KVKK_LINK_LABEL, KVKK_PATH } from '../lib/kvkk';

/** /giris ve /onay sayfalarının altındaki "KVKK Aydınlatma Metni" bağlantısı. */
export function KvkkLink() {
  return (
    <p className="kvkk-link center small">
      <Link to={KVKK_PATH} className="text-link">
        {KVKK_LINK_LABEL}
      </Link>
    </p>
  );
}
