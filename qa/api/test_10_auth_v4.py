"""Sözleşme v4 · E-postalı giriş, oturum, demo ve test uç noktaları.

Kod mock'ta `GET /test/outbox`'tan okunur. Giriş uç noktalarında adres ve IP başına hız sınırı olduğundan
kodla giriş yapan testler kendi temiz sunucusunda (`fresh`) koşar.
"""
from __future__ import annotations

import re
import sqlite3

import httpx
import pytest

from lib.api import DEMO_EMAILS, Api, assert_error, ok, token_from_link, unique_email


def _set_cookie(resp: httpx.Response) -> str:
    vals = resp.headers.get_list("set-cookie")
    assert vals, "Set-Cookie yok"
    return vals[0]


def _max_age(cookie: str) -> int:
    m = re.search(r"max-age=(\d+)", cookie, re.I)
    assert m, f"Max-Age yok: {cookie}"
    return int(m.group(1))


def _expire(server, sql: str, *args) -> None:
    con = sqlite3.connect(str(server.sqlite_path))
    try:
        cur = con.execute(sql, args)
        con.commit()
        assert cur.rowcount >= 1, f"SQLite'ta satır bulunamadı (şema değişmiş olabilir): {sql}"
    finally:
        con.close()


# ---------------------------------------------------------------- sağlık, eski uçlar
def test_health_has_demo_mode(shared_server, api_factory):
    body = ok(api_factory(shared_server.base_url).get("/health"))
    assert body["status"] and body["mode"] == "mock"
    assert isinstance(body["demo_mode"], bool)


@pytest.mark.parametrize("path,body", [
    ("/session", {"role": "parent", "access_code": "135790"}),
    ("/parent/register", {"invite_code": "DENIZ2026", "parent_name": "Eski"}),
])
def test_legacy_code_endpoints_gone(shared_server, api_factory, path, body):
    r = api_factory(shared_server.base_url).post(path, json=body)
    assert r.status_code in (404, 405), f"{path}: {r.status_code} {r.text[:200]}"


# ---------------------------------------------------------------- kodla giriş
@pytest.mark.fresh
@pytest.mark.parametrize("account,role,max_age", [
    ("parent", "parent", 30 * 24 * 3600),
    ("teacher", "teacher", 7 * 24 * 3600),
    ("admin", "admin", 7 * 24 * 3600),
])
def test_code_login_roles_and_cookie(fresh, api_factory, account, role, max_age):
    api = api_factory(fresh.base_url)
    email = DEMO_EMAILS[account]
    r = api.request_code(email)
    assert r.status_code == 202 and r.json() == {"ok": True}, r.text
    code = api.last_mail(email, "code")
    assert code and re.fullmatch(r"\d{6}", code), code
    r = api.verify_code(email, code)
    body = ok(r)
    assert body["role"] == role and body["name"]
    cookie = _set_cookie(r).lower()
    assert "httponly" in cookie and "samesite=lax" in cookie, cookie
    assert abs(_max_age(cookie) - max_age) <= 3600, cookie
    s = ok(api.get("/session"))
    assert (s["role"], s["email"]) == (role, email) and s["name"] == body["name"]


@pytest.mark.fresh
def test_code_mail_text_and_no_personal_data(fresh, api_factory):
    api = api_factory(fresh.base_url)
    ok(api.request_code(DEMO_EMAILS["parent"]), 202)
    mail = next(m for m in reversed(api.outbox()) if m["to"] == DEMO_EMAILS["parent"] and m.get("code"))
    assert set(mail) >= {"to", "subject", "kind", "code", "link", "created_at"}
    text = " ".join(str(v) for v in mail.values())
    for leak in ("Deniz", "Ela", "s_demo"):
        assert leak not in text, f"kod mailinde çocuk verisi: {leak}"


@pytest.mark.fresh
def test_email_is_normalized(fresh, api_factory):
    api = api_factory(fresh.base_url)
    ok(api.request_code("  AYSE@Demo.TEST "), 202)
    code = api.last_mail(DEMO_EMAILS["parent"], "code")
    assert code, "büyük harf/boşluklu adres eşlenmedi"
    assert ok(api.verify_code(" Ayse@demo.test", code))["role"] == "parent"


@pytest.mark.fresh
def test_wrong_code_401(fresh, api_factory):
    api = api_factory(fresh.base_url)
    ok(api.request_code(DEMO_EMAILS["parent"]), 202)
    code = api.last_mail(DEMO_EMAILS["parent"], "code")
    wrong = "000000" if code != "000000" else "111111"
    assert_error(api.verify_code(DEMO_EMAILS["parent"], wrong), 401, "INVALID_CODE")


