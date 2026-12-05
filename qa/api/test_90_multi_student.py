"""Sözleşme v3.1 · Çok öğrenci.

- Öğretmen paneli iki öğrenci döndürür (`s_demo` Deniz, `s_demo2` Ela); başka öğretmenin `s_other` öğrencisi görünmez.
- Her Attempt `student_id` taşır.
- `INVITE_CODE_2` (mock: ELA2026) ile kaydolan velinin denemesi `student_id: s_demo2` olur ve
  Ayşe Hanım'ın (demo veli, s_demo) `GET /parent/attempts` listesinde görünmez; tersi de geçerli.
"""
from __future__ import annotations

import pytest

from lib.api import Api, answers_with, demo_student, ok
from lib.server import env_code

pytestmark = pytest.mark.fresh


def _ela_parent(base_url: str) -> Api:
    api = Api(base_url)
    ok(api.register("Ela'nın Velisi", invite=env_code("INVITE_CODE_2")), 201)
    ok(api.submit_onboarding(answers_with()))
    return api


def test_dashboard_lists_two_students_not_other(fresh, api_factory):
    t = api_factory(fresh.base_url).login_teacher()
    d = t.dashboard()
    ids = [s["id"] for s in d["students"]]
    assert sorted(ids) == ["s_demo", "s_demo2"], ids
    assert "s_other" not in ids
    ela = next(s for s in d["students"] if s["id"] == "s_demo2")
    assert ela["label"] == "Ela"
    assert ela["invite_code"] == env_code("INVITE_CODE_2")
    assert ela["week_report"]["total"] == 0
    assert all(a["student_id"] in ("s_demo", "s_demo2") for a in d["attempts"])
    assert not any(a["student_id"] == "s_other" for a in d["attempts"])


def test_attempts_are_separated_by_student(fresh, api_factory):
    ayse = api_factory(fresh.base_url).login_demo_parent()
    ela = _ela_parent(fresh.base_url)
    try:
        # Ayşe Hanım (s_demo) bir deneme
        pa = ayse.photo_plan("safe_")
        att_a = ok(ayse.attempt(pa["id"], outcome="assisted"), 201)
        assert att_a["student_id"] == "s_demo"

        # Ela'nın velisi (s_demo2) iki deneme: düğme ve not yolu
        pe = ela.photo_plan("pair_")
        att_e1 = ok(ela.attempt(pe["id"], outcome="independent"), 201)
        assert att_e1["student_id"] == "s_demo2"
        pe2 = ok(ela.plan(None, ["m_book"]), 201)
        att_e2 = ok(ela.attempt(pe2["id"], note="Kitabı kendisi uzattı."), 201)
        assert att_e2["student_id"] == "s_demo2"

        # veli listeleri: yalnız kendi öğrencisi
        a_list = ok(ayse.get("/parent/attempts"))["attempts"]
        e_list = ok(ela.get("/parent/attempts"))["attempts"]
        assert {a["id"] for a in a_list} >= {att_a["id"]}
        assert {att_e1["id"], att_e2["id"]}.isdisjoint({a["id"] for a in a_list}), "Ela'nın denemesi Ayşe Hanım'ın listesinde"
        assert all(a["student_id"] == "s_demo" for a in a_list)
        assert {a["id"] for a in e_list} == {att_e1["id"], att_e2["id"]}
        assert all(a["student_id"] == "s_demo2" for a in e_list)
        assert att_a["id"] not in {a["id"] for a in e_list}

        # her Attempt'te student_id
        for a in a_list + e_list:
            assert "student_id" in a, a

        # öğretmen: denemeler doğru öğrenciye, haftalık rapor ayrı
        t = api_factory(fresh.base_url).login_teacher()
        d = t.dashboard()
        by_id = {a["id"]: a["student_id"] for a in d["attempts"]}
        assert by_id[att_a["id"]] == "s_demo"
        assert by_id[att_e1["id"]] == by_id[att_e2["id"]] == "s_demo2"
        assert all("student_id" in a for a in d["attempts"])
        ela_rep = next(s for s in d["students"] if s["id"] == "s_demo2")["week_report"]
        deniz_rep = demo_student(d)["week_report"]
        assert ela_rep["total"] == 2
        assert deniz_rep["total"] == sum(1 for a in d["attempts"] if a["student_id"] == "s_demo")
        # veli ana sayfası raporu kendi öğrencisininki
        assert ok(ela.get("/parent/home"))["week_report"] == ela_rep
        assert ok(ayse.get("/parent/home"))["week_report"] == deniz_rep
    finally:
        ela.close()


def test_ela_parent_cannot_use_deniz_plan(fresh, api_factory):
    """Bir öğrencinin planına diğer öğrencinin velisi sonuç yazamaz."""
    ayse = api_factory(fresh.base_url).login_demo_parent()
    ela = _ela_parent(fresh.base_url)
    try:
        pa = ayse.photo_plan("safe_")
        r = ela.attempt(pa["id"], outcome="assisted")
        assert r.status_code in (403, 404), r.text
    finally:
        ela.close()
