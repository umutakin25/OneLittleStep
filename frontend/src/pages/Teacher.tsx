import { startTransition, useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import QRCode from 'qrcode';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { Attempt, Note, Student, TeacherDashboard } from '../api/types';
import { LogoMark } from '../components/Brand';
import { WeekReportCard } from '../components/Report';
import { Button, ErrorText, LinkButton, Loading, Pill } from '../components/ui';
import { APP_DISPLAY_NAME } from '../config';
import { useSubmit } from '../lib/hooks';
import { formatDateTime, OBSERVATION_LABEL } from '../lib/labels';
import { useFlow } from '../state/flow';
import { useSession } from '../state/session';

const inviteUrl = (code: string) => `${window.location.origin}/kayit?davet=${encodeURIComponent(code)}`;

const TEACHER_OUTCOME: Record<Attempt['outcome'], string> = {
  independent: 'Tamamen kendi yaptı',
  assisted: 'Yardımla yaptı',
  not_done: 'Yapamadı',
  unclear: 'İncelenmedi',
};

function InviteDialog({ student, onClose }: { student: Student; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [qr, setQr] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const url = inviteUrl(student.invite_code);

  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
    QRCode.toDataURL(url, { width: 260, margin: 1, color: { dark: '#1E2B3A', light: '#FFFFFF' } })
      .then(setQr)
      .catch(() => setQr(null));
  }, [url]);

  const copy = async (text: string, done: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setStatus(done);
    } catch {
      setStatus('Kopyalanamadı. Metni seçip elle kopyalayın.');
    }
  };

  const share = async () => {
    const data = {
      title: APP_DISPLAY_NAME,
      text: `${student.label} için ${APP_DISPLAY_NAME} kayıt bağlantısı:`,
      url,
    };
    if (navigator.share) {
      try {
        await navigator.share(data);
        setStatus('Paylaşım açıldı.');
        return;
      } catch (e) {
        if ((e as DOMException)?.name === 'AbortError') return;
      }
    }
    await copy(url, 'Bağlantı panoya kopyalandı.');
  };

  return (
    <dialog ref={ref} className="dialog" aria-labelledby="invite-title" onClose={onClose} onCancel={onClose}>
      <h2 id="invite-title">{student.label} · Davet</h2>
      <p className="muted small">Veli merkezdeyse QR kodu telefonuyla okutsun. Uzaktaysa bağlantıyı paylaşın.</p>
      <div className="qr-box">
        {qr ? <img src={qr} width={260} height={260} alt={`Kayıt QR kodu: ${url}`} /> : <Loading label="QR hazırlanıyor…" />}
      </div>
      <Button onClick={() => void share()}>Bağlantıyı paylaş</Button>
      <div className="invite-code-row">
        <span>
          Davet kodu: <strong>{student.invite_code}</strong>
        </span>
        <LinkButton onClick={() => void copy(student.invite_code, 'Davet kodu kopyalandı.')}>Kopyala</LinkButton>
      </div>
      <p className="url-line">{url}</p>
      <p className="status-line" role="status" aria-live="polite">
        {status}
      </p>
      <form method="dialog">
        <button type="submit" className="link-btn">
          Kapat
        </button>
      </form>
    </dialog>
  );
}

function NoteForm({ student, lastNote, onSent }: { student: Student; lastNote: Note | undefined; onSent: () => void }) {
  const [text, setText] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  const { busy, run } = useSubmit();
  const id = `note-${student.id}`;

  const submit = () => {
    const t = text.trim();
    if (!t) {
      setError('Not boş olamaz.');
      return;
    }
    setError(null);
    setSent(false);
    void run(async () => {
      try {
        await api.postNote(student.id, t);
        setText('');
        setSent(true);
        onSent();
      } catch (e) {
        if (!(e instanceof ApiError && (e.status === 401 || e.status === 403))) setError(e instanceof Error ? e.message : 'Gönderilemedi.');
      }
    });
  };

  return (
    <section className="sub-card">
      <h3 className="mini-heading">
        <label htmlFor={id}>Veliye not</label>
      </h3>
      <textarea
        id={id}
        className="input textarea"
        rows={3}
        maxLength={500}
        value={text}
        disabled={busy}
        onChange={(e) => setText(e.target.value)}
        aria-describedby={`${id}-count`}
      />
      <div className="note-meta">
        <span id={`${id}-count`}>{text.length}/500</span>
        <Button className="btn-small" onClick={submit} busy={busy} busyLabel="Gönderiliyor…" disabled={!text.trim()}>
          Gönder
        </Button>
      </div>
      <ErrorText>{error}</ErrorText>
      {sent && (
        <p className="status-line" role="status">
          Not gönderildi.
        </p>
      )}
      {lastNote && (
        <div className="last-note">
          <p className="muted small">Son not · {formatDateTime(lastNote.created_at)}</p>
          <p className="pre-line">{lastNote.text}</p>
        </div>
      )}
    </section>
  );
}

