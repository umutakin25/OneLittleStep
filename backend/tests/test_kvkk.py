"""KVKK: GET /kvkk, GET/POST /consent ve KVKK_ENFORCE ile onay kontrolü."""
from __future__ import annotations

import json
import sqlite3

import pytest

from app.catalog import CONTENT_DIR
from app.main import create_app
from conftest import (ADMIN_EMAIL, PARENT_EMAIL, TEACHER_EMAIL, _client, login, logged_in, make_settings, plan,
                      upload)

API = "/api/v1"
KVKK = json.loads((CONTENT_DIR / "kvkk.v1.json").read_text(encoding="utf-8"))
VERSION = KVKK["version"]
PARENT_OK = {"version": VERSION, "aydinlatma": True, "acik_riza": True}
STAFF_OK = {"version": VERSION, "aydinlatma": True, "taahhut": True}


def _consents(settings) -> list[tuple]:
    con = sqlite3.connect(settings.sqlite_path)
    try:
        return con.execute("SELECT user_id, role, version, aydinlatma, acik_riza, taahhut FROM consents").fetchall()
    finally:
        con.close()


@pytest.fixture
def enforced(tmp_path):
    """KVKK_ENFORCE=1 ile ayrı uygulama; (app, settings)."""
    s = make_settings(tmp_path, KVKK_ENFORCE="1")
    return create_app(s), s


def _err(r):
    return r.json()["error"]["code"]


# --- GET /kvkk ------------------------------------------------------------------------------

def test_kvkk_public_returns_file_as_is(anon):
    r = anon.get(f"{API}/kvkk")
    assert r.status_code == 200 and r.json() == KVKK
    assert set(r.json()) == {"version", "contact_email", "aydinlatma_md", "aydinlatma_checkbox",
                             "parent_consent_text", "staff_pledge_text", "photo_warning"}


# --- GET /consent ---------------------------------------------------------------------------

def test_consent_status_needs_session(anon):
    assert anon.get(f"{API}/consent").status_code == 401
    assert anon.post(f"{API}/consent", json=PARENT_OK).status_code == 401


@pytest.mark.parametrize("who, role", [("parent", "parent"), ("teacher", "teacher"), ("admin", "admin")])
def test_consent_status_required_until_accepted(request, who, role):
    c = request.getfixturevalue(who)
    assert c.get(f"{API}/consent").json() == {"required": True, "version": VERSION, "role": role}
    body = PARENT_OK if role == "parent" else STAFF_OK
    r = c.post(f"{API}/consent", json=body)
    assert r.status_code == 200 and r.json() == {"required": False}
    assert c.get(f"{API}/consent").json() == {"required": False, "version": VERSION, "role": role}


def test_consent_is_per_user_and_per_version(app, settings, parent, teacher):
    assert parent.post(f"{API}/consent", json=PARENT_OK).status_code == 200
    assert teacher.get(f"{API}/consent").json()["required"] is True  # başkasının onayı sayılmaz
    # metin sürümü değişirse eski onay yetmez
    app.state.catalog = type(app.state.catalog)(**{**app.state.catalog.__dict__,
                                                  "kvkk": {**KVKK, "version": "2027-01-v2"}})
    assert parent.get(f"{API}/consent").json() == {"required": True, "version": "2027-01-v2", "role": "parent"}
    rows = _consents(settings)
    assert len(rows) == 1 and rows[0][1:] == ("parent", VERSION, 1, 1, 0)


# --- POST /consent: 422 ve rol bazlı zorunlu alanlar ----------------------------------------

@pytest.mark.parametrize("body", [
    {"version": VERSION, "acik_riza": True},  # aydınlatma yok
    {"version": VERSION, "aydinlatma": False, "acik_riza": True},
    {"version": VERSION, "aydinlatma": True},  # açık rıza yok
    {"version": VERSION, "aydinlatma": True, "acik_riza": False},
    {"version": VERSION, "aydinlatma": True, "taahhut": True},  # veliye taahhüt yetmez
    {"version": VERSION, "aydinlatma": "true", "acik_riza": True},  # yalnız JSON boolean
    {"aydinlatma": True, "acik_riza": True},  # sürüm yok
])
def test_parent_consent_422(parent, settings, body):
    r = parent.post(f"{API}/consent", json=body)
    assert r.status_code == 422 and _err(r) == "VALIDATION_ERROR"
    assert parent.get(f"{API}/consent").json()["required"] is True and _consents(settings) == []


@pytest.mark.parametrize("who", ["teacher", "admin"])
@pytest.mark.parametrize("body", [
    {"version": VERSION, "taahhut": True},  # aydınlatma yok
    {"version": VERSION, "aydinlatma": False, "taahhut": True},
    {"version": VERSION, "aydinlatma": True},  # taahhüt yok
    {"version": VERSION, "aydinlatma": True, "taahhut": False},
    {"version": VERSION, "aydinlatma": True, "acik_riza": True},  # personele açık rıza yetmez
])
def test_staff_consent_422(request, settings, who, body):
    c = request.getfixturevalue(who)
    r = c.post(f"{API}/consent", json=body)
    assert r.status_code == 422 and _err(r) == "VALIDATION_ERROR"
    assert _consents(settings) == []


def test_role_specific_fields_are_stored(settings, parent, teacher, admin):
    assert parent.post(f"{API}/consent", json=PARENT_OK).status_code == 200
    assert teacher.post(f"{API}/consent", json=STAFF_OK).status_code == 200
    assert admin.post(f"{API}/consent", json={**STAFF_OK, "acik_riza": True}).status_code == 200
    rows = sorted(r[1:] for r in _consents(settings))
    assert rows == [("admin", VERSION, 1, 1, 1), ("parent", VERSION, 1, 1, 0), ("teacher", VERSION, 1, 0, 1)]


