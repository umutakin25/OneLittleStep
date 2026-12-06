"""KVKK onayı · API (mock). Sözleşme (koordinatör, 2026-12-06):
- GET /kvkk oturumsuz 200 (content/kvkk.v1.json olduğu gibi)
- GET /consent → {required, version, role}
- POST /consent {version, aydinlatma, acik_riza (veli), taahhut (öğretmen/yönetici)}; eksik → 422; eski sürüm → 409
- KVKK_ENFORCE açıkken onaysız korumalı uç → 403 `consent_required`
"""
from __future__ import annotations

import json

import pytest

from lib.api import Api, DEMO_EMAILS, answers_with, assert_error, ok, register_and_onboard
from lib.server import REPO_ROOT

pytestmark = pytest.mark.fresh

ENFORCE = {"KVKK_ENFORCE": "1"}
KVKK = json.loads((REPO_ROOT / "backend" / "content" / "kvkk.v1.json").read_text(encoding="utf-8"))
VERSION = KVKK["version"]
PARENT_OK = {"version": VERSION, "aydinlatma": True, "acik_riza": True}
STAFF_OK = {"version": VERSION, "aydinlatma": True, "taahhut": True}


@pytest.fixture
def enforced(server_factory):
    return server_factory(extra_env=ENFORCE)


def consent(api: Api, body: dict):
    return api.post("/consent", json=body)


def new_parent(base: str) -> Api:
    """Davetle kaydolan, ön tanımayı bitirmiş yeni veli (Deniz)."""
    return register_and_onboard(base)


# ---------------------------------------------------------------- metin ve durum
def test_kvkk_public_without_session(fresh):
    anon = Api(fresh.base_url)
    try:
        body = ok(anon.get("/kvkk"))
        assert body == KVKK, "GET /kvkk dosyayı olduğu gibi dönmeli"
        for k in ("version", "aydinlatma_md", "aydinlatma_checkbox", "parent_consent_text", "staff_pledge_text"):
            assert body.get(k), f"{k} boş"
        assert anon.get("/consent").status_code == 401, "GET /consent oturum ister"
        assert anon.post("/consent", json=PARENT_OK).status_code == 401
    finally:
        anon.close()


@pytest.mark.parametrize("role", ["parent", "teacher", "admin"])
def test_consent_status_shape(fresh, role):
    a = Api(fresh.base_url)
    ok(a.demo(role))
    st = ok(a.get("/consent"))
    assert set(st) >= {"required", "version", "role"}, st
    assert st == {**st, "required": True, "version": VERSION, "role": role}
    a.close()


def test_new_parent_required_true(enforced):
    p = new_parent(enforced.base_url)
    assert ok(p.get("/consent")) == {"required": True, "version": VERSION, "role": "parent"}
    p.close()


# ---------------------------------------------------------------- onaysız 403
def test_unconsented_parent_blocked(enforced):
    p = new_parent(enforced.base_url)
    assert_error(p.analyze("safe_"), 403, "consent_required")
    assert_error(p.plan(None, ["m_cup_pair", "m_book"]), 403, "consent_required")
    assert_error(p.get("/parent/attempts"), 403, "consent_required")
    assert_error(p.attempt("pl_x", outcome="assisted"), 403, "consent_required")
    # serbest uçlar: oturum, ana sayfa, KVKK metni, onay durumu
    ok(p.get("/session"))
    ok(p.get("/parent/home"))
    ok(p.get("/kvkk"))
    ok(p.get("/consent"))
    p.close()


def test_unconsented_teacher_note_blocked(enforced):
    t = Api(enforced.base_url).login_teacher()
    assert_error(t.post("/teacher/notes", json={"student_id": "s_demo", "text": "Bugün iyiydi."}), 403, "consent_required")
    ok(t.get("/teacher/dashboard"))
    ok(consent(t, STAFF_OK))
    ok(t.post("/teacher/notes", json={"student_id": "s_demo", "text": "Bugün iyiydi."}), 201)
    t.close()


def test_enforce_off_keeps_old_behaviour(fresh):
    """KVKK_ENFORCE verilmezse (varsayılan kapalı) onaysız veli fotoğraf ve plan kullanabilir."""
    p = new_parent(fresh.base_url)
    assert ok(p.get("/consent"))["required"] is True
    p.photo_plan("safe_")
    p.close()


