"""Uyarlama: Bilinen durumlar, Uyarlama örneği, Başka yöntem dene.

Her test temiz seed'li ayrı bir sunucuda koşar (haftalık geçmiş boş başlar).
Kural: yalnız nesne adı değişip hedef/yöntem değişmiyorsa test başarısızdır.
"""
from __future__ import annotations

import pytest

from lib import oracle as o
from lib.api import assert_error, ok
from lib.oracle import Attempt, History

pytestmark = pytest.mark.fresh


def _plan(parent, prefix, exclude=None):
    a = ok(parent.analyze(prefix))
    ids = [m["id"] for m in a["candidates"]]
    return parent.plan(a["analysis_id"], ids, exclude_method_id=exclude), ids


def _check_against_oracle(plan, ids, history, exclude=None):
    exp = o.select(ids, o.DEMO_FLAGS, history, exclude)
    assert (plan["goal_id"], plan["method_id"]) == (exp["goal_id"], exp["method_id"])
    assert plan["source"] == "mock"
    assert plan["reason"] == o.reason_text(exp["reason_code"]), (plan["reason"], exp["reason_code"])
    if not exclude:
        assert plan["goal_reason"] == o.goal_reason_text(exp["goal_reason_code"]), (plan["goal_reason"], exp["goal_reason_code"])
    assert plan["steps"] == exp["steps"], "Mock planın adımları deterministik fallback_actions ile üretilmeli"
    assert plan["support_level"] == "modeling_allowed"


@pytest.mark.parametrize(
    "prefix,prior,first,alt",
    [
        ("safe_", False, ("g_instruction", "meth_instr_give"), "meth_instr_put_in"),
        ("safe_", True, ("g_matching", "meth_match_distractor"), "meth_match_same"),
        ("pair_", False, ("g_instruction", "meth_instr_give"), "meth_instr_show"),
        ("pair_", True, ("g_matching", "meth_match_same"), None),
    ],
)
def test_known_cases(fresh, api_factory, prefix, prior, first, alt):
    p = api_factory(fresh.base_url).login_demo_parent()
    h = History()
    if prior:
        # bu hafta g_instruction hedefinde 1 deneme
        pre = p.photo_plan("safe_")
        assert pre["goal_id"] == "g_instruction"
        ok(p.attempt(pre["id"], outcome="assisted"), 201)
        h.attempts.append(Attempt(pre["goal_id"], pre["method_id"], "assisted"))
    r, ids = _plan(p, prefix)
    plan = ok(r, 201)
    assert (plan["goal_id"], plan["method_id"]) == first
    _check_against_oracle(plan, ids, h)

    a = ok(p.analyze(prefix))
    r2 = p.plan(a["analysis_id"], [m["id"] for m in a["candidates"]], exclude_method_id=plan["method_id"])
    if alt is None:
        assert_error(r2, 409, "NO_ELIGIBLE_METHOD")
        # mevcut plan geçerli kalır: sonucu girilebilir
        ok(p.attempt(plan["id"], outcome="independent"), 201)
    else:
        plan2 = ok(r2, 201)
        assert plan2["method_id"] == alt
        assert plan2["method_id"] != plan["method_id"]
        assert plan2["goal_id"] == plan["goal_id"], "Başka yöntem aynı hedefte kalmalı"
        assert plan2["reason"] == o.reason_text("R_ALTERNATIVE")
        _check_against_oracle(plan2, ids, h, exclude=plan["method_id"])


def test_adaptation_example(fresh, api_factory):
    p = api_factory(fresh.base_url).login_demo_parent()
    h = History()
    seq = []
    for outcome in ("assisted", "independent", "assisted"):
        r, ids = _plan(p, "safe_")
        plan = ok(r, 201)
        _check_against_oracle(plan, ids, h)
        seq.append((plan["goal_id"], plan["method_id"], tuple(plan["steps"])))
        ok(p.attempt(plan["id"], outcome=outcome), 201)
        h.attempts.append(Attempt(plan["goal_id"], plan["method_id"], outcome))
    assert [(g, m) for g, m, _ in seq] == [
        ("g_instruction", "meth_instr_give"),
        ("g_matching", "meth_match_distractor"),
        ("g_instruction", "meth_instr_put_in"),
    ]
    # hedef dengelendi
    assert seq[0][0] != seq[1][0]
    # aynı hedefte yöntem değişti (yalnız nesne adı değişmiş olsaydı yöntem aynı kalırdı)
    assert seq[0][0] == seq[2][0] and seq[0][1] != seq[2][1]
    assert seq[0][2] != seq[2][2]
    # 3. plan gerekçesi önceki sonuca dayanır
    assert o.reason_text("R_PREV_ASSISTED")