@pytest.mark.fresh
def test_code_single_use(fresh, api_factory):
    api = api_factory(fresh.base_url)
    ok(api.request_code(DEMO_EMAILS["parent"]), 202)
    code = api.last_mail(DEMO_EMAILS["parent"], "code")
    ok(api.verify_code(DEMO_EMAILS["parent"], code))
    other = api_factory(fresh.base_url)
    assert_error(other.verify_code(DEMO_EMAILS["parent"], code), 401, "INVALID_CODE")


@pytest.mark.fresh
def test_new_code_invalidates_old(fresh, api_factory):
    api = api_factory(fresh.base_url)
    ok(api.request_code(DEMO_EMAILS["parent"]), 202)
    old = api.last_mail(DEMO_EMAILS["parent"], "code")
    ok(api.request_code(DEMO_EMAILS["parent"]), 202)
    new = api.last_mail(DEMO_EMAILS["parent"], "code")
    if old == new:
        pytest.skip("rastgele kodlar çakıştı (1/10^6)")
    assert_error(api.verify_code(DEMO_EMAILS["parent"], old), 401, "INVALID_CODE")
    assert ok(api.verify_code(DEMO_EMAILS["parent"], new))["role"] == "parent"


@pytest.mark.fresh
def test_sixth_attempt_rejected_even_if_correct(fresh, api_factory):
    api = api_factory(fresh.base_url)
    ok(api.request_code(DEMO_EMAILS["parent"]), 202)
    code = api.last_mail(DEMO_EMAILS["parent"], "code")
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        r = api.verify_code(DEMO_EMAILS["parent"], wrong)
        assert_error(r, 401, "INVALID_CODE")
    assert_error(api.verify_code(DEMO_EMAILS["parent"], code), 401, "INVALID_CODE")


@pytest.mark.fresh
def test_expired_code_401(fresh, api_factory):
    api = api_factory(fresh.base_url)
    ok(api.request_code(DEMO_EMAILS["parent"]), 202)
    code = api.last_mail(DEMO_EMAILS["parent"], "code")
    _expire(fresh, "UPDATE login_codes SET expires_at = ? WHERE email = ?", "2000-01-01T00:00:00+00:00", DEMO_EMAILS["parent"])
    assert_error(api.verify_code(DEMO_EMAILS["parent"], code), 401, "INVALID_CODE")


@pytest.mark.fresh
def test_unregistered_email_202_no_mail(fresh, api_factory):
    api = api_factory(fresh.base_url)
    email = unique_email("kayitsiz")
    before = len(api.outbox())
    r = api.request_code(email)
    assert r.status_code == 202 and r.json() == {"ok": True}
    assert not any(m["to"] == email for m in api.outbox())
    assert len(api.outbox()) == before
    assert_error(api.verify_code(email, "123456"), 401, "INVALID_CODE")


def test_code_validation_422(shared_server, api_factory):
    api = api_factory(shared_server.base_url)
    assert_error(api.post("/auth/request-code", json={}), 422)
    assert_error(api.post("/auth/verify-code", json={"email": DEMO_EMAILS["parent"]}), 422)


@pytest.mark.fresh
def test_code_stored_hashed(fresh, api_factory):
    api = api_factory(fresh.base_url)
    ok(api.request_code(DEMO_EMAILS["parent"]), 202)
    code = api.last_mail(DEMO_EMAILS["parent"], "code")
    con = sqlite3.connect(str(fresh.sqlite_path))
    try:
        rows = con.execute("SELECT * FROM login_codes").fetchall()
    finally:
        con.close()
    assert rows, "login_codes boş"
    assert not any(str(v) == code for row in rows for v in row), "giriş kodu SQLite'ta düz metin"


@pytest.mark.fresh
def test_rate_limit_fourth_code_request_429(server_factory, api_factory):
    s = server_factory(extra_env={"RATE_LIMIT_PER_MIN": ""})
    api = api_factory(s.base_url)
    codes = [api.request_code(DEMO_EMAILS["parent"]) for _ in range(4)]
    assert [r.status_code for r in codes[:3]] == [202, 202, 202], [r.status_code for r in codes]
    r = codes[3]
    assert_error(r, 429, "RATE_LIMITED")
    assert r.headers.get("retry-after"), "Retry-After yok"


# ---------------------------------------------------------------- oturum
def test_session_requires_login(shared_server, api_factory):
    assert_error(api_factory(shared_server.base_url).get("/session"), 401, "UNAUTHENTICATED")


def test_logout_clears_cookie(shared_server, api_factory):
    api = api_factory(shared_server.base_url).login_teacher()
    r = api.logout()
    assert r.status_code == 204
    cookie = _set_cookie(r).lower()
    assert "max-age=0" in cookie or "expires=thu, 01 jan 1970" in cookie, cookie
    assert_error(api.get("/session"), 401, "UNAUTHENTICATED")


