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
from .security import hmac_hash
from .timeutil import now_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS teachers (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  center_name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS students (
  id TEXT PRIMARY KEY,
  teacher_id TEXT NOT NULL REFERENCES teachers(id),
  label TEXT NOT NULL,
  invite_code TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS parents (
  id TEXT PRIMARY KEY,
  student_id TEXT NOT NULL REFERENCES students(id),
  name TEXT NOT NULL,
  code_hash TEXT UNIQUE,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY,
  token_hash TEXT NOT NULL UNIQUE,
  role TEXT NOT NULL CHECK (role IN ('teacher','parent')),
  teacher_id TEXT REFERENCES teachers(id) ON DELETE CASCADE,
  parent_id TEXT REFERENCES parents(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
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
CREATE INDEX IF NOT EXISTS ix_plans_student ON plans(student_id);
CREATE INDEX IF NOT EXISTS ix_notes_student ON notes(student_id, created_at);
"""

DEMO_TEACHER = ("t_demo", "Elif Hanım", "Demo Rehabilitasyon Merkezi")
DEMO_STUDENT = ("s_demo", "Deniz")
DEMO_STUDENT_2 = ("s_demo2", "Ela")  # velisi ve denemesi yok; demoda QR ile canlı kayıt
DEMO_PARENT = ("p_demo", "Ayşe Hanım")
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
    finally:
        conn.close()


# v3.1: eski veritabanlarına eklenen sütunlar (tablo, sütun, tanım)
MIGRATIONS = [
    ("analyses", "dynamic_materials", "TEXT NOT NULL DEFAULT '{}'"),
    ("plans", "materials", "TEXT"),
]


def migrate(conn: sqlite3.Connection) -> None:
    for table, column, ddl in MIGRATIONS:
        cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        if column not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def seed(conn: sqlite3.Connection, settings: Settings) -> None:
    """Idempotent seed. Ortamdan gelen kodları her başlangıçta eşitler."""
    now = now_iso()
    s = settings.session_secret
    with tx(conn):
        conn.execute("INSERT OR IGNORE INTO teachers VALUES (?,?,?)", DEMO_TEACHER)
        for sid, label in (DEMO_STUDENT, DEMO_STUDENT_2):
            conn.execute(
                "INSERT OR IGNORE INTO students (id, teacher_id, label, invite_code) VALUES (?,?,?,NULL)",
                (sid, DEMO_TEACHER[0], label),
            )
        # Önce boşalt: kodlar yer değiştirse de UNIQUE kısıtı çakışmaz.
        conn.execute(
            "UPDATE students SET invite_code = NULL WHERE id IN (?,?)", (DEMO_STUDENT[0], DEMO_STUDENT_2[0])
        )
        conn.execute(
            "UPDATE students SET invite_code = ? WHERE id = ?", (settings.invite_code, DEMO_STUDENT[0])
        )
        conn.execute(
            "UPDATE students SET invite_code = ? WHERE id = ?", (settings.invite_code_2, DEMO_STUDENT_2[0])
        )
        conn.execute(
            "INSERT OR IGNORE INTO parents (id, student_id, name, code_hash, created_at) VALUES (?,?,?,NULL,?)",
            (DEMO_PARENT[0], DEMO_STUDENT[0], DEMO_PARENT[1], now),
        )
        demo_hash = hmac_hash(s, "parent_code", settings.parent_code)
        # Aynı hash'e sahip başka bir veli varsa demo kodu önceliklidir.
        conn.execute("UPDATE parents SET code_hash = NULL WHERE code_hash = ? AND id != ?", (demo_hash, DEMO_PARENT[0]))
        conn.execute("UPDATE parents SET code_hash = ? WHERE id = ?", (demo_hash, DEMO_PARENT[0]))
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
    """Test seed'i: hiçbir koddan erişilemeyen ayrı ilişki (davet kodu ve giriş kodu yok)."""
    conn.execute("INSERT OR IGNORE INTO teachers VALUES ('t_other','Diğer Öğretmen','Diğer Merkez')")
    conn.execute(
        "INSERT OR IGNORE INTO students (id, teacher_id, label, invite_code) VALUES ('s_other','t_other','Ece',NULL)"
    )
    conn.execute(
        "INSERT OR IGNORE INTO parents (id, student_id, name, code_hash, created_at) "
        "VALUES ('p_other','s_other','Diğer Veli',NULL,?)",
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


def reset_db(settings: Settings) -> None:
    """Veritabanı dosyasını silip seed'i yeniden kurar."""
    for suffix in ("", "-wal", "-shm", "-journal"):
        p = Path(str(settings.sqlite_path) + suffix)
        if p.exists():
            p.unlink()
    init_db(settings)
