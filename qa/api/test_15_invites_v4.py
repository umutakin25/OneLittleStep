"""Sözleşme v4 · Davetler, öğrenci oluşturma ve yetki zinciri.

Yardımcı girişler `POST /auth/demo` ile (test sunucusunda DEMO_MODE=true); `c_other` hesapları
demo girişi olmadığından e-posta koduyla girer (her test kendi temiz sunucusunda).
"""
from __future__ import annotations

import re
import sqlite3

import pytest

from lib.api import DEMO_EMAILS, OTHER_EMAILS, Api, answers_with, assert_error, ok, token_from_link, unique_email

pytestmark = pytest.mark.fresh

INVITE_KEYS = {"id", "kind", "email", "student_id", "status", "created_at", "expires_at", "link"}


def _code_login(base_url: str, email: str) -> Api:
    api = Api(base_url)
    ok(api.login_email(email))
    return api


def _student(dash: dict, sid: str) -> dict:
    return next(s for s in dash["students"] if s["id"] == sid)


def _ayse_id(teacher: Api) -> str:
    deniz = _student(teacher.dashboard(), "s_demo")
    return next(p["id"] for p in deniz["parents"] if p["email"] == DEMO_EMAILS["parent"])


def _elif_id(admin: Api) -> str:
    return next(t["id"] for t in ok(admin.get("/admin/teachers"))["teachers"] if t["email"] == DEMO_EMAILS["teacher"])


# ---------------------------------------------------------------- veli daveti
def test_parent_invite_flow(fresh, api_factory):
    t = api_factory(fresh.base_url).login_teacher()
    email = unique_email("ela-veli")
    inv = ok(t.invite_parent("s_demo2", email), 201)
    assert set(inv) >= INVITE_KEYS
    assert (inv["kind"], inv["status"], inv["student_id"], inv["email"]) == ("parent", "pending", "s_demo2", email)
    assert inv["link"].startswith(fresh.base_url + "/davet/"), inv["link"]
    token = token_from_link(inv["link"])
    assert len(token) >= 32, "davet token'ı kısa (32 bayt rastgele bekleniyor)"
    # davet maili outbox'ta, aynı bağlantı
    assert t.last_mail(email, "link") == inv["link"]
    # bekleyen davet öğretmen yanıtında (link listelerde null)
    ela = _student(t.dashboard(), "s_demo2")
    pend = [i for i in ela["invites"] if i["id"] == inv["id"]]
    assert pend and pend[0]["status"] == "pending" and pend[0]["link"] is None

    anon = api_factory(fresh.base_url)
    info = ok(anon.invite_info(token))
    assert info["kind"] == "parent" and info["student_label"] == "Ela" and info["email"] == email
    assert info["inviter_name"] == "Elif Hanım" and info["center_name"]
    r = anon.accept_invite(token, "Ela'nın Annesi")
    body = ok(r, 201)
    assert body["role"] == "parent" and body["name"] == "Ela'nın Annesi"
    assert ok(anon.get("/session"))["email"] == email
    assert ok(anon.get("/parent/home"))["onboarding_completed"] is False  # arayüz /tanisma'ya yönlendirir

    # tek kullanımlık
    other = api_factory(fresh.base_url)
    assert_error(other.accept_invite(token, "Tekrar"), 404, "INVITE_INVALID")
    assert_error(other.invite_info(token), 404, "INVITE_INVALID")
    # öğretmen: veli listede, bekleyen davet yok
    ela = _student(t.dashboard(), "s_demo2")
    assert email in [p["email"] for p in ela["parents"]]
    assert not [i for i in ela["invites"] if i["id"] == inv["id"]]


def test_invite_email_fixed_on_accept(fresh, api_factory):
    t = api_factory(fresh.base_url).login_teacher()
    email = unique_email("sabit")
    token = token_from_link(ok(t.invite_parent("s_demo2", email), 201)["link"])
    p = api_factory(fresh.base_url)
    r = p.post(f"/invites/{token}/accept", json={"name": "X", "email": "baska@qa.test"})
    if r.status_code == 201:
        assert ok(p.get("/session"))["email"] == email, "kabulde adres değişti"
    else:
        assert r.status_code == 422, r.text


def test_revoked_invite_404(fresh, api_factory):
    t = api_factory(fresh.base_url).login_teacher()
    inv = ok(t.invite_parent("s_demo2", unique_email("iptal")), 201)
    assert t.delete(f"/teacher/invites/{inv['id']}").status_code == 204
    assert_error(api_factory(fresh.base_url).accept_invite(token_from_link(inv["link"]), "X"), 404, "INVITE_INVALID")