def test_foreign_origin_write_rejected(shared_server):
    if not hasattr(shared_server, "proc"):
        pytest.skip("harici sunucu")
    api = Api(shared_server.base_url, origin="https://kotu-site.example")
    try:
        assert_error(api.demo("teacher"), 403)
    finally:
        api.close()


# ---------------------------------------------------------------- demo ve test uçları
@pytest.mark.parametrize("account,role", [("admin", "admin"), ("teacher", "teacher"), ("parent", "parent")])
def test_demo_login(shared_server, api_factory, account, role):
    api = api_factory(shared_server.base_url)
    body = ok(api.demo(account))
    assert body["role"] == role
    assert ok(api.get("/session"))["email"] == DEMO_EMAILS[account]


def test_demo_login_bad_account_422(shared_server, api_factory):
    r = api_factory(shared_server.base_url).demo("root")
    assert r.status_code in (404, 422), r.text


@pytest.mark.fresh
def test_demo_disabled_404(server_factory, api_factory):
    s = server_factory(extra_env={"DEMO_MODE": "false"})
    api = api_factory(s.base_url)
    assert ok(api.get("/health"))["demo_mode"] is False
    assert_error(api.demo("teacher"), 404)


@pytest.mark.fresh
def test_outbox_404_in_live(server_factory, api_factory):
    try:
        s = server_factory(extra_env={
            "APP_MODE": "live", "OPENROUTER_API_KEY": "sk-or-qa-dummy-not-real",
            "GLIMMER_MODEL": "qa/dummy-vision", "SPARK_MODEL": "qa/dummy-text",
            "SESSION_SECRET": "qa-live-session-secret-0123456789abcdef",
        })
    except RuntimeError as e:
        pytest.skip(f"live modda sunucu açılamadı (ek ayar gerekli): {str(e)[:200]}")
    assert ok(api_factory(s.base_url).get("/health"))["mode"] == "live"
    assert_error(api_factory(s.base_url).get("/test/outbox"), 404)


@pytest.mark.fresh
def test_resend_ignored_in_mock(server_factory, api_factory):
    """Backend tasarımı: mock modda MAIL_MODE=resend yok sayılır, mail console/outbox'a gider."""
    s = server_factory(extra_env={
        "MAIL_MODE": "resend", "RESEND_API_KEY": "re_qa_dummy_not_real", "MAIL_FROM": "OneLittleStep <qa@qa.test>",
    })
    api = api_factory(s.base_url)
    ok(api.request_code(DEMO_EMAILS["parent"]), 202)
    assert api.last_mail(DEMO_EMAILS["parent"], "code")


@pytest.mark.fresh
def test_resend_mode_log_has_no_code_or_token(server_factory, api_factory):
    """APP_MODE=live + MAIL_MODE=resend: Resend isteği HTTPS_PROXY ile kapalı yerel porta yönlendirilir
    (makineden dışarı istek çıkmaz), gönderim başarısız olur; yanıtlar yine 202/201, log'da kod/token yok."""
    try:
        s = server_factory(extra_env={
            "APP_MODE": "live", "OPENROUTER_API_KEY": "sk-or-qa-dummy-not-real",
            "GLIMMER_MODEL": "qa/dummy-vision", "SPARK_MODEL": "qa/dummy-text",
            "SESSION_SECRET": "qa-live-session-secret-0123456789abcdef",
            "MAIL_MODE": "resend", "RESEND_API_KEY": "re_qa_dummy_not_real", "MAIL_FROM": "OneLittleStep <qa@qa.test>",
            "HTTPS_PROXY": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9", "NO_PROXY": "127.0.0.1,localhost",
        })
    except RuntimeError as e:
        pytest.skip(f"live+resend sunucu açılamadı: {str(e)[-300:]}")
    api = api_factory(s.base_url)
    assert ok(api.get("/health"))["mode"] == "live"
    assert api.request_code(DEMO_EMAILS["parent"]).status_code == 202
    t = api_factory(s.base_url).login_teacher()
    inv = ok(t.invite_parent("s_demo2", unique_email("resend")), 201)
    token = token_from_link(inv["link"])
    log = s.read_log()
    assert "mail mode=resend" in log, "resend yolu çalışmadı"
    assert "mail_error" in log, "gönderim hatası log'a mail_error olarak düşmeli"
    assert token not in log, "davet token'ı log'da"
    assert not re.search(r"code=\d{6}|kodunuz:\s*\d{6}", log), "giriş kodu log'da"
