"""Giriş, davet ve oturum (sözleşme v4).

- E-postaya giden tek kullanımlık 6 haneli kodla giriş (`/auth/request-code`, `/auth/verify-code`).
- İşletme yöneticisi öğretmen, öğretmen veli davet eder; davet kişiye özel ve tek kullanımlıktır.
- Kod ve token düz halleriyle saklanmaz (HMAC); karşılaştırma sabit sürelidir.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response

from . import profile as prof
from .catalog import Catalog
from .config import Settings
from .db import DEMO_ACCOUNTS, normalize_email, tx
from .deps import (
    Session, catalog_of, client_ip, current_session, end_current, get_db, open_session, rate_limit,
    require_admin, require_session, require_teacher, revoke_user_sessions, settings_of, too_many,
)
from .errors import ApiError, not_found, unauthenticated, validation
from .mail import invite_mail, login_code_mail
from .report import week_report
from .schemas import AcceptIn, DemoIn, EmailIn, LabelIn, VerifyIn
from .security import hmac_hash, new_id, new_token
from .timeutil import iso, now_iso, parse_iso, utcnow

router = APIRouter(prefix="/api/v1")

CODE_TTL = timedelta(minutes=10)
CODE_MAX_ATTEMPTS = 5
INVITE_TTL = timedelta(days=7)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def invalid_code() -> ApiError:
    return ApiError(401, "INVALID_CODE", "Kod hatalı ya da süresi dolmuş.")


def invite_invalid() -> ApiError:
    return ApiError(404, "INVITE_INVALID", "Davet bağlantısı geçersiz ya da süresi dolmuş.")


def email_in_use() -> ApiError:
    return ApiError(409, "EMAIL_IN_USE", "Bu e-posta adresi başka bir hesapta kullanılıyor.")


def _email(raw: str) -> str:
    email = normalize_email(raw)
    if not EMAIL_RE.match(email) or len(email) > 254:
        raise validation("Geçerli bir e-posta adresi girin.")
    return email


def code_hash(secret: str, email: str, code: str) -> str:
    """HMAC-SHA256(SESSION_SECRET, email+code)."""
    return hmac.new(secret.encode(), (email + code).encode(), hashlib.sha256).hexdigest()


def _invite_hash(settings: Settings, token: str) -> str:
    return hmac_hash(settings.session_secret, "invite", token)


def _mailer(request: Request):
    return request.app.state.mailer


def _login_user(conn: sqlite3.Connection, email: str):
    """Giriş yapabilecek kullanıcı: aktif; veli ise öğrenci bağı açık."""
    u = conn.execute("SELECT id, role, name, status FROM users WHERE email = ?", (email,)).fetchone()
    if u is None or u["status"] != "active":
        return None
    if u["role"] == "parent" and conn.execute(
        "SELECT 1 FROM parent_students WHERE parent_id = ? AND removed_at IS NULL", (u["id"],)
    ).fetchone() is None:
        return None
    return u


def _auth_ip_limit(request: Request) -> None:
    wait = request.app.state.auth_ip_limiter.hit("auth", client_ip(request))
    if wait is not None:
        raise too_many(wait)


@router.get("/health")
def health(request: Request):
    s = settings_of(request)
    return {"status": "ok", "mode": s.app_mode, "demo_mode": s.demo_mode}


# --- Giriş -----------------------------------------------------------------

@router.post("/auth/request-code", status_code=202)
def request_code(body: EmailIn, request: Request, conn: sqlite3.Connection = Depends(get_db)):
    """Kayıtlı olmayan adres belli edilmez: yanıt her durumda 202."""
    _auth_ip_limit(request)
    email = _email(body.email)
    wait = request.app.state.code_email_limiter.hit("code", email)
    if wait is not None:
        raise too_many(wait)
    s = settings_of(request)
    code = None
    with tx(conn):
        if _login_user(conn, email) is not None:
            code = f"{secrets.randbelow(1_000_000):06d}"
            now = utcnow()
            # Yeni kod eskisini geçersiz kılar.
            conn.execute("UPDATE login_codes SET used_at = ? WHERE email = ? AND used_at IS NULL", (iso(now), email))
            conn.execute(
                "INSERT INTO login_codes (id, email, code_hash, created_at, expires_at, attempts) VALUES (?,?,?,?,?,0)",
                (new_id("lc"), email, code_hash(s.session_secret, email, code), iso(now), iso(now + CODE_TTL)),
            )
    if code is not None:
        _mailer(request).send(login_code_mail(email, code))  # hata kullanıcıya sızmaz
    return {"ok": True}


@router.post("/auth/verify-code")
def verify_code(body: VerifyIn, request: Request, response: Response, conn: sqlite3.Connection = Depends(get_db)):
    _auth_ip_limit(request)
    s = settings_of(request)
    email = normalize_email(body.email)
    code = body.code.strip()
    result = None
    with tx(conn):
        row = conn.execute(
            "SELECT id, code_hash, expires_at, attempts FROM login_codes WHERE email = ? AND used_at IS NULL "
            "ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (email,),
        ).fetchone()
        if row is not None and row["attempts"] < CODE_MAX_ATTEMPTS and parse_iso(row["expires_at"]) > utcnow():
            if hmac.compare_digest(code_hash(s.session_secret, email, code), row["code_hash"]):
                conn.execute("UPDATE login_codes SET used_at = ? WHERE id = ?", (now_iso(), row["id"]))
                user = _login_user(conn, email)
                if user is not None:
                    open_session(conn, s, request, response, user["id"], user["role"])
                    result = {"role": user["role"], "name": user["name"]}
            else:
                conn.execute("UPDATE login_codes SET attempts = attempts + 1 WHERE id = ?", (row["id"],))
    if result is None:
        raise invalid_code()
    return result


@router.post("/auth/demo")
def demo_login(body: DemoIn, request: Request, response: Response, conn: sqlite3.Connection = Depends(get_db)):
    """Sahne yedeği: yalnız DEMO_MODE=true iken; aksi halde 404."""
    s = settings_of(request)
    if not s.demo_mode:
        raise not_found()
    rate_limit(request, "demo")
    with tx(conn):
        u = conn.execute("SELECT id, role, name, status FROM users WHERE id = ?",
                         (DEMO_ACCOUNTS[body.account],)).fetchone()
        if u is None or u["status"] != "active":
            raise not_found()
        open_session(conn, s, request, response, u["id"], u["role"])
    return {"role": u["role"], "name": u["name"]}


@router.get("/session")
def get_session(sess: Session = Depends(require_session)):
    return {"role": sess.role, "name": sess.name, "email": sess.email}


@router.delete("/session", status_code=204)
def logout(request: Request, sess: Session | None = Depends(current_session), conn: sqlite3.Connection = Depends(get_db)):
    if sess is None:
        raise unauthenticated()
    s = settings_of(request)
    with tx(conn):
        conn.execute("UPDATE sessions SET revoked_at = ? WHERE id = ?", (now_iso(), sess.id))
    resp = Response(status_code=204)
    resp.delete_cookie("ols_session", path="/", httponly=True, samesite="lax", secure=s.cookie_secure)
    return resp


@router.get("/test/outbox")
def test_outbox(request: Request):
    """Yalnız APP_MODE=mock; live'da 404."""
    if not settings_of(request).is_mock:
        raise not_found()
    return {"mails": _mailer(request).outbox()}