def test_expired_invite_404(fresh, api_factory):
    t = api_factory(fresh.base_url).login_teacher()
    email = unique_email("eski")
    inv = ok(t.invite_parent("s_demo2", email), 201)
    con = sqlite3.connect(str(fresh.sqlite_path))
    try:
        cur = con.execute("UPDATE invites SET expires_at = ? WHERE email = ?", ("2000-01-01T00:00:00+00:00", email))
        con.commit()
        assert cur.rowcount == 1, "invites kaydı bulunamadı (şema değişmiş olabilir)"
    finally:
        con.close()
    anon = api_factory(fresh.base_url)
    assert_error(anon.invite_info(token_from_link(inv["link"])), 404, "INVITE_INVALID")
    assert_error(anon.accept_invite(token_from_link(inv["link"]), "X"), 404, "INVITE_INVALID")


def test_new_invite_same_email_revokes_old(fresh, api_factory):
    t = api_factory(fresh.base_url).login_teacher()
    email = unique_email("yenile")
    old = ok(t.invite_parent("s_demo2", email), 201)
    new = ok(t.invite_parent("s_demo2", email), 201)
    anon = api_factory(fresh.base_url)
    assert_error(anon.accept_invite(token_from_link(old["link"]), "X"), 404, "INVITE_INVALID")
    ok(anon.accept_invite(token_from_link(new["link"]), "X"), 201)


@pytest.mark.parametrize("who", ["parent", "teacher", "admin"])
def test_invite_existing_email_409(fresh, api_factory, who):
    t = api_factory(fresh.base_url).login_teacher()
    assert_error(t.invite_parent("s_demo2", DEMO_EMAILS[who]), 409, "EMAIL_IN_USE")
    assert_error(t.invite_parent("s_demo2", "  " + DEMO_EMAILS[who].upper()), 409, "EMAIL_IN_USE")


def test_invite_validation(fresh, api_factory):
    t = api_factory(fresh.base_url).login_teacher()
    assert_error(t.invite_parent("s_demo2", "e-posta-degil"), 422)
    assert_error(t.post("/teacher/students/s_demo2/invites", json={}), 422)


def test_unknown_token_404(fresh, api_factory):
    anon = api_factory(fresh.base_url)
    assert_error(anon.invite_info("x" * 43), 404, "INVITE_INVALID")
    assert_error(anon.accept_invite("x" * 43, "X"), 404, "INVITE_INVALID")


# ---------------------------------------------------------------- öğrenci, öğretmen daveti
def test_teacher_creates_student(fresh, api_factory):
    t = api_factory(fresh.base_url).login_teacher()
    st = ok(t.post("/teacher/students", json={"label": "Mert"}), 201)
    assert st["label"] == "Mert" and st["id"]
    assert st["parents"] == [] and st["invites"] == []
    assert st["id"] in [s["id"] for s in t.dashboard()["students"]]
    for bad in ("", " " * 3, "x" * 41):
        assert_error(t.post("/teacher/students", json={"label": bad}), 422)
    ok(t.post("/teacher/students", json={"label": "y" * 40}), 201)


def test_admin_invites_teacher(fresh, api_factory):
    a = api_factory(fresh.base_url).login_admin()
    lst = ok(a.get("/admin/teachers"))
    assert lst["center_name"] and DEMO_EMAILS["teacher"] in [x["email"] for x in lst["teachers"]]
    for x in lst["teachers"]:
        assert set(x) >= {"id", "name", "email", "student_count", "last_login_at"}
        assert "students" not in x, "yöneticiye öğrenci verisi gösterilmemeli"
    email = unique_email("ogretmen")
    inv = ok(a.invite_teacher(email), 201)
    assert (inv["kind"], inv["status"], inv["student_id"]) == ("teacher", "pending", None)
    assert inv["id"] in [i["id"] for i in ok(a.get("/admin/teachers"))["invites"]]
    assert a.last_mail(email, "link") == inv["link"]
    nt = api_factory(fresh.base_url)
    info = ok(nt.invite_info(token_from_link(inv["link"])))
    assert info["kind"] == "teacher" and info["student_label"] in (None, "")
    assert ok(nt.accept_invite(token_from_link(inv["link"]), "Yeni Öğretmen"), 201)["role"] == "teacher"
    # yeni öğretmen yalnız kendi öğrencilerini görür
    assert nt.dashboard()["students"] == []
    st = ok(nt.post("/teacher/students", json={"label": "Can"}), 201)
    assert [s["id"] for s in nt.dashboard()["students"]] == [st["id"]]
    assert st["id"] not in [s["id"] for s in api_factory(fresh.base_url).login_teacher().dashboard()["students"]]
    # yöneticinin listesinde öğretmen, bekleyende davet yok
    lst = ok(a.get("/admin/teachers"))
    assert email in [x["email"] for x in lst["teachers"]]
    assert inv["id"] not in [i["id"] for i in lst["invites"]]