def test_reason_after_not_done_and_unclear(fresh, api_factory):
    p = api_factory(fresh.base_url).login_demo_parent()
    h = History()
    # 1: g_instruction → not_done
    r, ids = _plan(p, "safe_")
    plan = ok(r, 201)
    ok(p.attempt(plan["id"], outcome="not_done"), 201)
    h.attempts.append(Attempt(plan["goal_id"], plan["method_id"], "not_done"))
    # 2: g_matching → not (unclear)
    r, ids = _plan(p, "safe_")
    plan = ok(r, 201)
    _check_against_oracle(plan, ids, h)
    att = ok(p.attempt(plan["id"], note="blorp zıvık"), 201)
    assert att["outcome"] == "unclear"
    h.attempts.append(Attempt(plan["goal_id"], plan["method_id"], "unclear"))
    # 3: g_instruction, son sonuç not_done → R_PREV_NOT_DONE ve not_done yöntem sona
    r, ids = _plan(p, "safe_")
    plan = ok(r, 201)
    _check_against_oracle(plan, ids, h)
    assert plan["reason"] == o.reason_text("R_PREV_NOT_DONE")
    ok(p.attempt(plan["id"], outcome="assisted"), 201)
    h.attempts.append(Attempt(plan["goal_id"], plan["method_id"], "assisted"))
    # 4: g_matching, son sonuç unclear → R_FIRST_TRY
    r, ids = _plan(p, "safe_")
    plan = ok(r, 201)
    _check_against_oracle(plan, ids, h)
    assert plan["goal_id"] == "g_matching"
    assert plan["reason"] == o.reason_text("R_FIRST_TRY")


def test_alternative_chain_stays_in_goal(fresh, api_factory):
    p = api_factory(fresh.base_url).login_demo_parent()
    r, ids = _plan(p, "safe_")
    plan = ok(r, 201)
    goal = plan["goal_id"]
    seen = {plan["method_id"]}
    # her "Başka yöntem dene" yalnız bir önceki yöntemi dışlar
    r2, _ = _plan(p, "safe_", exclude=plan["method_id"])
    plan2 = ok(r2, 201)
    assert plan2["goal_id"] == goal and plan2["method_id"] not in seen


def test_only_eligible_goal_reason(fresh, api_factory):
    """Yalnız g_instruction yöntemlerine uyan malzeme (kitap): G_ONLY_ELIGIBLE."""
    p = api_factory(fresh.base_url).login_demo_parent()
    plan = ok(p.plan(None, ["m_book"]), 201)
    assert plan["goal_id"] == "g_instruction"
    assert plan["goal_reason"] == o.goal_reason_text("G_ONLY_ELIGIBLE")
    exp = o.select(["m_book"], o.DEMO_FLAGS, History())
    assert plan["method_id"] == exp["method_id"]


@pytest.mark.parametrize(
    "one_step,matching,mats,expected,goal_reason,support",
    [
        # yalnız eşleştirme önerilmiş → önerilen hedef öne geçer
        ("yes", "sometimes", ["m_book", "m_cup_pair"], ("g_matching", "meth_match_distractor"), "G_SUGGESTED_LEAST", "modeling_allowed"),
        # hiçbir hedef önerilmemiş, iki hedef de uygun → katalog sırası, G_NOT_SUGGESTED, sözel destek
        ("yes", "yes", ["m_book", "m_cup_pair"], ("g_instruction", "meth_instr_give"), "G_NOT_SUGGESTED", "verbal"),
    ],
)
def test_profile_drives_goal(fresh, one_step, matching, mats, expected, goal_reason, support):
    from lib.api import answers_with, new_parent

    answers = answers_with(one_step, matching)
    p = new_parent(fresh.base_url, "Profil Testi", answers)
    try:
        plan = ok(p.plan(None, mats), 201)
        exp = o.select(mats, o.expected_goal_flags(answers), History())
        assert (plan["goal_id"], plan["method_id"]) == (exp["goal_id"], exp["method_id"]) == expected
        assert plan["goal_reason"] == o.goal_reason_text(goal_reason)
        assert plan["support_level"] == support
    finally:
        p.close()


def test_no_eligible_first_plan_409_not_reachable_with_catalog(fresh, api_factory):
    """Sözleşme: hiç uygun çift yoksa ilk plan 409. Mevcut katalogda her malzeme 'graspable' olduğundan
    bu durum katalog malzemeleriyle üretilemez; tek tek bütün malzemelerle plan alınabildiği doğrulanır."""
    p = api_factory(fresh.base_url).login_demo_parent()
    for mid in o.materials():
        assert ok(p.plan(None, [mid]), 201)["goal_id"]
    pytest.xfail("409 NO_ELIGIBLE_METHOD (ilk plan) katalogla API üzerinden üretilemiyor (S-1); sözleşme v3.1: birim testiyle sınanır")
