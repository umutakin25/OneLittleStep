"""Sözleşme v5 / v5.1 · mock: `gen_` öneki sabit etkinliği ve "Başka yöntem dene" alternatifini birebir döner;
her planda `title`, `approach`, `based_on_note` olur; adaylar `color` alanı taşır.
Eski "Bilinen durumlar" ve "Uyarlama örneği" test_70'te değişmeden koşar."""
from __future__ import annotations

import pytest

from lib import oracle as o
from lib.api import assert_error, ok

pytestmark = pytest.mark.fresh

APPROACHES = {"verbal", "model", "choice", "imitation", "play"}

GEN_PLAY = {
    "goal_id": "g_concepts",
    "approach": "play",
    "method_id": "gen_play",
    "method_title": "İçine, dışına",
    "method_version": 0,
    "title": "İçine, dışına",
    "steps": [
        "Kaseyi masaya koyun, yanına bardağı bırakın.",
        "\"Bardağı kasenin içine koy\" deyin, sonra \"Şimdi dışına çıkar\" deyin.",
        "Her doğru hamlede birlikte alkışlayın.",
    ],
    "duration_min": 5,
    "based_on_note": False,
    "source": "mock",
}
GEN_IMITATION = {
    "goal_id": "g_concepts",
    "approach": "imitation",
    "method_id": "gen_imitation",
    "title": "Benim yaptığımı yap",
    "steps": [
        "Bardağı kasenin içine koyun ve çocuğunuza gösterin.",
        "\"Sen de yap\" deyip bardağı ona uzatın.",
    ],
    "based_on_note": False,
    "source": "mock",
}


def _gen(p):
    a = ok(p.analyze("gen_"))
    assert a["status"] == "ready", a
    return a, [m["id"] for m in a["candidates"]]


def _assert_subset(plan, expected):
    diff = {k: (plan.get(k), v) for k, v in expected.items() if plan.get(k) != v}
    assert not diff, diff


def test_gen_analysis_same_as_safe(fresh, api_factory):
    p = api_factory(fresh.base_url).login_demo_parent()
    a, ids = _gen(p)
    s = ok(p.analyze("safe_"))
    assert ids == [m["id"] for m in s["candidates"]] == o.PREFIX_CANDIDATES["safe_"]
    assert [m["label"] for m in a["candidates"]] == [m["label"] for m in s["candidates"]]
    assert a["excluded"] == s["excluded"]
    for m in a["candidates"]:
        assert "color" in m, f"Material.color alanı yok: {m}"


def test_gen_plan_fixed_activity(fresh, api_factory):
    p = api_factory(fresh.base_url).login_demo_parent()
    a, ids = _gen(p)
    plan = ok(p.plan(a["analysis_id"], ids), 201)
    _assert_subset(plan, GEN_PLAY)
    assert plan["goal_title"], "g_concepts için goal_title boş"
    used = {m["id"] for m in plan["materials"]}
    assert used <= set(ids) and used, plan["materials"]
    for m in plan["materials"]:
        assert "color" in m
    # sonucu girilebilir, son denemelerde görünür
    ok(p.attempt(plan["id"], outcome="assisted"), 201)


def test_gen_try_other_method(fresh, api_factory):
    p = api_factory(fresh.base_url).login_demo_parent()
    a, ids = _gen(p)
    first = ok(p.plan(a["analysis_id"], ids), 201)
    a2, ids2 = _gen(p)
    alt = ok(p.plan(a2["analysis_id"], ids2, exclude_method_id=first["method_id"]), 201)
    _assert_subset(alt, GEN_IMITATION)
    assert alt["method_title"] == alt["title"]
    assert alt["method_version"] == 0
    assert alt["goal_id"] == first["goal_id"], "Başka yöntem aynı hedefte kalmalı"
    # fba91cd: alternatifte bir kez daha "Başka yöntem dene" → 409, mevcut plan geçerli kalır
    a3, ids3 = _gen(p)
    assert_error(p.plan(a3["analysis_id"], ids3, exclude_method_id=alt["method_id"]), 409, "NO_ELIGIBLE_METHOD")
    ok(p.attempt(alt["id"], outcome="independent"), 201)


@pytest.mark.parametrize("prefix", ["safe_", "pair_", "open_"])
def test_template_plans_carry_title_and_approach(fresh, api_factory, prefix):
    p = api_factory(fresh.base_url).login_demo_parent()
    plan = p.photo_plan(prefix)
    assert plan["title"] == plan["method_title"], "Kalıp yolunda title = method_title"
    assert plan["approach"] in APPROACHES, plan["approach"]
    assert plan["based_on_note"] is False
    assert not plan["method_id"].startswith("gen_"), "gen_ yalnız gen_ önekinde"
    m = o.methods_catalog()
    meth = next((x for x in m["methods"] if x["id"] == plan["method_id"]), None)
    if meth is not None and "approach" in meth:
        assert plan["approach"] == meth["approach"], (plan["approach"], meth["approach"])


def test_teacher_note_does_not_change_mock(fresh, api_factory):
    """Mock modda öğretmen notu planı değiştirmez (Spark yok): based_on_note false, aynı sabit etkinlik."""
    t = api_factory(fresh.base_url).login_teacher()
    ok(t.post("/teacher/notes", json={"student_id": "s_demo", "text": "Bu hafta renk ayırt etme üzerine çalışın."}), 201)
    p = api_factory(fresh.base_url).login_demo_parent()
    a, ids = _gen(p)
    plan = ok(p.plan(a["analysis_id"], ids), 201)
    _assert_subset(plan, GEN_PLAY)
    safe = p.photo_plan("safe_")
    assert safe["based_on_note"] is False
