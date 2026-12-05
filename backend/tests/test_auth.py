"""Sözleşme v4: e-postalı giriş, davet ve oturum."""
from __future__ import annotations

import logging
import sqlite3

import pytest

from conftest import (
    ADMIN_EMAIL, OTHER_ADMIN_EMAIL, OTHER_TEACHER_EMAIL, PARENT_EMAIL, TEACHER_EMAIL, _client, last_mail,
    logged_in, login, make_settings, reset_auth_limits,
)
from app.main import create_app

API = "/api/v1"


def request_code(c, email):
    return c.post(f"{API}/auth/request-code", json={"email": email})


def verify(c, email, code):
    return c.post(f"{API}/auth/verify-code", json={"email": email, "code": code})


def db(app):
    conn = sqlite3.connect(app.state.settings.sqlite_path)
    conn.row_factory = sqlite3.Row
    return conn


def token_of(link: str) -> str:
    return link.rsplit("/", 1)[1]


def is_invalid_code(r):
    return r.status_code == 401 and r.json()["error"]["code"] == "INVALID_CODE"


# --- Kod akışı --------------------------------------------------------------------

def test_code_login_success_and_session(app, anon):
    r = request_code(anon, "  ELIF@Demo.Test ")  # küçük harf + kırpma
    assert r.status_code == 202 and r.json() == {"ok": True}
    m = last_mail(app, TEACHER_EMAIL, "login_code")
    assert m["subject"] == "OneLittleStep giriş kodunuz" and len(m["code"]) == 6 and m["code"].isdigit()
    r = verify(anon, "Elif@demo.test", m["code"])
    assert r.status_code == 200 and r.json() == {"role": "teacher", "name": "Elif Hanım"}
    assert anon.get(f"{API}/session").json() == {"role": "teacher", "name": "Elif Hanım", "email": TEACHER_EMAIL}
    assert anon.get(f"{API}/teacher/dashboard").status_code == 200


def test_code_stored_only_as_hash(app, anon):
    request_code(anon, PARENT_EMAIL)
    code = last_mail(app, PARENT_EMAIL, "login_code")["code"]
    dump = "\n".join(db(app).iterdump())
    assert f"'{code}'" not in dump and PARENT_EMAIL + code not in dump


def test_wrong_code(app, anon):
    request_code(anon, PARENT_EMAIL)
    code = last_mail(app, PARENT_EMAIL, "login_code")["code"]
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    assert is_invalid_code(verify(anon, PARENT_EMAIL, wrong))
    assert verify(anon, PARENT_EMAIL, code).status_code == 200  # tek yanlış kodu yakmaz


def test_expired_code(app, anon):
    request_code(anon, PARENT_EMAIL)
    code = last_mail(app, PARENT_EMAIL, "login_code")["code"]
    conn = db(app)
    conn.execute("UPDATE login_codes SET expires_at = '2000-01-01T00:00:00Z'"); conn.commit()
    assert is_invalid_code(verify(anon, PARENT_EMAIL, code))


def test_five_wrong_attempts_burn_code(app, anon):
    request_code(anon, PARENT_EMAIL)
    code = last_mail(app, PARENT_EMAIL, "login_code")["code"]
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    for _ in range(5):
        reset_auth_limits(app)
        assert is_invalid_code(verify(anon, PARENT_EMAIL, wrong))
    reset_auth_limits(app)
    assert is_invalid_code(verify(anon, PARENT_EMAIL, code))  # doğru kod da artık geçmez


def test_code_single_use(app, anon):
    request_code(anon, PARENT_EMAIL)
    code = last_mail(app, PARENT_EMAIL, "login_code")["code"]
    assert verify(anon, PARENT_EMAIL, code).status_code == 200
    c2 = _client(app)
    assert is_invalid_code(verify(c2, PARENT_EMAIL, code))


def test_new_code_invalidates_old(app, anon):
    request_code(anon, PARENT_EMAIL)
    old = last_mail(app, PARENT_EMAIL, "login_code")["code"]
    request_code(anon, PARENT_EMAIL)
    new = last_mail(app, PARENT_EMAIL, "login_code")["code"]
    if old != new:
        assert is_invalid_code(verify(anon, PARENT_EMAIL, old))
    assert verify(anon, PARENT_EMAIL, new).status_code == 200


def test_unknown_email_gets_202_and_no_mail(app, anon):
    before = len(app.state.mailer.outbox())
    r = request_code(anon, "kimse@ornek.test")
    assert r.status_code == 202 and r.json() == {"ok": True}
    assert len(app.state.mailer.outbox()) == before
    assert is_invalid_code(verify(anon, "kimse@ornek.test", "123456"))