# --- Davetler ----------------------------------------------------------------

def _invite_status(row) -> str:
    if row["status"] == "pending" and parse_iso(row["expires_at"]) <= utcnow():
        return "expired"
    return row["status"]


def invite_public(row, link: str | None = None) -> dict:
    return {
        "id": row["id"],
        "kind": row["kind"],
        "email": row["email"],
        "student_id": row["student_id"],
        "status": _invite_status(row),
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "link": link,
    }


def _detached_parent(conn, email: str):
    """Adres, hiçbir öğrenciye aktif bağı kalmamış (öğretmenin çıkardığı) bir veliye aitse o kullanıcı."""
    return conn.execute(
        "SELECT u.id FROM users u WHERE u.email = ? AND u.role = 'parent' AND NOT EXISTS "
        "(SELECT 1 FROM parent_students ps WHERE ps.parent_id = u.id AND ps.removed_at IS NULL)",
        (email,),
    ).fetchone()


def _email_blocked(conn, email: str, kind: str) -> bool:
    """Başka hesapta kullanılan adres engellidir. İstisna: bağı kalmamış velinin adresine veli daveti."""
    if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone() is None:
        return False
    return not (kind == "parent" and _detached_parent(conn, email) is not None)


def create_invite(conn, settings: Settings, *, kind: str, center_id: str, email: str,
                  student_id: str | None = None, created_by: str | None = None) -> tuple[dict, str]:
    """İşlem içinde çağrılır. Aynı adrese bekleyen davet varsa iptal edilir. (Invite, link) döner."""
    if _email_blocked(conn, email, kind):
        raise email_in_use()
    conn.execute("UPDATE invites SET status = 'revoked' WHERE email = ? AND status = 'pending'", (email,))
    token = new_token()
    now = utcnow()
    iid = new_id("inv")
    conn.execute(
        "INSERT INTO invites (id, token_hash, kind, center_id, student_id, email, created_by, status, created_at, "
        "expires_at) VALUES (?,?,?,?,?,?,?,'pending',?,?)",
        (iid, _invite_hash(settings, token), kind, center_id, student_id, email, created_by, iso(now),
         iso(now + INVITE_TTL)),
    )
    link = f"{settings.app_public_url}/davet/{token}"
    row = conn.execute("SELECT * FROM invites WHERE id = ?", (iid,)).fetchone()
    return invite_public(row, link), link