def test_admin_revokes_teacher_invite(fresh, api_factory):
    a = api_factory(fresh.base_url).login_admin()
    inv = ok(a.invite_teacher(unique_email("iptal-ogr")), 201)
    assert a.delete(f"/admin/invites/{inv['id']}").status_code == 204
    assert_error(api_factory(fresh.base_url).accept_invite(token_from_link(inv["link"]), "X"), 404, "INVITE_INVALID")


# ---------------------------------------------------------------- yetki zinciri
def test_other_center_admin_cannot_see_demo(fresh, api_factory):
    oa = _code_login(fresh.base_url, OTHER_EMAILS["admin"])
    try:
        lst = ok(oa.get("/admin/teachers"))
        emails = [x["email"] for x in lst["teachers"]]
        assert DEMO_EMAILS["teacher"] not in emails and OTHER_EMAILS["teacher"] in emails
        elif_id = _elif_id(api_factory(fresh.base_url).login_admin())
        assert_error(oa.delete(f"/admin/teachers/{elif_id}"), 404)
        demo_inv = ok(api_factory(fresh.base_url).login_admin().invite_teacher(unique_email("x")), 201)
        assert_error(oa.delete(f"/admin/invites/{demo_inv['id']}"), 404)
    finally:
        oa.close()


def test_other_teacher_cannot_touch_demo_students(fresh, api_factory):
    ot = _code_login(fresh.base_url, OTHER_EMAILS["teacher"])
    try:
        ids = [s["id"] for s in ot.dashboard()["students"]]
        assert "s_demo" not in ids and "s_demo2" not in ids and "s_other" in ids
        assert_error(ot.invite_parent("s_demo2", unique_email("sizma")), 404)
        ayse = _ayse_id(api_factory(fresh.base_url).login_teacher())
        assert_error(ot.delete(f"/teacher/students/s_demo/parents/{ayse}"), 404)
        inv = ok(api_factory(fresh.base_url).login_teacher().invite_parent("s_demo2", unique_email("y")), 201)
        assert_error(ot.delete(f"/teacher/invites/{inv['id']}"), 404)
    finally:
        ot.close()
    # demo öğretmeni de başka öğretmenin öğrencisine davet atamaz
    assert_error(api_factory(fresh.base_url).login_teacher().invite_parent("s_other", unique_email("z")), 404)


@pytest.mark.parametrize("method,path,body", [
    ("get", "/admin/teachers", None),
    ("post", "/admin/invites", {"email": "a@qa.test"}),
    ("get", "/teacher/dashboard", None),
    ("post", "/teacher/students", {"label": "X"}),
    ("post", "/teacher/students/s_demo/invites", {"email": "b@qa.test"}),
])
def test_parent_forbidden_on_admin_teacher(fresh, api_factory, method, path, body):
    p = api_factory(fresh.base_url).login_demo_parent()
    r = getattr(p, method)(path, **({"json": body} if body else {}))
    assert_error(r, 403)


@pytest.mark.parametrize("method,path,body", [
    ("get", "/admin/teachers", None),
    ("post", "/admin/invites", {"email": "c@qa.test"}),
])
def test_teacher_forbidden_on_admin(fresh, api_factory, method, path, body):
    t = api_factory(fresh.base_url).login_teacher()
    assert_error(getattr(t, method)(path, **({"json": body} if body else {})), 403)


def test_deactivated_teacher_session_401(fresh, api_factory):
    a = api_factory(fresh.base_url).login_admin()
    email = unique_email("pasif")
    inv = ok(a.invite_teacher(email), 201)
    nt = api_factory(fresh.base_url)
    ok(nt.accept_invite(token_from_link(inv["link"]), "Pasif Öğretmen"), 201)
    st = ok(nt.post("/teacher/students", json={"label": "Kalan"}), 201)
    tid = next(t["id"] for t in ok(a.get("/admin/teachers"))["teachers"] if t["email"] == email)
    assert a.delete(f"/admin/teachers/{tid}").status_code == 204
    assert_error(nt.get("/teacher/dashboard"), 401)
    # pasif öğretmen yeni kod alamaz (yanıt yine 202, mail yok)
    before = [m for m in a.outbox() if m["to"] == email and m.get("code")]
    assert api_factory(fresh.base_url).request_code(email).status_code == 202
    assert [m for m in a.outbox() if m["to"] == email and m.get("code")] == before
    # öğrencileri işletmede kalır (veritabanında silinmez)
    con = sqlite3.connect(str(fresh.sqlite_path))
    try:
        assert con.execute("SELECT COUNT(*) FROM students WHERE id = ?", (st["id"],)).fetchone()[0] == 1
    finally:
        con.close()