function AttemptRow({ a }: { a: Attempt }) {
  return (
    <li className="attempt-row">
      <div className="attempt-main">
        <strong>{a.goal_title}</strong>
        <span className="muted">{a.method_title}</span>
      </div>
      <div className="attempt-meta">
        <span className="muted small">{formatDateTime(a.created_at)}</span>
        <span className={`badge badge-${a.outcome}`}>{TEACHER_OUTCOME[a.outcome]}</span>
      </div>
      {a.input === 'note' && (
        <div className="attempt-note">
          {a.observations.length > 0 && (
            <ul className="pill-row" aria-label="Gözlemler">
              {a.observations.map((c) => (
                <li key={c}>
                  <Pill>{OBSERVATION_LABEL[c] ?? c}</Pill>
                </li>
              ))}
            </ul>
          )}
          {a.summary && (
            <p>
              <span className="muted">Otomatik özet: </span>
              {a.summary}
            </p>
          )}
          {a.note && (
            <details>
              <summary>Velinin notu</summary>
              <p className="pre-line">{a.note}</p>
            </details>
          )}
        </div>
      )}
    </li>
  );
}

function AttemptList({ attempts }: { attempts: Attempt[] }) {
  if (attempts.length === 0) return <p className="muted">Henüz deneme yok</p>;
  return (
    <ul className="attempt-list">
      {attempts.map((a) => (
        <AttemptRow key={a.id} a={a} />
      ))}
    </ul>
  );
}

function StudentBlock({
  student,
  attempts,
  notes,
  onInvite,
  onChanged,
}: {
  student: Student;
  attempts: Attempt[] | null;
  notes: Note[];
  onInvite: () => void;
  onChanged: () => void;
}) {
  const lastNote = notes
    .filter((n) => n.student_id === student.id)
    .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))[0];
  const last = student.week_report.last_activity_at;
  return (
    <article className="student-block" aria-labelledby={`st-${student.id}`}>
      <header className="student-head">
        <div>
          <h2 id={`st-${student.id}`}>{student.label}</h2>
          <p className="muted small">{last ? `Son etkinlik: ${formatDateTime(last)}` : 'Henüz etkinlik yok'}</p>
        </div>
        <Button variant="secondary" className="btn-small" onClick={onInvite}>
          Davet
        </Button>
      </header>

      <div className="student-grid">
        <div>
          <WeekReportCard report={student.week_report} />
          <details className="sub-card">
            <summary>Ön tanıma</summary>
            {student.profile && student.profile.summary.length > 0 ? (
              <ul className="summary-list">
                {student.profile.summary.map((s, i) => (
                  <li key={i}>{s}</li>
                ))}
              </ul>
            ) : (
              <p className="muted">Veli henüz doldurmadı</p>
            )}
          </details>
          <NoteForm student={student} lastNote={lastNote} onSent={onChanged} />
        </div>
        {attempts && (
          <section className="sub-card" aria-labelledby={`att-${student.id}`}>
            <h3 id={`att-${student.id}`} className="mini-heading">
              Son denemeler
            </h3>
            <AttemptList attempts={attempts} />
          </section>
        )}
      </div>
    </article>
  );
}

export default function TeacherPage() {
  const navigate = useNavigate();
  const session = useSession();
  const { clearAll } = useFlow();
  const [data, setData] = useState<TeacherDashboard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [invite, setInvite] = useState<Student | null>(null);
  const logout = useSubmit();

  const load = useCallback(() => {
    api
      .teacherDashboard()
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e) => !(e instanceof ApiError && (e.status === 401 || e.status === 403)) && setError(e.message));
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
      // Temizlik ve gezinme aynı geçişte (bkz. Profile.tsx).
      startTransition(() => {
        session.clear();
        clearAll();
        navigate('/giris', { replace: true });
      });
    });

  // Sözleşmedeki Attempt'te öğrenci alanı yok: tek öğrencide hepsi onun bloğunda,
  // birden fazla öğrencide (sunucu student_id eklemediyse) ortak liste olarak gösterilir.
  const students = data?.students ?? [];
  const hasStudentIds = !!data?.attempts.every((a) => typeof a.student_id === 'string');
  const perStudent = (s: Student): Attempt[] | null => {
    if (!data) return null;
    if (students.length === 1) return data.attempts;
    if (hasStudentIds) return data.attempts.filter((a) => a.student_id === s.id);
    return null;
  };
  const sharedList = data && students.length > 1 && !hasStudentIds;

  return (
    <div className="teacher">
      <header className="teacher-bar">
        <div className="teacher-bar-inner">
          <LogoMark size={36} />
          <div className="grow">
            <p className="teacher-name">{data?.teacher_name ?? ' '}</p>
            <p className="muted small">{data?.center_name ?? ' '}</p>
          </div>
          <LinkButton onClick={signOut} disabled={logout.busy}>
            {logout.busy ? 'Çıkış yapılıyor…' : 'Çıkış'}
          </LinkButton>
        </div>
      </header>
      <main className="page page-wide">
        <h1>Öğrencilerim</h1>
        {error && (
          <>
            <ErrorText>{error}</ErrorText>
            <Button onClick={load}>Yeniden dene</Button>
          </>
        )}
        {!data && !error && <Loading />}
        {data && students.length === 0 && <p className="muted">Henüz öğrenci yok</p>}
        {data &&
          students.map((s) => (
            <StudentBlock
              key={s.id}
              student={s}
              attempts={perStudent(s)}
              notes={data.notes}
              onInvite={() => setInvite(s)}
              onChanged={load}
            />
          ))}
        {sharedList && (
          <section className="sub-card" aria-labelledby="all-attempts">
            <h2 id="all-attempts" className="mini-heading">
              Son denemeler
            </h2>
            <AttemptList attempts={data!.attempts} />
          </section>
        )}
      </main>
      {invite && <InviteDialog student={invite} onClose={() => setInvite(null)} />}
    </div>
  );
}
