import { startTransition, useCallback, useEffect, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { Attempt, Invite, Note, Student, StudentParent, TeacherDashboard } from '../api/types';
import { LogoMark } from '../components/Brand';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { InviteForm } from '../components/InviteForm';
import { APP_DISPLAY_NAME } from '../config';
import { WeekReportCard } from '../components/Report';
import { Button, ErrorText, LinkButton, Loading, Pill } from '../components/ui';
import { useSubmit } from '../lib/hooks';
import { formatDateTime, formatDay, OBSERVATION_LABEL } from '../lib/labels';
import { attemptsForStudent } from '../lib/teacher';
import { useFlow } from '../state/flow';
import { useSession } from '../state/session';

const TEACHER_OUTCOME: Record<Attempt['outcome'], string> = {
  independent: 'Tamamen kendi yaptı',
  assisted: 'Yardımla yaptı',
  not_done: 'Yapamadı',
  unclear: 'İncelenmedi',
};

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
        aria-describedby={`${id}-hint ${id}-count`}
      />
      <p id={`${id}-hint`} className="note-hint muted small">
        Not veliye görünür. Etkinlik önerileri için adlar gizlenerek yapay zekâya da gönderilir.
      </p>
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

/** "Veliler" alanı: bağlı veliler (Çıkar), bekleyen davetler (İptal) ve "Veli davet et". */
function ParentsSection({ student, onChanged }: { student: Student; onChanged: () => void }) {
  const [removing, setRemoving] = useState<StudentParent | null>(null);
  const [removeError, setRemoveError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);
  const remove = useSubmit();
  const revoke = useSubmit();

  const confirmRemove = () => {
    if (!removing) return;
    setRemoveError(null);
    void remove.run(async () => {
      try {
        await api.removeParent(student.id, removing.id);
        setRemoving(null);
        onChanged();
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) {
          setRemoving(null);
          onChanged();
        } else if (!(e instanceof ApiError && (e.status === 401 || e.status === 403))) {
          setRemoveError(e instanceof Error ? e.message : 'Çıkarılamadı.');
        }
      }
    });
  };

  const cancelInvite = (inv: Invite) => {
    setRowError(null);
    void revoke.run(async () => {
      try {
        await api.revokeParentInvite(inv.id);
        onChanged();
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) onChanged();
        else if (!(e instanceof ApiError && (e.status === 401 || e.status === 403)))
          setRowError(e instanceof Error ? e.message : 'İptal edilemedi.');
      }
    });
  };

  return (
    <section className="sub-card" aria-labelledby={`par-${student.id}`}>
      <h3 id={`par-${student.id}`} className="mini-heading">
        Veliler
      </h3>
      {student.parents.length === 0 && student.invites.length === 0 && <p className="muted">Henüz veli yok</p>}
      {student.parents.length > 0 && (
        <ul className="people-list" aria-label="Bağlı veliler">
          {student.parents.map((p) => (
            <li key={p.id} className="person-row">
              <div className="person-main">
                <strong>{p.name}</strong>
                <span className="muted small">{p.email}</span>
              </div>
              <LinkButton
                onClick={() => {
                  setRemoveError(null);
                  setRemoving(p);
                }}
                aria-label={`${p.name} adlı veliyi çıkar`}
              >
                Çıkar
              </LinkButton>
            </li>
          ))}
        </ul>
      )}
      {student.invites.length > 0 && (
        <>
          <p className="muted small list-caption">Bekleyen davetler</p>
          <ul className="people-list" aria-label="Bekleyen davetler">
            {student.invites.map((inv) => (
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
        </>
      )}
      <ErrorText>{rowError}</ErrorText>
      <InviteForm
        id={`inv-${student.id}`}
        label="Veli davet et"
        shareText={`${student.label} için ${APP_DISPLAY_NAME} davet bağlantısı:`}
        send={(email) => api.inviteParent(student.id, email)}
        onSent={onChanged}
      />
      {removing && (
        <ConfirmDialog
          title="Veliyi çıkar"
          message={`${removing.name}, ${student.label} bilgilerine artık erişemeyecek.`}
          confirmLabel="Çıkar"
          busy={remove.busy}
          error={removeError}
          onConfirm={confirmRemove}
          onClose={() => !remove.busy && setRemoving(null)}
        />
      )}
    </section>
  );
}

/** Sayfa başı: "Öğrenci ekle" → ad alanı → POST /teacher/students. */
function AddStudent({ onAdded }: { onAdded: (s: Student) => void }) {
  const [open, setOpen] = useState(false);
  const [label, setLabel] = useState('');
  const [error, setError] = useState<string | null>(null);
  const { busy, run } = useSubmit();

  if (!open) {
    return (
      <Button className="btn-small" onClick={() => setOpen(true)}>
        Öğrenci ekle
      </Button>
    );
  }

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const v = label.trim();
    if (!v || v.length > 40) {
      setError('Öğrenci adı 1–40 karakter olmalı.');
      return;
    }
    setError(null);
    void run(async () => {
      try {
        const s = await api.addStudent(v);
        setLabel('');
        setOpen(false);
        onAdded(s);
      } catch (err) {
        if (!(err instanceof ApiError && (err.status === 401 || err.status === 403)))
          setError(err instanceof Error ? err.message : 'Eklenemedi.');
      }
    });
  };

  return (
    <form className="sub-card add-student" onSubmit={submit} noValidate>
      <label htmlFor="new-student" className="field-label">
        Öğrencinin adı
      </label>
      <div className="inline-form">
        <input
          id="new-student"
          className="input"
          autoComplete="off"
          maxLength={40}
          autoFocus
          value={label}
          disabled={busy}
          onChange={(e) => setLabel(e.target.value)}
          aria-invalid={!!error}
          aria-describedby={error ? 'new-student-error' : undefined}
        />
        <Button type="submit" className="btn-small" busy={busy} busyLabel="Ekleniyor…">
          Ekle
        </Button>
      </div>
      <ErrorText id="new-student-error">{error}</ErrorText>
      <LinkButton
        onClick={() => {
          setOpen(false);
          setError(null);
        }}
        disabled={busy}
      >
        Vazgeç
      </LinkButton>
    </form>
  );
}

function StudentBlock({
  student,
  attempts,
  notes,
  onChanged,
}: {
  student: Student;
  attempts: Attempt[];
  notes: Note[];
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
      </header>

      <div className="student-grid">
        <div>
          <ParentsSection student={student} onChanged={onChanged} />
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
        <section className="sub-card" aria-labelledby={`att-${student.id}`}>
          <h3 id={`att-${student.id}`} className="mini-heading">
            Son denemeler
          </h3>
          <AttemptList attempts={attempts} />
        </section>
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

  const students = data?.students ?? [];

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
        <div className="page-head">
          <h1>Öğrencilerim</h1>
          {data && (
            <AddStudent
              onAdded={(s) => {
                setData((d) => (d ? { ...d, students: [...d.students, s] } : d));
                load();
              }}
            />
          )}
        </div>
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
              attempts={attemptsForStudent(data.attempts, s.id)}
              notes={data.notes}
              onChanged={load}
            />
          ))}
      </main>
    </div>
  );
}