def test_removed_parent_session_401(fresh, api_factory):
    t = api_factory(fresh.base_url).login_teacher()
    email = unique_email("cikar")
    p = api_factory(fresh.base_url)
    ok(p.accept_invite(token_from_link(ok(t.invite_parent("s_demo2", email), 201)["link"]), "Çıkarılacak"), 201)
    ok(p.get("/parent/home"))
    pid = next(x["id"] for x in _student(t.dashboard(), "s_demo2")["parents"] if x["email"] == email)
    assert t.delete(f"/teacher/students/s_demo2/parents/{pid}").status_code == 204
    assert_error(p.get("/parent/home"), 401)
    assert email not in [x["email"] for x in _student(t.dashboard(), "s_demo2")["parents"]]


def test_parent_sees_only_own_student(fresh, api_factory):
    ela = Api(fresh.base_url)
    try:
        ok(ela.register("Ela Velisi", student_id="s_demo2"), 201)
        ok(ela.submit_onboarding(answers_with()))
        assert ok(ela.get("/session"))["role"] == "parent"
        assert_error(ela.get("/teacher/dashboard"), 403)
        r = ela.get("/parent/attempts")
        assert all(a["student_id"] == "s_demo2" for a in ok(r)["attempts"])
    finally:
        ela.close()


@pytest.mark.xfail(reason="B-1: c0dc4bf dokümanı backend PR #17'den sonra; yeniden davet henüz 409 EMAIL_IN_USE", strict=False)
def test_removed_parent_email_can_be_reinvited(fresh, api_factory):
    """c0dc4bf: aktif öğrenci bağı kalmamış (çıkarılmış) velinin adresine yeni davet 201; kabulde aynı hesap
    yeni öğrenciye bağlanır, adı güncellenir. Aktif bağı olan velinin adresi hâlâ 409."""
    t = api_factory(fresh.base_url).login_teacher()
    email = unique_email("geri")
    p = api_factory(fresh.base_url)
    ok(p.accept_invite(token_from_link(ok(t.invite_parent("s_demo2", email), 201)["link"]), "İlk Ad"), 201)
    # aktif bağ varken başka öğrenciye davet 409
    assert_error(t.invite_parent("s_demo", email), 409, "EMAIL_IN_USE")
    old_id = next(x["id"] for x in _student(t.dashboard(), "s_demo2")["parents"] if x["email"] == email)
    assert t.delete(f"/teacher/students/s_demo2/parents/{old_id}").status_code == 204
    # çıkarıldıktan sonra yeniden davet: 201, kabulde aynı hesap, yeni ad, yeni öğrenci
    inv = ok(t.invite_parent("s_demo", email), 201)
    p2 = api_factory(fresh.base_url)
    ok(p2.accept_invite(token_from_link(inv["link"]), "Yeni Ad"), 201)
    s = ok(p2.get("/session"))
    assert (s["email"], s["name"]) == (email, "Yeni Ad")
    deniz = _student(t.dashboard(), "s_demo")
    match = [x for x in deniz["parents"] if x["email"] == email]
    assert match and match[0]["id"] == old_id and match[0]["name"] == "Yeni Ad", match
    assert email not in [x["email"] for x in _student(t.dashboard(), "s_demo2")["parents"]]
    # eski oturum hâlâ kapalı
    assert_error(p.get("/parent/home"), 401)


def test_cli_admin_invite_inviter_name(fresh):
    """c0dc4bf: CLI'dan gelen yönetici davetinde davet eden adı 'OneLittleStep'."""
    import subprocess
    from lib.server import backend_dir, backend_python
    env = dict(fresh.env)
    r = subprocess.run(
        [backend_python(), "-m", "app.cli", "create-center", "--name", "QA Merkezi", "--admin-email", unique_email("cli-admin")],
        cwd=str(backend_dir()), env=env, capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0, r.stderr[-800:]
    m = re.search(r"(https?://\S+/davet/\S+)", r.stdout)
    assert m, f"CLI çıktısında davet bağlantısı yok: {r.stdout[-400:]}"
    api = Api(fresh.base_url)
    try:
        info = ok(api.invite_info(token_from_link(m.group(1))))
        assert info["kind"] == "admin" and info["center_name"] == "QA Merkezi"
        assert info["inviter_name"] == "OneLittleStep", info
    finally:
        api.close()
