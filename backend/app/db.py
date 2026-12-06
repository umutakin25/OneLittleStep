"""SQLite: şema, istek başına bağlantı, seed ve test seed'i.

Fotoğraf, Base64 hali ya da model gövdesi hiçbir tabloya yazılmaz.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import Settings
from .security import new_id
from .timeutil import now_iso

# v4: oturum sunucuda; çerezde yalnız rastgele oturum belirteci (DB'de hash'i).
SESSIONS_DDL = """
CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY,
  token_hash TEXT NOT NULL UNIQUE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role TEXT NOT NULL CHECK (role IN ('admin','teacher','parent')),
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  revoked_at TEXT
);
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS centers (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS teachers (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  center_name TEXT NOT NULL,
  center_id TEXT REFERENCES centers(id)
);
CREATE TABLE IF NOT EXISTS students (
  id TEXT PRIMARY KEY,
  teacher_id TEXT NOT NULL REFERENCES teachers(id),
  label TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS parents (
  id TEXT PRIMARY KEY,
  student_id TEXT NOT NULL REFERENCES students(id),
  name TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  center_id TEXT REFERENCES centers(id),
  role TEXT NOT NULL CHECK (role IN ('admin','teacher','parent')),
  email TEXT UNIQUE,
  name TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive')),
  last_login_at TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS parent_students (
  parent_id TEXT NOT NULL REFERENCES parents(id) ON DELETE CASCADE,
  student_id TEXT NOT NULL REFERENCES students(id),
  created_at TEXT NOT NULL,
  removed_at TEXT,
  PRIMARY KEY (parent_id, student_id)
);
CREATE TABLE IF NOT EXISTS login_codes (
  id TEXT PRIMARY KEY,
  email TEXT NOT NULL,
  code_hash TEXT NOT NULL,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  used_at TEXT
);
CREATE TABLE IF NOT EXISTS invites (
  id TEXT PRIMARY KEY,
  token_hash TEXT NOT NULL UNIQUE,
  kind TEXT NOT NULL CHECK (kind IN ('admin','teacher','parent')),
  center_id TEXT NOT NULL REFERENCES centers(id),
  student_id TEXT REFERENCES students(id),
  email TEXT NOT NULL,
  created_by TEXT,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','accepted','revoked')),
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  accepted_at TEXT
);
""" + SESSIONS_DDL + """
CREATE TABLE IF NOT EXISTS profiles (
  parent_id TEXT PRIMARY KEY REFERENCES parents(id) ON DELETE CASCADE,
  student_id TEXT NOT NULL REFERENCES students(id),
  answers TEXT NOT NULL,
  completed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notes (
  id TEXT PRIMARY KEY,
  teacher_id TEXT NOT NULL REFERENCES teachers(id),
  student_id TEXT NOT NULL REFERENCES students(id),
  text TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS analyses (
  id TEXT PRIMARY KEY,
  session_id TEXT NOT NULL,
  parent_id TEXT NOT NULL REFERENCES parents(id) ON DELETE CASCADE,
  student_id TEXT NOT NULL REFERENCES students(id),
  status TEXT NOT NULL,
  reason_code TEXT,
  candidate_ids TEXT NOT NULL,
  excluded_ids TEXT NOT NULL,
  dynamic_materials TEXT NOT NULL DEFAULT '{}',
  candidate_colors TEXT NOT NULL DEFAULT '{}',
  candidate_sizes TEXT NOT NULL DEFAULT '{}',
  variant TEXT,
  source TEXT NOT NULL,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS plans (
  id TEXT PRIMARY KEY,
  parent_id TEXT NOT NULL REFERENCES parents(id),
  student_id TEXT NOT NULL REFERENCES students(id),
  analysis_id TEXT REFERENCES analyses(id),
  goal_id TEXT NOT NULL,
  goal_reason_code TEXT NOT NULL,
  method_id TEXT NOT NULL,
  method_version INTEGER NOT NULL,
  duration_min INTEGER NOT NULL,
  support_level TEXT NOT NULL,
  reason_code TEXT NOT NULL,
  material_ids TEXT NOT NULL,
  materials TEXT,
  actions TEXT NOT NULL,
  steps TEXT NOT NULL,
  source TEXT NOT NULL,
  title TEXT,
  approach TEXT,
  based_on_note INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts (
  id TEXT PRIMARY KEY,
  plan_id TEXT NOT NULL UNIQUE REFERENCES plans(id),
  parent_id TEXT NOT NULL REFERENCES parents(id),
  student_id TEXT NOT NULL REFERENCES students(id),
  goal_id TEXT NOT NULL,
  method_id TEXT NOT NULL,
  input TEXT NOT NULL CHECK (input IN ('button','note')),
  outcome TEXT NOT NULL CHECK (outcome IN ('independent','assisted','not_done','unclear')),
  note TEXT,
  observations TEXT NOT NULL,
  summary TEXT,
  analysis_source TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_attempts_student ON attempts(student_id, created_at);
-- KVKK onayları: yalnız eklenir, güncellenmez ve silinmez.
CREATE TABLE IF NOT EXISTS consents (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  role TEXT NOT NULL,
  version TEXT NOT NULL,
  aydinlatma INTEGER NOT NULL,
  acik_riza INTEGER NOT NULL,
  taahhut INTEGER NOT NULL,
  accepted_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_consents_user ON consents(user_id, version);
CREATE INDEX IF NOT EXISTS ix_plans_student ON plans(student_id);
CREATE INDEX IF NOT EXISTS ix_notes_student ON notes(student_id, created_at);
CREATE INDEX IF NOT EXISTS ix_login_codes_email ON login_codes(email, created_at);
CREATE INDEX IF NOT EXISTS ix_invites_email ON invites(email, status);
"""

DEMO_CENTER = ("c_demo", "Demo Rehabilitasyon Merkezi")
DEMO_ADMIN = ("u_admin_demo", "Merkez Yöneticisi", "yonetici@demo.test")
DEMO_TEACHER = ("t_demo", "Elif Hanım", "elif@demo.test")
DEMO_STUDENT = ("s_demo", "Deniz")
DEMO_STUDENT_2 = ("s_demo2", "Ela")  # velisi ve denemesi yok; demoda canlı veli daveti bununla
DEMO_PARENT = ("p_demo", "Ayşe Hanım", "ayse@demo.test")
# Test seed'i: ayrı işletme; demo hesaplarından erişilemez.
OTHER_CENTER = ("c_other", "Diğer Merkez")
OTHER_ADMIN = ("u_admin_other", "Diğer Yönetici", "diger-yonetici@demo.test")
OTHER_TEACHER = ("t_other", "Ece Hanım", "diger@demo.test")
# POST /auth/demo hesapları (yalnız DEMO_MODE=true)
DEMO_ACCOUNTS = {"admin": DEMO_ADMIN[0], "teacher": DEMO_TEACHER[0], "parent": DEMO_PARENT[0]}
DEMO_ANSWERS = {
    "q_age_band": "5_6",
    "q_communication": "single_words",
    "q_one_step": "sometimes",
    "q_matching": "not_yet",
    "q_counting": "unknown",
    "q_colors": "sometimes",
    "q_attention": "3_5",
}
DEMO_NOTE = (
    "n_demo",
    "Merhaba Ayşe Hanım, evde yaptığınız kısa denemeleri haftalık raporda görebiliyorum. "
    "Günde birkaç dakika yeterli.",
)


def normalize_email(email: str) -> str:
    """E-posta küçük harfe çevrilip boşlukları kırpılarak saklanır ve eşlenir."""
    return email.strip().lower()


def connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=10, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


@contextmanager
def tx(conn: sqlite3.Connection, immediate: bool = True) -> Iterator[sqlite3.Connection]:
    """Kısa işlem. Model çağrısı bu blok içinde yapılmaz."""
    conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def init_db(settings: Settings) -> None:
    settings.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(settings.sqlite_path)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
        migrate(conn)
        seed(conn, settings)
        migrate_data(conn)
    finally:
        conn.close()


# Eski veritabanlarına eklenen sütunlar (tablo, sütun, tanım)
MIGRATIONS = [
    ("analyses", "dynamic_materials", "TEXT NOT NULL DEFAULT '{}'"),  # v3.1
    ("plans", "materials", "TEXT"),  # v3.1
    ("teachers", "center_id", "TEXT REFERENCES centers(id)"),  # v4
    ("analyses", "candidate_colors", "TEXT NOT NULL DEFAULT '{}'"),  # v5.1
    ("analyses", "variant", "TEXT"),  # v5 mock gen_
    ("analyses", "candidate_sizes", "TEXT NOT NULL DEFAULT '{}'"),  # v5.3
    ("plans", "title", "TEXT"),  # v5
    ("plans", "approach", "TEXT"),  # v5
    ("plans", "based_on_note", "INTEGER NOT NULL DEFAULT 0"),  # v5.1
]


def _cols(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def migrate(conn: sqlite3.Connection) -> None:
    """Şema taşıma. Eski SQLite ile açılınca bozulmaz."""
    for table, column, ddl in MIGRATIONS:
        if column not in _cols(conn, table):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
    # v4: eski (kodla giriş) oturum tablosu user_id içermez; eski oturumlar geçersizdir, tablo yeniden kurulur.
    if "user_id" not in _cols(conn, "sessions"):
        conn.execute("DROP TABLE sessions")
        conn.executescript(SESSIONS_DDL)
    conn.execute("CREATE INDEX IF NOT EXISTS ix_sessions_user ON sessions(user_id)")
    # Eski students.invite_code ve parents.code_hash sütunları (UNIQUE) yerinde kalır ama kullanılmaz.


def _upsert_user(conn, uid: str, center_id: str, role: str, name: str, email: str, now: str) -> None:
    """Seed kullanıcısı: e-posta, ad ve işletme her başlangıçta eşitlenir; durum (pasif/aktif) korunur."""
    conn.execute("UPDATE users SET email = NULL WHERE email = ? AND id != ?", (email, uid))
    conn.execute(
        "INSERT INTO users (id, center_id, role, email, name, status, created_at) VALUES (?,?,?,?,?,'active',?) "
        "ON CONFLICT(id) DO UPDATE SET center_id = excluded.center_id, role = excluded.role, "
        "email = excluded.email, name = excluded.name",
        (uid, center_id, role, email, name, now),
    )


def seed(conn: sqlite3.Connection, settings: Settings) -> None:
    """Idempotent seed (kurgusal; e-postalar .test uzantılı, gerçek değil)."""
    now = now_iso()
    with tx(conn):
        for cid, cname in (DEMO_CENTER, OTHER_CENTER):
            conn.execute("INSERT OR IGNORE INTO centers (id, name, created_at) VALUES (?,?,?)", (cid, cname, now))
        conn.execute(
            "INSERT OR IGNORE INTO teachers (id, name, center_name, center_id) VALUES (?,?,?,?)",
            (DEMO_TEACHER[0], DEMO_TEACHER[1], DEMO_CENTER[1], DEMO_CENTER[0]),
        )
        conn.execute("UPDATE teachers SET name = ?, center_name = ?, center_id = ? WHERE id = ?",
                     (DEMO_TEACHER[1], DEMO_CENTER[1], DEMO_CENTER[0], DEMO_TEACHER[0]))
        for sid, label in (DEMO_STUDENT, DEMO_STUDENT_2):
            conn.execute(
                "INSERT OR IGNORE INTO students (id, teacher_id, label) VALUES (?,?,?)", (sid, DEMO_TEACHER[0], label)
            )
        conn.execute(
            "INSERT OR IGNORE INTO parents (id, student_id, name, created_at) VALUES (?,?,?,?)",
            (DEMO_PARENT[0], DEMO_STUDENT[0], DEMO_PARENT[1], now),
        )
        _upsert_user(conn, DEMO_ADMIN[0], DEMO_CENTER[0], "admin", DEMO_ADMIN[1], DEMO_ADMIN[2], now)
        _upsert_user(conn, DEMO_TEACHER[0], DEMO_CENTER[0], "teacher", DEMO_TEACHER[1], DEMO_TEACHER[2], now)
        _upsert_user(conn, DEMO_PARENT[0], DEMO_CENTER[0], "parent", DEMO_PARENT[1], DEMO_PARENT[2], now)
        conn.execute(
            "INSERT OR IGNORE INTO parent_students (parent_id, student_id, created_at) VALUES (?,?,?)",
            (DEMO_PARENT[0], DEMO_STUDENT[0], now),
        )
        conn.execute(
            "INSERT OR IGNORE INTO profiles (parent_id, student_id, answers, completed_at) VALUES (?,?,?,?)",
            (DEMO_PARENT[0], DEMO_STUDENT[0], json.dumps(DEMO_ANSWERS), now),
        )
        conn.execute(
            "INSERT OR IGNORE INTO notes (id, teacher_id, student_id, text, created_at) VALUES (?,?,?,?,?)",
            (DEMO_NOTE[0], DEMO_TEACHER[0], DEMO_STUDENT[0], DEMO_NOTE[1], now),
        )
        _seed_other(conn, now)


def _seed_other(conn: sqlite3.Connection, now: str) -> None:
    """Test seed'i: ikinci işletme c_other. Demo hesaplarından erişilemez, panelde görünmez."""
    conn.execute(
        "INSERT OR IGNORE INTO teachers (id, name, center_name, center_id) VALUES (?,?,?,?)",
        (OTHER_TEACHER[0], OTHER_TEACHER[1], OTHER_CENTER[1], OTHER_CENTER[0]),
    )
    conn.execute("UPDATE teachers SET name = ?, center_name = ?, center_id = ? WHERE id = ?",
                 (OTHER_TEACHER[1], OTHER_CENTER[1], OTHER_CENTER[0], OTHER_TEACHER[0]))
    _upsert_user(conn, OTHER_ADMIN[0], OTHER_CENTER[0], "admin", OTHER_ADMIN[1], OTHER_ADMIN[2], now)
    _upsert_user(conn, OTHER_TEACHER[0], OTHER_CENTER[0], "teacher", OTHER_TEACHER[1], OTHER_TEACHER[2], now)
    conn.execute("INSERT OR IGNORE INTO students (id, teacher_id, label) VALUES ('s_other','t_other','Ece')")
    conn.execute(
        "INSERT OR IGNORE INTO parents (id, student_id, name, created_at) VALUES ('p_other','s_other','Diğer Veli',?)",
        (now,),
    )
    conn.execute(
        "INSERT OR IGNORE INTO parent_students (parent_id, student_id, created_at) VALUES ('p_other','s_other',?)",
        (now,),
    )
    conn.execute(
        "INSERT OR IGNORE INTO profiles (parent_id, student_id, answers, completed_at) VALUES ('p_other','s_other',?,?)",
        (json.dumps(DEMO_ANSWERS), now),
    )
    conn.execute(
        "INSERT OR IGNORE INTO plans (id, parent_id, student_id, analysis_id, goal_id, goal_reason_code, method_id, "
        "method_version, duration_min, support_level, reason_code, material_ids, actions, steps, source, created_at) "
        "VALUES ('pl_other','p_other','s_other',NULL,'g_instruction','G_SUGGESTED_LEAST','meth_instr_give',1,5,"
        "'modeling_allowed','R_FIRST_TRY',?,?,?,'mock',?)",
        (
            json.dumps(["m_book"]),
            json.dumps([{"action_id": "a_place", "material_id": "m_book"}, {"action_id": "a_say_give", "material_id": "m_book"}]),
            json.dumps(["Masaya bir kitap koyun ve çocuğun dikkatini çekin.", "Elinizi uzatıp \"kitabı ver\" deyin ve 5 saniye bekleyin."]),
            now,
        ),
    )
    conn.execute(
        "INSERT OR IGNORE INTO attempts (id, plan_id, parent_id, student_id, goal_id, method_id, input, outcome, note, "
        "observations, summary, analysis_source, created_at) VALUES "
        "('at_other','pl_other','p_other','s_other','g_instruction','meth_instr_give','button','assisted',NULL,'[]',NULL,'parent',?)",
        (now,),
    )


def migrate_data(conn: sqlite3.Connection) -> None:
    """v3 → v4 veri taşıma: işletmesi olmayan öğretmenler, kullanıcı kaydı olmayan öğretmen ve veliler,
    veli–öğrenci bağı. Taşınan hesapların e-postası yoktur; giriş için yeniden davet gerekir."""
    now = now_iso()
    with tx(conn):
        for t in conn.execute("SELECT id, name, center_name FROM teachers WHERE center_id IS NULL").fetchall():
            c = conn.execute("SELECT id FROM centers WHERE name = ? ORDER BY created_at LIMIT 1",
                             (t["center_name"],)).fetchone()
            cid = c["id"] if c else new_id("c")
            if c is None:
                conn.execute("INSERT INTO centers (id, name, created_at) VALUES (?,?,?)", (cid, t["center_name"], now))
            conn.execute("UPDATE teachers SET center_id = ? WHERE id = ?", (cid, t["id"]))
        conn.execute(
            "INSERT OR IGNORE INTO users (id, center_id, role, email, name, status, created_at) "
            "SELECT t.id, t.center_id, 'teacher', NULL, t.name, 'active', ? FROM teachers t "
            "WHERE NOT EXISTS (SELECT 1 FROM users u WHERE u.id = t.id)",
            (now,),
        )
        conn.execute(
            "INSERT OR IGNORE INTO users (id, center_id, role, email, name, status, created_at) "
            "SELECT p.id, t.center_id, 'parent', NULL, p.name, 'active', p.created_at FROM parents p "
            "JOIN students s ON s.id = p.student_id JOIN teachers t ON t.id = s.teacher_id "
            "WHERE NOT EXISTS (SELECT 1 FROM users u WHERE u.id = p.id)",
        )
        conn.execute(
            "INSERT OR IGNORE INTO parent_students (parent_id, student_id, created_at) "
            "SELECT p.id, p.student_id, p.created_at FROM parents p",
        )


def reset_db(settings: Settings) -> None:
    """Veritabanı dosyasını silip seed'i yeniden kurar."""
    for suffix in ("", "-wal", "-shm", "-journal"):
        p = Path(str(settings.sqlite_path) + suffix)
        if p.exists():
            p.unlink()
    init_db(settings)