def send_invite_mail(mailer, conn, invite: dict, link: str) -> None:
    """Mail hatası kullanıcıya sızmaz; davet yanıtındaki bağlantı elden paylaşılabilir."""
    row = conn.execute(
        "SELECT c.name AS center_name, u.name AS inviter_name, s.label AS student_label FROM invites i "
        "JOIN centers c ON c.id = i.center_id LEFT JOIN users u ON u.id = i.created_by "
        "LEFT JOIN students s ON s.id = i.student_id WHERE i.id = ?",
        (invite["id"],),
    ).fetchone()
    mailer.send(invite_mail(invite["email"], invite["kind"], link, center_name=row["center_name"],
                            teacher_name=row["inviter_name"] or "", student_label=row["student_label"] or ""))


def _pending_invite(conn, settings: Settings, token: str):
    row = conn.execute("SELECT * FROM invites WHERE token_hash = ?", (_invite_hash(settings, token),)).fetchone()
    if row is None or _invite_status(row) != "pending":
        return None
    return row


@router.get("/invites/{token}")
def get_invite(token: str, request: Request, conn: sqlite3.Connection = Depends(get_db)):
    rate_limit(request, "invite")
    row = _pending_invite(conn, settings_of(request), token)
    if row is None:
        raise invite_invalid()
    info = conn.execute(
        "SELECT c.name AS center_name, u.name AS inviter_name, s.label AS student_label FROM invites i "
        "JOIN centers c ON c.id = i.center_id LEFT JOIN users u ON u.id = i.created_by "
        "LEFT JOIN students s ON s.id = i.student_id WHERE i.id = ?",
        (row["id"],),
    ).fetchone()
    return {
        "kind": row["kind"],
        "inviter_name": info["inviter_name"] or "OneLittleStep",
        "center_name": info["center_name"],
        "student_label": info["student_label"] if row["kind"] == "parent" else None,
        "email": row["email"],
    }


@router.post("/invites/{token}/accept", status_code=201)
def accept_invite(token: str, body: AcceptIn, request: Request, response: Response,
                  conn: sqlite3.Connection = Depends(get_db)):
    rate_limit(request, "invite")
    s = settings_of(request)
    name = " ".join(body.name.split())
    if not 1 <= len(name) <= 80:
        raise validation("Ad 1–80 karakter olmalı.")
    with tx(conn):
        row = _pending_invite(conn, s, token)
        if row is None:
            raise invite_invalid()
        email = row["email"]  # davet edilen adres hesabın adresi olur, değiştirilemez
        kind, center_id = row["kind"], row["center_id"]
        if _email_blocked(conn, email, kind):
            raise email_in_use()
        now = now_iso()
        existing = _detached_parent(conn, email) if kind == "parent" else None
        if existing is not None:
            # Çıkarılmış veli: aynı hesap yeni öğrenciye bağlanır, adı güncellenir.
            uid = existing["id"]
            conn.execute("UPDATE users SET name = ?, center_id = ?, status = 'active' WHERE id = ?",
                         (name, center_id, uid))
            conn.execute("UPDATE parents SET name = ?, student_id = ? WHERE id = ?", (name, row["student_id"], uid))
            conn.execute(
                "INSERT INTO parent_students (parent_id, student_id, created_at) VALUES (?,?,?) "
                "ON CONFLICT(parent_id, student_id) DO UPDATE SET removed_at = NULL, created_at = excluded.created_at",
                (uid, row["student_id"], now),
            )
            conn.execute("UPDATE invites SET status = 'accepted', accepted_at = ? WHERE id = ?", (now, row["id"]))
            open_session(conn, s, request, response, uid, kind)
            return {"role": kind, "name": name}
        if kind == "teacher":
            uid = new_id("t")
            cname = conn.execute("SELECT name FROM centers WHERE id = ?", (center_id,)).fetchone()["name"]
            conn.execute("INSERT INTO teachers (id, name, center_name, center_id) VALUES (?,?,?,?)",
                         (uid, name, cname, center_id))
        elif kind == "parent":
            uid = new_id("p")
            conn.execute("INSERT INTO parents (id, student_id, name, created_at) VALUES (?,?,?,?)",
                         (uid, row["student_id"], name, now))
        else:
            uid = new_id("u")
        conn.execute(
            "INSERT INTO users (id, center_id, role, email, name, status, created_at) VALUES (?,?,?,?,?,'active',?)",
            (uid, center_id, kind, email, name, now),
        )
        if kind == "parent":
            conn.execute("INSERT INTO parent_students (parent_id, student_id, created_at) VALUES (?,?,?)",
                         (uid, row["student_id"], now))
        conn.execute("UPDATE invites SET status = 'accepted', accepted_at = ? WHERE id = ?", (now, row["id"]))
        open_session(conn, s, request, response, uid, kind)
    return {"role": kind, "name": name}