def test_invalid_email_format_is_422(anon):
    assert request_code(anon, "eposta-degil").status_code == 422


def test_rate_limit_per_email(app, anon):
    codes = [request_code(anon, PARENT_EMAIL).status_code for _ in range(4)]
    assert codes == [202, 202, 202, 429]
    r = request_code(anon, PARENT_EMAIL)
    assert r.json()["error"]["code"] == "RATE_LIMITED" and int(r.headers["Retry-After"]) > 0
    # kayıtsız adres de aynı şekilde sınırlanır (adres varlığı belli edilmez)
    codes = [request_code(anon, "kimse@ornek.test").status_code for _ in range(4)]
    assert codes[-1] == 429


def test_rate_limit_per_ip_default_60(app, anon):
    codes = [request_code(anon, f"kisi{i}@ornek.test").status_code for i in range(61)]
    assert codes[:60] == [202] * 60 and codes[60] == 429
    r = verify(anon, PARENT_EMAIL, "000000")  # aynı IP kovası
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_rate_limit_per_ip_configurable(tmp_path):
    app = create_app(make_settings(tmp_path, AUTH_IP_LIMIT="5"))
    c = _client(app)
    codes = [request_code(c, f"kisi{i}@ornek.test").status_code for i in range(6)]
    assert codes == [202] * 5 + [429]


# --- Oturum ------------------------------------------------------------------------

def test_session_endpoints(app, anon):
    assert anon.get(f"{API}/session").status_code == 401
    assert anon.delete(f"{API}/session").status_code == 401
    login(app, anon, ADMIN_EMAIL)
    assert anon.get(f"{API}/session").json() == {"role": "admin", "name": "Merkez Yöneticisi", "email": ADMIN_EMAIL}
    assert anon.delete(f"{API}/session").status_code == 204
    assert anon.get(f"{API}/session").status_code == 401


def test_session_cookie_holds_only_random_token(app, anon):
    login(app, anon, PARENT_EMAIL)
    token = anon.cookies.get("ols_session")
    assert token and len(token) >= 40
    dump = "\n".join(db(app).iterdump())
    assert token not in dump


# --- Demo girişi ve test outbox'ı ---------------------------------------------------

def test_demo_login_disabled_is_404(anon):
    r = anon.post(f"{API}/auth/demo", json={"account": "teacher"})
    assert r.status_code == 404


@pytest.mark.parametrize("account, role, name", [
    ("admin", "admin", "Merkez Yöneticisi"), ("teacher", "teacher", "Elif Hanım"), ("parent", "parent", "Ayşe Hanım"),
])
def test_demo_login_enabled(tmp_path, account, role, name):
    app = create_app(make_settings(tmp_path, DEMO_MODE="true"))
    c = _client(app)
    assert c.get(f"{API}/health").json()["demo_mode"] is True
    r = c.post(f"{API}/auth/demo", json={"account": account})
    assert r.status_code == 200 and r.json() == {"role": role, "name": name}
    assert c.get(f"{API}/session").json()["role"] == role
    assert c.post(f"{API}/auth/demo", json={"account": "other"}).status_code == 422


def test_outbox_mock_only(tmp_path, anon):
    assert anon.get(f"{API}/test/outbox").status_code == 200
    live = create_app(make_settings(tmp_path, APP_MODE="live", OPENROUTER_API_KEY="k", GLIMMER_MODEL="g",
                                    SPARK_MODEL="s"))
    c = _client(live)
    assert c.get(f"{API}/test/outbox").status_code == 404


def test_outbox_shape(app, anon):
    request_code(anon, PARENT_EMAIL)
    mails = anon.get(f"{API}/test/outbox").json()["mails"]
    assert set(mails[0]) == {"to", "subject", "kind", "code", "link", "created_at"}
    assert mails[0]["to"] == PARENT_EMAIL and mails[0]["kind"] == "login_code"


# --- Davetler -----------------------------------------------------------------------

