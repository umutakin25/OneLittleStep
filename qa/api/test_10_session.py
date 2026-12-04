"""Sağlık, oturum, kayıt, çerez ve hız sınırı."""
from __future__ import annotations

import re

import httpx
import pytest

from lib.api import Api, assert_error, ok
from lib.server import env_code


def _set_cookie(resp: httpx.Response) -> str:
    vals = resp.headers.get_list("set-cookie")
    assert vals, "Set-Cookie yok"
    return vals[0]


def _max_age(cookie: str) -> int:
    m = re.search(r"max-age=(\d+)", cookie, re.I)
    assert m, f"Max-Age yok: {cookie}"
    return int(m.group(1))


def test_health(shared_server, api_factory):
    api = api_factory(shared_server.base_url)
    body = ok(api.get("/health"))
    assert body["status"]
    assert body["mode"] in ("mock", "live")


def test_health_reports_mock_in_test_server(fresh, api_factory):
    assert ok(api_factory(fresh.base_url).get("/health"))["mode"] == "mock"


def test_invalid_invite_401(shared_server, api_factory):
    api = api_factory(shared_server.base_url)
    assert_error(api.register("X", invite="YANLIS-KOD"), 401, "INVALID_INVITE_CODE")


def test_invalid_access_code_401(shared_server, api_factory):
    api = api_factory(shared_server.base_url)
    assert_error(api.login("parent", "000000"), 401, "INVALID_ACCESS_CODE")
    assert_error(api.login("teacher", "000000"), 401, "INVALID_ACCESS_CODE")


def test_register_then_backup_code_login(shared_server, api_factory):
    api = api_factory(shared_server.base_url)
    r = api.register("Kayıt Testi")
    body = ok(r, 201)
    assert body["role"] == "parent"
    code = body["access_code"]
    assert re.fullmatch(r"\d{6}", code), code
    cookie = _set_cookie(r)
    assert "httponly" in cookie.lower()
    assert "samesite=lax" in cookie.lower()
    # oturum açık: ana sayfa erişilebilir
    assert ok(api.get("/parent/home"))["onboarding_completed"] is False
    # çıkış: 204 ve çerez silinir
    r = api.logout()
    assert r.status_code == 204
    assert_error(api.get("/parent/home"), 401, "UNAUTHENTICATED")
    # yedek kodla tekrar giriş
    r = api.login("parent", code)
    assert ok(r)["role"] == "parent"
    assert ok(api.get("/parent/home"))["parent_name"] == "Kayıt Testi"


def test_parent_cookie_max_age_30_days(shared_server, api_factory):
    api = api_factory(shared_server.base_url)
    r = api.login("parent", env_code("PARENT_CODE"))
    ok(r)
    age = _max_age(_set_cookie(r))
    assert abs(age - 30 * 24 * 3600) <= 3600, age


def test_register_cookie_max_age_30_days(shared_server, api_factory):
    r = api_factory(shared_server.base_url).register("Çerez Testi")
    ok(r, 201)
    age = _max_age(_set_cookie(r))
    assert abs(age - 30 * 24 * 3600) <= 3600, age


def test_teacher_cookie_max_age_12_hours(shared_server, api_factory):
    r = api_factory(shared_server.base_url).login("teacher", env_code("TEACHER_CODE"))
    ok(r)
    assert ok(r)["role"] == "teacher"
    age = _max_age(_set_cookie(r))
    assert abs(age - 12 * 3600) <= 600, age


def test_logout_clears_cookie(shared_server, api_factory):
    api = api_factory(shared_server.base_url).login_teacher()
    r = api.logout()
    assert r.status_code == 204
    cookie = _set_cookie(r).lower()
    assert "max-age=0" in cookie or "expires=thu, 01 jan 1970" in cookie, cookie


def test_session_validation_422(shared_server, api_factory):
    api = api_factory(shared_server.base_url)
    assert_error(api.post("/session", json={"role": "admin", "access_code": "1"}), 422, "VALIDATION_ERROR")
    assert_error(api.post("/session", json={}), 422, "VALIDATION_ERROR")


def test_foreign_origin_write_rejected(shared_server, api_factory):
    if not hasattr(shared_server, "proc"):
        pytest.skip("harici sunucu")
    api = Api(shared_server.base_url, origin="https://kotu-site.example")
    try:
        r = api.login("teacher", env_code("TEACHER_CODE"))
        assert r.status_code == 403, r.text
        assert_error(r, 403)
    finally:
        api.close()


def test_allowed_origin_write_accepted(shared_server, api_factory):
    if not hasattr(shared_server, "proc"):
        pytest.skip("harici sunucu")
    api = Api(shared_server.base_url, origin=shared_server.base_url)
    try:
        ok(api.login("teacher", env_code("TEACHER_CODE")))
    finally:
        api.close()


def test_login_rate_limited(server_factory, api_factory):
    """Sözleşme: 'giriş ve kayıt uç noktalarında basit bir hız sınırı'. Varsayılan sınırla 60 hatalı deneme."""
    s = server_factory(extra_env={"RATE_LIMIT_PER_MIN": ""})
    api = api_factory(s.base_url)
    codes = [api.login("parent", "000000").status_code for _ in range(60)]
    assert any(c == 429 for c in codes), f"Hız sınırı hiç devreye girmedi: {set(codes)}"
    codes = [api.register("x", invite="YANLIS").status_code for _ in range(60)]
    assert any(c == 429 for c in codes), f"Kayıtta hız sınırı yok: {set(codes)}"