# --- Yönetici ------------------------------------------------------------------

@router.get("/admin/teachers")
def admin_teachers(sess: Session = Depends(require_admin), conn: sqlite3.Connection = Depends(get_db)):
    center = conn.execute("SELECT name FROM centers WHERE id = ?", (sess.center_id,)).fetchone()
    teachers = conn.execute(
        "SELECT u.id, u.name, u.email, u.last_login_at, "
        "(SELECT COUNT(*) FROM students st WHERE st.teacher_id = u.id) AS student_count "
        "FROM users u WHERE u.role = 'teacher' AND u.center_id = ? AND u.status = 'active' ORDER BY u.created_at, u.id",
        (sess.center_id,),
    ).fetchall()
    invites = conn.execute(
        "SELECT * FROM invites WHERE kind = 'teacher' AND center_id = ? AND status = 'pending' "
        "ORDER BY created_at DESC, rowid DESC",
        (sess.center_id,),
    ).fetchall()
    return {
        "center_name": center["name"] if center else "",
        "teachers": [
            {"id": t["id"], "name": t["name"], "email": t["email"], "student_count": t["student_count"],
             "last_login_at": t["last_login_at"]}
            for t in teachers
        ],
        "invites": [invite_public(i) for i in invites if _invite_status(i) == "pending"],
    }


@router.post("/admin/invites", status_code=201)
def admin_invite(body: EmailIn, request: Request, sess: Session = Depends(require_admin),
                 conn: sqlite3.Connection = Depends(get_db)):
    email = _email(body.email)
    with tx(conn):
        inv, link = create_invite(conn, settings_of(request), kind="teacher", center_id=sess.center_id,
                                  email=email, created_by=sess.user_id)
    send_invite_mail(_mailer(request), conn, inv, link)
    return inv


@router.delete("/admin/invites/{invite_id}", status_code=204)
def admin_revoke_invite(invite_id: str, sess: Session = Depends(require_admin),
                        conn: sqlite3.Connection = Depends(get_db)):
    with tx(conn):
        cur = conn.execute(
            "UPDATE invites SET status = 'revoked' WHERE id = ? AND kind = 'teacher' AND center_id = ? "
            "AND status = 'pending'",
            (invite_id, sess.center_id),
        )
        if cur.rowcount == 0:
            raise not_found()
    return Response(status_code=204)


@router.delete("/admin/teachers/{teacher_id}", status_code=204)
def admin_deactivate_teacher(teacher_id: str, sess: Session = Depends(require_admin),
                             conn: sqlite3.Connection = Depends(get_db)):
    """Öğretmen pasif olur, oturumları anında kapanır. Öğrencileri işletmede kalır."""
    with tx(conn):
        cur = conn.execute(
            "UPDATE users SET status = 'inactive' WHERE id = ? AND role = 'teacher' AND center_id = ? "
            "AND status = 'active'",
            (teacher_id, sess.center_id),
        )
        if cur.rowcount == 0:
            raise not_found()
        revoke_user_sessions(conn, teacher_id)
    return Response(status_code=204)