def test_admin_invites_teacher_end_to_end(app, admin):
    r = admin.post(f"{API}/admin/invites", json={"email": "Yeni.Ogretmen@Ornek.test"})
    assert r.status_code == 201
    inv = r.json()
    assert set(inv) == {"id", "kind", "email", "student_id", "status", "created_at", "expires_at", "link"}
    assert (inv["kind"], inv["email"], inv["student_id"], inv["status"]) == (
        "teacher", "yeni.ogretmen@ornek.test", None, "pending")
    assert inv["link"].startswith("http://localhost:5173/davet/")
    mail = last_mail(app, "yeni.ogretmen@ornek.test", "invite_teacher")
    assert mail["link"] == inv["link"] and "Demo Rehabilitasyon Merkezi" in mail["subject"]

    lst = admin.get(f"{API}/admin/teachers").json()
    assert lst["center_name"] == "Demo Rehabilitasyon Merkezi"
    assert [i["id"] for i in lst["invites"]] == [inv["id"]] and lst["invites"][0]["link"] is None
    elif_ = next(t for t in lst["teachers"] if t["email"] == TEACHER_EMAIL)
    assert set(elif_) == {"id", "name", "email", "student_count", "last_login_at"} and elif_["student_count"] == 2

    token = token_of(inv["link"])
    c = _client(app)
    info = c.get(f"{API}/invites/{token}").json()
    assert info == {"kind": "teacher", "inviter_name": "Merkez Yöneticisi",
                    "center_name": "Demo Rehabilitasyon Merkezi", "student_label": None,
                    "email": "yeni.ogretmen@ornek.test"}
    r = c.post(f"{API}/invites/{token}/accept", json={"name": "  Yeni   Öğretmen "})
    assert r.status_code == 201 and r.json() == {"role": "teacher", "name": "Yeni Öğretmen"}
    assert "Max-Age=604800" in r.headers["set-cookie"]
    d = c.get(f"{API}/teacher/dashboard").json()
    assert d["teacher_name"] == "Yeni Öğretmen" and d["center_name"] == "Demo Rehabilitasyon Merkezi"
    assert d["students"] == []
    # kabulden sonra: davet listede yok, öğretmen listede var
    lst = admin.get(f"{API}/admin/teachers").json()
    assert lst["invites"] == [] and any(t["name"] == "Yeni Öğretmen" for t in lst["teachers"])
    # e-postayla tekrar giriş
    c2 = logged_in(app, "yeni.ogretmen@ornek.test")
    assert c2.get(f"{API}/session").json()["role"] == "teacher"


def test_teacher_invites_parent_end_to_end(app, teacher):
    r = teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": "ela.anne@ornek.test"})
    assert r.status_code == 201
    inv = r.json()
    assert (inv["kind"], inv["student_id"]) == ("parent", "s_demo2")
    mail = last_mail(app, "ela.anne@ornek.test", "invite_parent")
    assert mail["subject"] == "Elif Hanım sizi Ela için OneLittleStep'e davet etti"
    ela = next(s for s in teacher.get(f"{API}/teacher/dashboard").json()["students"] if s["id"] == "s_demo2")
    assert [i["id"] for i in ela["invites"]] == [inv["id"]]

    token = token_of(inv["link"])
    c = _client(app)
    assert c.get(f"{API}/invites/{token}").json()["student_label"] == "Ela"
    r = c.post(f"{API}/invites/{token}/accept", json={"name": "Ela'nın Annesi"})
    assert r.status_code == 201 and r.json()["role"] == "parent"
    assert "Max-Age=2592000" in r.headers["set-cookie"]
    h = c.get(f"{API}/parent/home").json()
    assert h["student"] == {"id": "s_demo2", "label": "Ela"} and h["onboarding_completed"] is False
    ela = next(s for s in teacher.get(f"{API}/teacher/dashboard").json()["students"] if s["id"] == "s_demo2")
    assert ela["invites"] == [] and [p["email"] for p in ela["parents"]] == ["ela.anne@ornek.test"]


def test_invite_twice_accept_is_404(app, teacher):
    token = token_of(teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": "a@ornek.test"})
                     .json()["link"])
    c = _client(app)
    assert c.post(f"{API}/invites/{token}/accept", json={"name": "A"}).status_code == 201
    for r in (c.get(f"{API}/invites/{token}"), _client(app).post(f"{API}/invites/{token}/accept", json={"name": "B"})):
        assert r.status_code == 404 and r.json()["error"]["code"] == "INVITE_INVALID"


