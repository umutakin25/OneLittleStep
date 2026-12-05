"""Ortak bağımlılıklar: ayarlar, katalog, bağlantı, oturum (v4) ve hız sınırı."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Depends, Request, Response

from .catalog import Catalog
from .config import Settings
from .db import connect
from .errors import ApiError, forbidden, unauthenticated
from .security import hmac_hash, new_id, new_token
from .timeutil import iso, now_iso, parse_iso, utcnow

COOKIE = "ols_session"
PARENT_TTL = timedelta(days=30)
STAFF_TTL = timedelta(days=7)  # öğretmen ve yönetici


def settings_of(request: Request) -> Settings:
    return request.app.state.settings


def catalog_of(request: Request) -> Catalog:
    return request.app.state.catalog


def get_db(request: Request):
    conn = connect(request.app.state.settings.sqlite_path)
    try:
        yield conn
    finally:
        conn.close()


@dataclass
class Session:
    id: str
    role: str  # admin | teacher | parent
    user_id: str
    name: str
    email: str | None
    center_id: str | None
    teacher_id: str | None = None
    parent_id: str | None = None
    student_id: str | None = None


def _session_token_hash(settings: Settings, token: str) -> str:
    return hmac_hash(settings.session_secret, "session", token)


def current_session(request: Request, conn: sqlite3.Connection = Depends(get_db)) -> Session | None:
    """Geçerli oturum: süresi dolmamış, iptal edilmemiş; kullanıcı aktif; veli ise öğrenci bağı açık."""
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    row = conn.execute(
        "SELECT s.id, s.role, s.expires_at, s.revoked_at, u.id AS uid, u.name, u.email, u.center_id, u.status "
        "FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?",
        (_session_token_hash(settings_of(request), token),),
    ).fetchone()
    if row is None or row["revoked_at"] is not None or row["status"] != "active":
        return None
    if parse_iso(row["expires_at"]) <= utcnow():
        return None
    sess = Session(row["id"], row["role"], row["uid"], row["name"], row["email"], row["center_id"])
    if sess.role == "teacher":
        sess.teacher_id = sess.user_id
    elif sess.role == "parent":
        link = conn.execute(
            "SELECT student_id FROM parent_students WHERE parent_id = ? AND removed_at IS NULL "
            "ORDER BY created_at LIMIT 1",
            (sess.user_id,),
        ).fetchone()
        if link is None:  # öğretmen veliyi çıkardı
            return None
        sess.parent_id, sess.student_id = sess.user_id, link["student_id"]
    return sess


def require_session(sess: Session | None = Depends(current_session)) -> Session:
    if sess is None:
        raise unauthenticated()
    return sess


def _require_role(role: str):
    def dep(sess: Session = Depends(require_session)) -> Session:
        if sess.role != role:
            raise forbidden()
        return sess

    return dep


require_admin = _require_role("admin")
require_teacher = _require_role("teacher")
require_parent_any = _require_role("parent")


def require_parent(sess: Session = Depends(require_parent_any), conn: sqlite3.Connection = Depends(get_db)) -> Session:
    """Ön tanıması tamamlanmış veli."""
    if conn.execute("SELECT 1 FROM profiles WHERE parent_id = ? AND student_id = ?",
                    (sess.parent_id, sess.student_id)).fetchone() is None:
        raise ApiError(403, "ONBOARDING_REQUIRED", "Önce kısa ön tanıma formunu doldurun.")
    return sess


def client_ip(request: Request) -> str:
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "unknown")


def too_many(wait: float) -> ApiError:
    return ApiError(429, "RATE_LIMITED", "Çok fazla deneme yapıldı. Lütfen biraz sonra tekrar deneyin.",
                    headers={"Retry-After": str(int(wait))})


def rate_limit(request: Request, bucket: str) -> None:
    wait = request.app.state.rate_limiter.hit(bucket, client_ip(request))
    if wait is not None:
        raise too_many(wait)


def rid(request: Request) -> str:
    return getattr(request.state, "request_id", "-")


# --- Oturum açma / kapama ----------------------------------------------------

def open_session(conn, settings: Settings, request: Request, response: Response, user_id: str, role: str) -> None:
    """Mevcut çerezdeki oturumu kapatır, yenisini açar, son giriş zamanını yazar. İşlem içinde çağrılır."""
    end_current(conn, settings, request)
    token = new_token()
    ttl = PARENT_TTL if role == "parent" else STAFF_TTL
    now = utcnow()
    conn.execute(
        "INSERT INTO sessions (id, token_hash, user_id, role, created_at, expires_at) VALUES (?,?,?,?,?,?)",
        (new_id("ses"), _session_token_hash(settings, token), user_id, role, iso(now), iso(now + ttl)),
    )
    conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (iso(now), user_id))
    conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (iso(now),))
    response.set_cookie(
        COOKIE, token, max_age=int(ttl.total_seconds()), httponly=True, samesite="lax",
        secure=settings.cookie_secure, path="/",
    )


def end_current(conn, settings: Settings, request: Request) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        conn.execute("UPDATE sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
                     (now_iso(), _session_token_hash(settings, token)))


def revoke_user_sessions(conn, user_id: str) -> None:
    conn.execute("UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL", (now_iso(), user_id))