# --- Öğretmen: öğrenci ve veli yönetimi -------------------------------------------

def student_public(conn: sqlite3.Connection, cat: Catalog, student_id: str) -> dict:
    """Öğretmen yanıtındaki Student biçimi."""
    st = conn.execute("SELECT id, label FROM students WHERE id = ?", (student_id,)).fetchone()
    parents = conn.execute(
        "SELECT u.id, u.name, u.email FROM parent_students ps JOIN users u ON u.id = ps.parent_id "
        "WHERE ps.student_id = ? AND ps.removed_at IS NULL ORDER BY ps.created_at, u.id",
        (student_id,),
    ).fetchall()
    invites = conn.execute(
        "SELECT * FROM invites WHERE kind = 'parent' AND student_id = ? AND status = 'pending' "
        "ORDER BY created_at DESC, rowid DESC",
        (student_id,),
    ).fetchall()
    p = conn.execute(
        "SELECT pr.answers, pr.completed_at FROM profiles pr JOIN parent_students ps "
        "ON ps.parent_id = pr.parent_id AND ps.student_id = pr.student_id AND ps.removed_at IS NULL "
        "WHERE pr.student_id = ? ORDER BY pr.completed_at DESC, pr.rowid DESC LIMIT 1",
        (student_id,),
    ).fetchone()
    return {
        "id": st["id"],
        "label": st["label"],
        "parents": [dict(r) for r in parents],
        "invites": [invite_public(i) for i in invites if _invite_status(i) == "pending"],
        "profile": prof.build_profile(cat, json.loads(p["answers"]), p["completed_at"]) if p else None,
        "week_report": week_report(conn, cat, st["id"]),
    }


def _my_student(conn, sess: Session, student_id: str):
    st = conn.execute("SELECT id FROM students WHERE id = ? AND teacher_id = ?",
                      (student_id, sess.teacher_id)).fetchone()
    if st is None:
        raise not_found()
    return st


@router.post("/teacher/students", status_code=201)
def create_student(body: LabelIn, request: Request, sess: Session = Depends(require_teacher),
                   conn: sqlite3.Connection = Depends(get_db)):
    label = " ".join(body.label.split())
    if not 1 <= len(label) <= 40:
        raise validation("Öğrenci adı 1–40 karakter olmalı.")
    sid = new_id("s")
    with tx(conn):
        conn.execute("INSERT INTO students (id, teacher_id, label) VALUES (?,?,?)", (sid, sess.teacher_id, label))
    return student_public(conn, catalog_of(request), sid)


@router.post("/teacher/students/{student_id}/invites", status_code=201)
def teacher_invite_parent(student_id: str, body: EmailIn, request: Request,
                          sess: Session = Depends(require_teacher), conn: sqlite3.Connection = Depends(get_db)):
    email = _email(body.email)
    with tx(conn):
        _my_student(conn, sess, student_id)
        inv, link = create_invite(conn, settings_of(request), kind="parent", center_id=sess.center_id,
                                  email=email, student_id=student_id, created_by=sess.user_id)
    send_invite_mail(_mailer(request), conn, inv, link)
    return inv


@router.delete("/teacher/invites/{invite_id}", status_code=204)
def teacher_revoke_invite(invite_id: str, sess: Session = Depends(require_teacher),
                          conn: sqlite3.Connection = Depends(get_db)):
    with tx(conn):
        cur = conn.execute(
            "UPDATE invites SET status = 'revoked' WHERE id = ? AND kind = 'parent' AND status = 'pending' "
            "AND student_id IN (SELECT id FROM students WHERE teacher_id = ?)",
            (invite_id, sess.teacher_id),
        )
        if cur.rowcount == 0:
            raise not_found()
    return Response(status_code=204)


@router.delete("/teacher/students/{student_id}/parents/{parent_id}", status_code=204)
def teacher_remove_parent(student_id: str, parent_id: str, sess: Session = Depends(require_teacher),
                          conn: sqlite3.Connection = Depends(get_db)):
    """Velinin bu öğrenciye erişimi ve oturumları anında kapanır."""
    with tx(conn):
        _my_student(conn, sess, student_id)
        cur = conn.execute(
            "UPDATE parent_students SET removed_at = ? WHERE parent_id = ? AND student_id = ? AND removed_at IS NULL",
            (now_iso(), parent_id, student_id),
        )
        if cur.rowcount == 0:
            raise not_found()
        revoke_user_sessions(conn, parent_id)
    return Response(status_code=204)