def test_invite_expired_is_404(app, teacher):
    inv = teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": "a@ornek.test"}).json()
    conn = db(app)
    conn.execute("UPDATE invites SET expires_at = '2000-01-01T00:00:00Z' WHERE id = ?", (inv["id"],)); conn.commit()
    c = _client(app)
    for r in (c.get(f"{API}/invites/{token_of(inv['link'])}"),
              c.post(f"{API}/invites/{token_of(inv['link'])}/accept", json={"name": "A"})):
        assert r.status_code == 404 and r.json()["error"]["code"] == "INVITE_INVALID"
    ela = next(s for s in teacher.get(f"{API}/teacher/dashboard").json()["students"] if s["id"] == "s_demo2")
    assert ela["invites"] == []  # süresi dolan bekleyen listesinde görünmez


def test_invite_revoked_is_404(app, teacher, admin):
    inv = teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": "a@ornek.test"}).json()
    assert teacher.delete(f"{API}/teacher/invites/{inv['id']}").status_code == 204
    assert teacher.delete(f"{API}/teacher/invites/{inv['id']}").status_code == 404
    r = _client(app).post(f"{API}/invites/{token_of(inv['link'])}/accept", json={"name": "A"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "INVITE_INVALID"
    tinv = admin.post(f"{API}/admin/invites", json={"email": "t@ornek.test"}).json()
    assert admin.delete(f"{API}/admin/invites/{tinv['id']}").status_code == 204
    assert _client(app).get(f"{API}/invites/{token_of(tinv['link'])}").status_code == 404


def test_garbage_token_is_404(anon):
    r = anon.get(f"{API}/invites/yok-boyle-bir-token")
    assert r.status_code == 404 and r.json()["error"]["code"] == "INVITE_INVALID"


def test_new_invite_revokes_pending_to_same_email(app, teacher):
    first = teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": "a@ornek.test"}).json()
    second = teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": "A@ornek.test"}).json()
    assert _client(app).get(f"{API}/invites/{token_of(first['link'])}").status_code == 404
    assert _client(app).get(f"{API}/invites/{token_of(second['link'])}").status_code == 200


@pytest.mark.parametrize("email", [PARENT_EMAIL, TEACHER_EMAIL, " AYSE@demo.test "])
def test_email_in_use_is_409(teacher, admin, email):
    for r in (teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": email}),
              admin.post(f"{API}/admin/invites", json={"email": email})):
        assert r.status_code == 409 and r.json()["error"]["code"] == "EMAIL_IN_USE"


def test_email_used_between_invite_and_accept_is_409(app, teacher, admin):
    """İki farklı davet aynı adrese: ilk kabulden sonra ikincisi iptal edilmiş olur (yenisi eskisini iptal eder)."""
    t1 = teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": "x@ornek.test"}).json()
    conn = db(app)  # davet ile kabul arasında adres başka hesaba geçti (doğrudan)
    conn.execute("INSERT INTO users (id, center_id, role, email, name, status, created_at) "
                 "VALUES ('u_x','c_demo','admin','x@ornek.test','X','active','2026-01-01T00:00:00Z')")
    conn.commit()
    r = _client(app).post(f"{API}/invites/{token_of(t1['link'])}/accept", json={"name": "X"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "EMAIL_IN_USE"


def test_invite_token_not_stored(app, teacher):
    inv = teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": "a@ornek.test"}).json()
    assert token_of(inv["link"]) not in "\n".join(db(app).iterdump())


def test_accept_name_validation(app, teacher):
    inv = teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": "a@ornek.test"}).json()
    c = _client(app)
    assert c.post(f"{API}/invites/{token_of(inv['link'])}/accept", json={"name": "   "}).status_code == 422
    assert c.post(f"{API}/invites/{token_of(inv['link'])}/accept", json={"name": "a" * 81}).status_code == 422
    assert c.get(f"{API}/invites/{token_of(inv['link'])}").status_code == 200  # davet tükenmedi


# --- Öğrenci oluşturma ------------------------------------------------------------

def test_teacher_creates_student(teacher):
    r = teacher.post(f"{API}/teacher/students", json={"label": "  Mert  "})
    assert r.status_code == 201
    st = r.json()
    assert st["label"] == "Mert" and st["parents"] == [] and st["invites"] == [] and st["profile"] is None
    assert st["week_report"]["total"] == 0
    ids = [s["id"] for s in teacher.get(f"{API}/teacher/dashboard").json()["students"]]
    assert st["id"] in ids
    assert teacher.post(f"{API}/teacher/students", json={"label": "   "}).status_code == 422
    assert teacher.post(f"{API}/teacher/students", json={"label": "a" * 41}).status_code == 422


# --- Yetki zinciri ------------------------------------------------------------------

def test_other_center_and_teacher_hidden(app, admin, teacher):
    other_admin = logged_in(app, OTHER_ADMIN_EMAIL)
    other_teacher = logged_in(app, OTHER_TEACHER_EMAIL)
    # yönetici: başka işletmenin öğretmeni ve daveti 404, listede görünmez
    assert admin.delete(f"{API}/admin/teachers/t_other").status_code == 404
    oinv = other_admin.post(f"{API}/admin/invites", json={"email": "o@ornek.test"}).json()
    assert admin.delete(f"{API}/admin/invites/{oinv['id']}").status_code == 404
    lst = admin.get(f"{API}/admin/teachers").json()
    assert all(t["id"] != "t_other" for t in lst["teachers"]) and lst["invites"] == []
    assert [t["id"] for t in other_admin.get(f"{API}/admin/teachers").json()["teachers"]] == ["t_other"]
    # öğretmen: başka öğretmenin öğrencisi, velisi ve daveti 404
    assert teacher.post(f"{API}/teacher/students/s_other/invites", json={"email": "z@ornek.test"}).status_code == 404
    assert teacher.delete(f"{API}/teacher/students/s_other/parents/p_other").status_code == 404
    pinv = other_teacher.post(f"{API}/teacher/students/s_other/invites", json={"email": "z@ornek.test"}).json()
    assert teacher.delete(f"{API}/teacher/invites/{pinv['id']}").status_code == 404
    assert [s["id"] for s in other_teacher.get(f"{API}/teacher/dashboard").json()["students"]] == ["s_other"]
    # aynı işletmede olsa da başka öğretmenin öğrencisi 404
    new_t = teacher.post(f"{API}/teacher/students", json={"label": "Kendi"}).json()
    yeni = _client(app)
    tok = token_of(admin.post(f"{API}/admin/invites", json={"email": "t2@ornek.test"}).json()["link"])
    yeni.post(f"{API}/invites/{tok}/accept", json={"name": "T2"})
    assert yeni.post(f"{API}/teacher/students/{new_t['id']}/invites", json={"email": "q@ornek.test"}).status_code == 404


def test_deactivated_teacher_gets_401(app, admin, teacher):
    assert teacher.get(f"{API}/teacher/dashboard").status_code == 200
    assert admin.delete(f"{API}/admin/teachers/t_demo").status_code == 204
    r = teacher.get(f"{API}/teacher/dashboard")
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"
    assert admin.delete(f"{API}/admin/teachers/t_demo").status_code == 404  # zaten pasif
    assert all(t["id"] != "t_demo" for t in admin.get(f"{API}/admin/teachers").json()["teachers"])
    # pasif öğretmene kod gitmez, giriş yapamaz
    c = _client(app)
    before = len(app.state.mailer.outbox())
    assert request_code(c, TEACHER_EMAIL).status_code == 202
    assert len(app.state.mailer.outbox()) == before
    # öğrencileri işletmede kalır
    conn = db(app)
    assert conn.execute("SELECT COUNT(*) FROM students WHERE teacher_id = 't_demo'").fetchone()[0] == 2


def test_removed_parent_gets_401(app, parent, teacher):
    assert parent.get(f"{API}/parent/home").status_code == 200
    assert teacher.delete(f"{API}/teacher/students/s_demo/parents/p_demo").status_code == 204
    r = parent.get(f"{API}/parent/home")
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"
    assert teacher.delete(f"{API}/teacher/students/s_demo/parents/p_demo").status_code == 404
    deniz = next(s for s in teacher.get(f"{API}/teacher/dashboard").json()["students"] if s["id"] == "s_demo")
    assert deniz["parents"] == []
    c = _client(app)
    before = len(app.state.mailer.outbox())
    request_code(c, PARENT_EMAIL)
    assert len(app.state.mailer.outbox()) == before  # çıkarılan veliye kod gitmez


# --- Çıkarılan velinin yeniden daveti (c0dc4bf) ---------------------------------------

def test_removed_parent_can_be_reinvited_to_new_student(app, parent, teacher):
    assert teacher.delete(f"{API}/teacher/students/s_demo/parents/p_demo").status_code == 204
    r = teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": " AYSE@demo.test "})
    assert r.status_code == 201 and r.json()["email"] == PARENT_EMAIL
    c = _client(app)
    assert c.get(f"{API}/invites/{token_of(r.json()['link'])}").json()["student_label"] == "Ela"
    r = c.post(f"{API}/invites/{token_of(r.json()['link'])}/accept", json={"name": "Ayşe Yılmaz"})
    assert r.status_code == 201 and r.json() == {"role": "parent", "name": "Ayşe Yılmaz"}
    conn = db(app)
    assert conn.execute("SELECT COUNT(*) FROM users WHERE email = ?", (PARENT_EMAIL,)).fetchone()[0] == 1
    assert conn.execute("SELECT id, name FROM users WHERE email = ?", (PARENT_EMAIL,)).fetchone()[:] == (
        "p_demo", "Ayşe Yılmaz")
    # aynı hesap yeni öğrenciye bağlı; eski çocuğun ön tanıması yeni çocuğa taşınmaz
    h = c.get(f"{API}/parent/home").json()
    assert h["student"] == {"id": "s_demo2", "label": "Ela"} and h["parent_name"] == "Ayşe Yılmaz"
    assert h["onboarding_completed"] is False
    assert c.get(f"{API}/materials").json()["error"]["code"] == "ONBOARDING_REQUIRED"
    # eski öğrencinin denemeleri yeni bağla görünmez
    assert c.get(f"{API}/parent/onboarding").json()["answers"] == {}
    studs = {s["id"]: s for s in teacher.get(f"{API}/teacher/dashboard").json()["students"]}
    assert studs["s_demo"]["parents"] == [] and [p["id"] for p in studs["s_demo2"]["parents"]] == ["p_demo"]
    # e-postayla tekrar giriş yapabilir
    assert login(app, _client(app), PARENT_EMAIL)["role"] == "parent"


def test_removed_parent_reinvited_to_same_student(app, parent, teacher):
    teacher.delete(f"{API}/teacher/students/s_demo/parents/p_demo")
    inv = teacher.post(f"{API}/teacher/students/s_demo/invites", json={"email": PARENT_EMAIL}).json()
    c = _client(app)
    assert c.post(f"{API}/invites/{token_of(inv['link'])}/accept", json={"name": "Ayşe Hanım"}).status_code == 201
    h = c.get(f"{API}/parent/home").json()
    assert h["student"]["id"] == "s_demo" and h["onboarding_completed"] is True  # aynı çocuk, profil geçerli
    conn = db(app)
    assert conn.execute("SELECT COUNT(*) FROM parent_students WHERE parent_id = 'p_demo' AND removed_at IS NULL"
                        ).fetchone()[0] == 1


def test_reinvite_exception_is_parent_only(app, parent, teacher, admin):
    # aktif bağı olan veli → 409
    r = teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": PARENT_EMAIL})
    assert r.status_code == 409 and r.json()["error"]["code"] == "EMAIL_IN_USE"
    teacher.delete(f"{API}/teacher/students/s_demo/parents/p_demo")
    # bağı kalmamış velinin adresine öğretmen daveti yine 409
    r = admin.post(f"{API}/admin/invites", json={"email": PARENT_EMAIL})
    assert r.status_code == 409 and r.json()["error"]["code"] == "EMAIL_IN_USE"
    # öğretmen ya da yönetici adresine veli daveti 409
    for email in (TEACHER_EMAIL, ADMIN_EMAIL):
        r = teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": email})
        assert r.status_code == 409


def test_reinvite_after_relink_is_409_again(app, parent, teacher):
    teacher.delete(f"{API}/teacher/students/s_demo/parents/p_demo")
    first = teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": PARENT_EMAIL}).json()
    second_student = teacher.post(f"{API}/teacher/students", json={"label": "Mert"}).json()["id"]
    second = teacher.post(f"{API}/teacher/students/{second_student}/invites", json={"email": PARENT_EMAIL}).json()
    # yenisi eskisini iptal etti
    assert _client(app).post(f"{API}/invites/{token_of(first['link'])}/accept", json={"name": "A"}).status_code == 404
    assert _client(app).post(f"{API}/invites/{token_of(second['link'])}/accept", json={"name": "A"}).status_code == 201
    # artık aktif bağı var: yeni davet 409 (aynı anda tek aktif öğrenci)
    r = teacher.post(f"{API}/teacher/students/s_demo2/invites", json={"email": PARENT_EMAIL})
    assert r.status_code == 409


# --- Mail ------------------------------------------------------------------------

def test_mail_failure_does_not_leak(app, anon, admin, caplog):
    class Broken:
        def send(self, mail):
            from app.mail import log
            log.warning("mail mode=resend kind=%s error=mail_error", mail.kind)
            return False

        def outbox(self):
            return []

        def close(self):
            pass

    app.state.mailer = Broken()
    reset_auth_limits(app)
    assert request_code(anon, PARENT_EMAIL).status_code == 202
    r = admin.post(f"{API}/admin/invites", json={"email": "m@ornek.test"})
    assert r.status_code == 201 and r.json()["link"]  # bağlantı elden paylaşılabilir


def test_resend_mailer_errors_are_swallowed_and_logged_without_code(monkeypatch, caplog):
    import httpx
    from app.mail import ResendMailer, invite_mail, login_code_mail

    def boom(*a, **k):
        raise httpx.ConnectError("yok")

    m = ResendMailer("re_test", "OneLittleStep <giris@ornek.test>")
    monkeypatch.setattr(m._http, "post", boom)
    with caplog.at_level(logging.INFO, logger="ols.mail"):
        assert m.send(login_code_mail("a@ornek.test", "654321")) is False
        assert m.send(invite_mail("a@ornek.test", "teacher", "http://x/davet/GIZLITOKEN", center_name="M")) is False
    text = caplog.text
    assert "mail_error" in text and "654321" not in text and "GIZLITOKEN" not in text and "re_test" not in text


def test_resend_mailer_request_shape(monkeypatch):
    from app.mail import ResendMailer, login_code_mail
    seen = {}

    class R:
        status_code = 200

    def post(url, headers, json):
        seen.update(url=url, headers=headers, json=json)
        return R()

    m = ResendMailer("re_test", "OneLittleStep <giris@ornek.test>")
    monkeypatch.setattr(m._http, "post", post)
    assert m.send(login_code_mail("a@ornek.test", "123456")) is True
    assert seen["url"] == "https://api.resend.com/emails"
    assert seen["headers"]["Authorization"] == "Bearer re_test"
    assert seen["json"] == {"from": "OneLittleStep <giris@ornek.test>", "to": ["a@ornek.test"],
                            "subject": "OneLittleStep giriş kodunuz",
                            "text": "OneLittleStep giriş kodunuz: 123456. 10 dakika geçerlidir."}


# --- Ayarlar ---------------------------------------------------------------------

LIVE = {"APP_MODE": "live", "OPENROUTER_API_KEY": "k", "GLIMMER_MODEL": "g", "SPARK_MODEL": "s",
        "SESSION_SECRET": "x", "APP_ORIGIN": "https://app.ornek.test,http://localhost:8000"}


def test_config_v4():
    from app.config import ConfigError, load_settings
    s = load_settings(dict(LIVE))
    assert (s.mail_mode, s.demo_mode, s.app_public_url) == ("console", False, "https://app.ornek.test")
    assert load_settings(dict(LIVE, APP_PUBLIC_URL="https://x.test/")).app_public_url == "https://x.test"
    with pytest.raises(ConfigError) as e:
        load_settings(dict(LIVE, MAIL_MODE="resend"))
    assert "RESEND_API_KEY" in str(e.value) and "MAIL_FROM" in str(e.value)
    s = load_settings(dict(LIVE, MAIL_MODE="resend", RESEND_API_KEY="re_x", MAIL_FROM="a <b@c.test>"))
    assert s.mail_mode == "resend"
    # mock modda dış ağ yok: resend console'a düşer
    s = load_settings({"APP_MODE": "mock", "MAIL_MODE": "resend", "RESEND_API_KEY": "re_x", "MAIL_FROM": "a@b.test"})
    assert s.mail_mode == "console"
    with pytest.raises(ConfigError):
        load_settings(dict(LIVE, MAIL_MODE="smtp"))
    assert load_settings(dict(LIVE)).auth_ip_limit == 60
    assert load_settings(dict(LIVE, AUTH_IP_LIMIT="200")).auth_ip_limit == 200
    for bad in ("x", "0"):
        with pytest.raises(ConfigError):
            load_settings(dict(LIVE, AUTH_IP_LIMIT=bad))
    # eski kod ayarları artık gerekmez
    assert not hasattr(load_settings(dict(LIVE)), "teacher_code")


# --- CLI ve taşıma -------------------------------------------------------------------

def test_cli_create_center(tmp_path, monkeypatch, capsys):
    from app import cli
    st = make_settings(tmp_path)
    monkeypatch.setattr(cli, "load_settings", lambda: st)
    assert cli.main(["create-center", "--name", "Yeni Merkez", "--admin-email", "Patron@Ornek.test"]) == 0
    out = capsys.readouterr().out
    link = next(w for w in out.split() if "/davet/" in w)
    app = create_app(st)
    c = _client(app)
    info = c.get(f"{API}/invites/{token_of(link)}").json()
    assert (info["kind"], info["center_name"], info["email"]) == ("admin", "Yeni Merkez", "patron@ornek.test")
    assert c.post(f"{API}/invites/{token_of(link)}/accept", json={"name": "Patron"}).json()["role"] == "admin"
    lst = c.get(f"{API}/admin/teachers").json()
    assert lst == {"center_name": "Yeni Merkez", "teachers": [], "invites": []}
    assert cli.main(["create-center", "--name", "X", "--admin-email", "patron@ornek.test"]) == 1  # EMAIL_IN_USE


V3_SCHEMA = """
CREATE TABLE teachers (id TEXT PRIMARY KEY, name TEXT NOT NULL, center_name TEXT NOT NULL);
CREATE TABLE students (id TEXT PRIMARY KEY, teacher_id TEXT NOT NULL REFERENCES teachers(id), label TEXT NOT NULL,
  invite_code TEXT UNIQUE);
CREATE TABLE parents (id TEXT PRIMARY KEY, student_id TEXT NOT NULL REFERENCES students(id), name TEXT NOT NULL,
  code_hash TEXT UNIQUE, created_at TEXT NOT NULL);
CREATE TABLE sessions (id TEXT PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE,
  role TEXT NOT NULL CHECK (role IN ('teacher','parent')), teacher_id TEXT REFERENCES teachers(id) ON DELETE CASCADE,
  parent_id TEXT REFERENCES parents(id) ON DELETE CASCADE, created_at TEXT NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE profiles (parent_id TEXT PRIMARY KEY REFERENCES parents(id) ON DELETE CASCADE,
  student_id TEXT NOT NULL REFERENCES students(id), answers TEXT NOT NULL, completed_at TEXT NOT NULL);
INSERT INTO teachers VALUES ('t_demo','Elif Hanım','Demo Rehabilitasyon Merkezi');
INSERT INTO teachers VALUES ('t_x','Eski Öğretmen','Eski Merkez');
INSERT INTO students VALUES ('s_demo','t_demo','Deniz','DENIZ2026');
INSERT INTO students VALUES ('s_x','t_x','Eski Öğrenci','ESKI');
INSERT INTO parents VALUES ('p_demo','s_demo','Ayşe Hanım','h1','2026-01-01T00:00:00Z');
INSERT INTO parents VALUES ('p_x','s_x','Eski Veli','h2','2026-01-01T00:00:00Z');
INSERT INTO sessions VALUES ('ses_x','th','parent',NULL,'p_x','2026-01-01T00:00:00Z','2099-01-01T00:00:00Z');
INSERT INTO profiles VALUES ('p_x','s_x','{}','2026-01-01T00:00:00Z');
"""


def test_migration_from_v3_db(tmp_path):
    st = make_settings(tmp_path)
    conn = sqlite3.connect(st.sqlite_path); conn.executescript(V3_SCHEMA); conn.close()
    app = create_app(st)
    c = _client(app)  # başlangıçta şema + seed + taşıma
    conn = db(app)
    users = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM users")}
    assert users["t_demo"]["email"] == TEACHER_EMAIL and users["p_demo"]["email"] == PARENT_EMAIL
    assert users["t_x"]["role"] == "teacher" and users["t_x"]["email"] is None
    assert users["p_x"]["role"] == "parent" and users["p_x"]["email"] is None
    t_x_center = conn.execute("SELECT c.name FROM teachers t JOIN centers c ON c.id = t.center_id "
                              "WHERE t.id = 't_x'").fetchone()[0]
    assert t_x_center == "Eski Merkez"
    assert conn.execute("SELECT center_id FROM teachers WHERE id = 't_demo'").fetchone()[0] == "c_demo"
    assert conn.execute("SELECT student_id FROM parent_students WHERE parent_id = 'p_x'").fetchone()[0] == "s_x"
    assert conn.execute("SELECT COUNT(*) FROM profiles WHERE parent_id = 'p_x'").fetchone()[0] == 1
    assert "user_id" in {r[1] for r in conn.execute("PRAGMA table_info(sessions)")}
    assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0  # eski oturumlar geçersiz
    # taşınan demo hesaplarıyla e-posta girişi çalışır
    assert login(app, c, PARENT_EMAIL)["role"] == "parent"
    assert c.get(f"{API}/parent/home").json()["student"]["id"] == "s_demo"
    # ikinci açılış da bozulmaz (idempotent)
    _client(create_app(st))
    assert len({r["id"] for r in db(app).execute("SELECT id FROM centers")}) == 3