# ---------------------------------------------------------------- 422 / 409
@pytest.mark.parametrize("body", [
    {"version": VERSION, "aydinlatma": True},                         # açık rıza yok
    {"version": VERSION, "aydinlatma": True, "acik_riza": False},
    {"version": VERSION, "acik_riza": True},                          # aydınlatma yok
    {"version": VERSION, "aydinlatma": True, "taahhut": True},        # veliye taahhüt yetmez
    {"version": VERSION, "aydinlatma": "true", "acik_riza": "true"},  # metin "true" kabul edilmez
    {"aydinlatma": True, "acik_riza": True},                          # sürüm yok
])
def test_parent_missing_fields_422(enforced, body):
    p = new_parent(enforced.base_url)
    assert_error(consent(p, body), 422)
    assert ok(p.get("/consent"))["required"] is True
    p.close()


@pytest.mark.parametrize("role", ["teacher", "admin"])
@pytest.mark.parametrize("body", [
    {"version": VERSION, "aydinlatma": True},                         # taahhüt yok
    {"version": VERSION, "aydinlatma": True, "taahhut": False},
    {"version": VERSION, "aydinlatma": True, "acik_riza": True},      # personele açık rıza yetmez
    {"version": VERSION, "taahhut": True},                            # aydınlatma yok
])
def test_staff_missing_fields_422(enforced, role, body):
    a = Api(enforced.base_url)
    ok(a.demo(role))
    assert_error(consent(a, body), 422)
    assert ok(a.get("/consent"))["required"] is True
    a.close()


@pytest.mark.parametrize("role,body", [("parent", PARENT_OK), ("teacher", STAFF_OK), ("admin", STAFF_OK)])
def test_old_version_409(enforced, role, body):
    a = Api(enforced.base_url)
    ok(a.demo(role))
    r = consent(a, {**body, "version": "2025-01-v0"})
    assert r.status_code == 409, r.text
    assert_error(r, 409)
    assert ok(a.get("/consent"))["required"] is True
    a.close()


# ---------------------------------------------------------------- onaydan sonra
def test_after_consent_photo_works_and_persists(enforced):
    base = enforced.base_url
    p = new_parent(base)
    email = p.registered_email
    ok(consent(p, PARENT_OK))
    assert ok(p.get("/consent"))["required"] is False
    plan = p.photo_plan("safe_")
    ok(p.attempt(plan["id"], outcome="assisted"), 201)
    ok(p.get("/parent/attempts"))
    # yeni oturum (mail koduyla yeniden giriş): onay geçerli
    p2 = Api(base)
    ok(p2.login_email(email))
    assert ok(p2.get("/consent"))["required"] is False
    p2.photo_plan("safe_")
    # çıkış yapıp aynı istemciyle tekrar
    p.logout()
    ok(p.login_email(email))
    assert ok(p.get("/consent")) == {"required": False, "version": VERSION, "role": "parent"}
    p.close()
    p2.close()


def test_consent_is_per_user(enforced):
    """Bir velinin onayı başka veliye geçmez; demo veli onaylayınca yeni veli hâlâ engelli."""
    d = Api(enforced.base_url).login_demo_parent()
    ok(consent(d, PARENT_OK))
    d.photo_plan("safe_")
    p = new_parent(enforced.base_url)
    assert ok(p.get("/consent"))["required"] is True
    assert_error(p.analyze("safe_"), 403, "consent_required")
    d.close()
    p.close()


def test_repeat_consent_is_idempotent(enforced):
    a = Api(enforced.base_url).login_demo_parent()
    ok(consent(a, PARENT_OK))
    ok(consent(a, PARENT_OK))
    assert ok(a.get("/consent"))["required"] is False
    a.close()


def test_teacher_email_login_consent_persists(enforced):
    base = enforced.base_url
    t = Api(base).login_teacher()
    ok(consent(t, STAFF_OK))
    t2 = Api(base)
    ok(t2.login_email(DEMO_EMAILS["teacher"]))
    assert ok(t2.get("/consent")) == {"required": False, "version": VERSION, "role": "teacher"}
    t.close()
    t2.close()
