"""Yetki, başka ilişkideki ID'ler ve veri gizliliği (SQLite, log)."""
from __future__ import annotations

import sqlite3

import pytest

from lib.api import Api, assert_error, ok, photo_path

PARENT_ENDPOINTS = [
    ("GET", "/parent/onboarding", None),
    ("POST", "/parent/onboarding", {"consent": True, "answers": []}),
    ("GET", "/parent/home", None),
    ("GET", "/parent/attempts", None),
    ("GET", "/materials", None),
    ("POST", "/parent/plans", {"analysis_id": None, "material_ids": ["m_book"], "confirmed": True, "exclude_method_id": None}),
    ("POST", "/parent/attempts", {"plan_id": "pl_x", "outcome": "assisted"}),
]
TEACHER_ENDPOINTS = [
    ("GET", "/teacher/dashboard", None),
    ("POST", "/teacher/notes", {"student_id": "s_demo", "text": "merhaba"}),
]


def _call(api: Api, method, path, body):
    return api.c.request(method, path, json=body) if body is not None else api.c.request(method, path)


@pytest.mark.parametrize("method,path,body", PARENT_ENDPOINTS + TEACHER_ENDPOINTS + [("DELETE", "/session", None)])
def test_anonymous_401(shared_server, api_factory, method, path, body):
    assert_error(_call(api_factory(shared_server.base_url), method, path, body), 401, "UNAUTHENTICATED")


def test_anonymous_analysis_401(shared_server, api_factory):
    assert_error(api_factory(shared_server.base_url).analyze("safe_"), 401, "UNAUTHENTICATED")


@pytest.mark.parametrize("method,path,body", PARENT_ENDPOINTS)
def test_teacher_on_parent_endpoints_403(shared_server, api_factory, method, path, body):
    t = api_factory(shared_server.base_url).login_teacher()
    assert_error(_call(t, method, path, body), 403, "FORBIDDEN")


def test_teacher_on_analysis_403(shared_server, api_factory):
    t = api_factory(shared_server.base_url).login_teacher()
    assert_error(t.analyze("safe_"), 403, "FORBIDDEN")


@pytest.mark.parametrize("method,path,body", TEACHER_ENDPOINTS)
def test_parent_on_teacher_endpoints_403(shared_server, api_factory, method, path, body):
    p = api_factory(shared_server.base_url).login_demo_parent()
    assert_error(_call(p, method, path, body), 403, "FORBIDDEN")


def test_tampered_cookie_401(shared_server, api_factory):
    p = api_factory(shared_server.base_url).login_demo_parent()
    jar = {c.name: c.value for c in p.c.cookies.jar}
    assert jar, "oturum çerezi yok"
    forged = {k: (v[:-2] + ("xx" if not v.endswith("xx") else "yy")) for k, v in jar.items()}
    q = api_factory(shared_server.base_url)
    r = q.c.get("/parent/home", headers={"Cookie": "; ".join(f"{k}={v}" for k, v in forged.items())})
    assert_error(r, 401, "UNAUTHENTICATED")


def test_other_relationship_ids_404(shared_server, api_factory):
    p = api_factory(shared_server.base_url).login_demo_parent()
    t = api_factory(shared_server.base_url).login_teacher()
    # öğretmen başka ilişkideki öğrenciye not yazamaz
    assert_error(t.post("/teacher/notes", json={"student_id": "s_other", "text": "x"}), 404, "NOT_FOUND")
    # veli başka ilişkideki plana sonuç giremez
    assert_error(p.attempt("pl_other", outcome="assisted"), 404, "NOT_FOUND")
    assert_error(p.attempt("pl_other", note="Kendi buldu"), 404, "NOT_FOUND")
    # başkasının yöntemi dışlama alanında da sızıntı yapmamalı: bilinmeyen yöntem 404 veya 422
    r = p.plan(None, ["m_book"], exclude_method_id="meth_yok")
    assert r.status_code in (404, 422), r.status_code


def test_other_relationship_not_listed(shared_server, api_factory):
    p = api_factory(shared_server.base_url).login_demo_parent()
    p.attempt(p.photo_plan("safe_")["id"], outcome="independent")
    hist = ok(p.get("/parent/attempts"))["attempts"]
    assert hist, "en az bir deneme olmalı"
    assert all(h["id"] != "at_other" and h["plan_id"] != "pl_other" for h in hist)
    d = api_factory(shared_server.base_url).login_teacher().dashboard()
    assert all(s["id"] != "s_other" for s in d["students"])
    assert all(a["id"] != "at_other" for a in d["attempts"])


def test_parent_attempts_only_own_student(shared_server, api_factory):
    p = api_factory(shared_server.base_url).login_demo_parent()
    hist = ok(p.get("/parent/attempts"))["attempts"]
    home = p.home()
    plans_goal = {h["goal_id"] for h in hist}
    assert plans_goal <= {"g_instruction", "g_matching"}
    assert home["student"]["id"] == "s_demo"


def test_analysis_bound_to_session(shared_server, api_factory):
    p1 = api_factory(shared_server.base_url).login_demo_parent()
    a = ok(p1.analyze("safe_"))
    p2 = Api(shared_server.base_url)
    try:
        ok(p2.register("Başka Cihaz"), 201)
        from lib.api import answers_with
        ok(p2.submit_onboarding(answers_with()))
        r = p2.plan(a["analysis_id"], ["m_book"])
        assert r.status_code in (404, 409), r.text
        assert_error(r, r.status_code)
    finally:
        p2.close()


@pytest.mark.fresh
def test_no_photo_or_note_in_sqlite_or_log(fresh, api_factory):
    p = api_factory(fresh.base_url).login_demo_parent()
    secret_note = "QA-GIZLI-NOT-7f3a kendi buldu"
    plan = p.photo_plan("safe_")
    ok(p.attempt(plan["id"], note=secret_note), 201)
    for prefix in ("scissors_", "unsafe_", "unknown_", "timeout_"):
        p.analyze(prefix)
    log = fresh.read_log()
    assert "QA-GIZLI-NOT-7f3a" not in log, "veli notu loga yazılmış"
    raw = photo_path("safe_").read_bytes()
    con = sqlite3.connect(str(fresh.sqlite_path))
    try:
        blob_hits = []
        for (tbl,) in con.execute("select name from sqlite_master where type='table'"):
            cols = [r[1] for r in con.execute(f"pragma table_info('{tbl}')")]
            for row in con.execute(f"select * from '{tbl}'"):
                for col, val in zip(cols, row):
                    if isinstance(val, bytes) and len(val) > 1000:
                        blob_hits.append((tbl, col, len(val)))
                    if isinstance(val, str) and len(val) > 2000 and ("/9j/" in val or "iVBOR" in val or "UklGR" in val):
                        blob_hits.append((tbl, col, "base64?"))
                    if isinstance(val, bytes) and raw[:64] in val:
                        blob_hits.append((tbl, col, "raw"))
        assert not blob_hits, f"SQLite'ta fotoğraf benzeri veri: {blob_hits}"
    finally:
        con.close()
    for marker in ("/9j/", "iVBORw0KGgo", "UklGR"):
        assert marker not in log, "logda base64 görüntü izi"