# --- POST /consent: 409 ---------------------------------------------------------------------

@pytest.mark.parametrize("who, body", [("parent", PARENT_OK), ("teacher", STAFF_OK)])
def test_consent_old_version_409(request, settings, who, body):
    c = request.getfixturevalue(who)
    r = c.post(f"{API}/consent", json={**body, "version": "2025-01-v0"})
    assert r.status_code == 409 and _err(r) == "CONSENT_VERSION_MISMATCH"
    assert c.get(f"{API}/consent").json()["required"] is True and _consents(settings) == []


# --- KVKK_ENFORCE kapalı (varsayılan): davranış değişmez -------------------------------------

def test_enforce_off_by_default(settings, parent, teacher):
    assert settings.kvkk_enforce is False
    a = upload(parent).json()
    assert a["status"] == "ready"
    p = plan(parent, a["analysis_id"])
    assert p.status_code == 201
    assert parent.post(f"{API}/parent/attempts", json={"plan_id": p.json()["id"], "outcome": "assisted"}
                       ).status_code == 201
    assert parent.get(f"{API}/parent/attempts").status_code == 200
    assert teacher.post(f"{API}/teacher/notes", json={"student_id": "s_demo", "text": "Not"}).status_code == 201
    assert _consents(settings) == []


@pytest.mark.parametrize("value, expected", [("0", False), ("", False), ("1", True), ("true", True)])
def test_enforce_setting(tmp_path, value, expected):
    assert make_settings(tmp_path, KVKK_ENFORCE=value).kvkk_enforce is expected


# --- KVKK_ENFORCE açık: 403 consent_required -------------------------------------------------

def test_enforce_parent_gated_endpoints(enforced):
    app, _ = enforced
    c = logged_in(app, PARENT_EMAIL)
    gated = [
        upload(c),
        plan(c, None),
        c.post(f"{API}/parent/attempts", json={"plan_id": "pl_x", "outcome": "assisted"}),
        c.get(f"{API}/parent/attempts"),
    ]
    for r in gated:
        assert r.status_code == 403 and r.json() == {"error": {
            "code": "consent_required", "message": "Devam etmek için KVKK onayını vermelisiniz."}}
    assert c.post(f"{API}/consent", json=PARENT_OK).status_code == 200
    a = upload(c).json()
    p = plan(c, a["analysis_id"])
    assert p.status_code == 201
    assert c.post(f"{API}/parent/attempts", json={"plan_id": p.json()["id"], "outcome": "assisted"}
                  ).status_code == 201
    assert c.get(f"{API}/parent/attempts").status_code == 200
    c.__exit__(None, None, None)


def test_enforce_teacher_note_gated(enforced):
    app, _ = enforced
    c = logged_in(app, TEACHER_EMAIL)
    note = {"student_id": "s_demo", "text": "Sırasını bekledi."}
    r = c.post(f"{API}/teacher/notes", json=note)
    assert r.status_code == 403 and _err(r) == "consent_required"
    assert c.get(f"{API}/teacher/dashboard").status_code == 200  # panel serbest
    assert c.post(f"{API}/consent", json=STAFF_OK).status_code == 200
    assert c.post(f"{API}/teacher/notes", json=note).status_code == 201
    c.__exit__(None, None, None)


def test_enforce_free_endpoints(enforced):
    """Auth uçları, /kvkk, /consent ve listede olmayan uçlar onaysız da çalışır."""
    app, _ = enforced
    anon = _client(app)
    assert anon.get(f"{API}/health").status_code == 200
    assert anon.get(f"{API}/kvkk").status_code == 200
    assert anon.post(f"{API}/auth/request-code", json={"email": PARENT_EMAIL}).status_code == 202
    c = _client(app)
    assert login(app, c, PARENT_EMAIL)["role"] == "parent"  # verify-code
    assert c.get(f"{API}/session").status_code == 200
    assert c.get(f"{API}/consent").json()["required"] is True
    assert c.get(f"{API}/parent/home").status_code == 200
    assert c.get(f"{API}/parent/onboarding").status_code == 200
    assert c.get(f"{API}/materials").status_code == 200
    assert c.delete(f"{API}/session").status_code == 204
    adm = logged_in(app, ADMIN_EMAIL)
    assert adm.get(f"{API}/admin/teachers").status_code == 200
    for x in (anon, c, adm):
        x.__exit__(None, None, None)


def test_enforce_unauthenticated_still_401(enforced):
    app, _ = enforced
    c = _client(app)
    assert upload(c).status_code == 401 and plan(c, None).status_code == 401
    c.__exit__(None, None, None)


# --- DB: yalnız ekleme ----------------------------------------------------------------------

def test_consents_table_added_without_touching_existing_data(tmp_path):
    s = make_settings(tmp_path)
    c = _client(create_app(s))
    login(c.app, c, PARENT_EMAIL)
    upload(c)
    c.__exit__(None, None, None)
    con = sqlite3.connect(s.sqlite_path)
    con.execute("DROP TABLE consents")  # onaylar tablosu olmayan eski veritabanı
    con.commit()
    before = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
              for t in ("users", "sessions", "analyses", "students", "notes")}
    con.close()
    c = _client(create_app(s))  # yeniden başlatma
    c.__exit__(None, None, None)
    con = sqlite3.connect(s.sqlite_path)
    after = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in before}
    cols = [r[1] for r in con.execute("PRAGMA table_info(consents)")]
    con.close()
    assert after == before
    assert cols == ["id", "user_id", "role", "version", "aydinlatma", "acik_riza", "taahhut", "accepted_at"]
