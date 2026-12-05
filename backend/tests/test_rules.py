"""Deterministik seçim: sözleşmedeki "Bilinen durumlar" ve "Uyarlama örneği"."""
import pytest

from app.ai.rules import (
    HistoryItem,
    NoEligibleMethod,
    choose_deterministic,
    eligible_pairs,
    render_steps,
    validate_model_choice,
    InvalidModelPlan,
)
from app.catalog import get_catalog, tr_upper_first
from app.db import DEMO_ANSWERS
from app.profile import goal_states

CAT = get_catalog()
STATES = goal_states(CAT, DEMO_ANSWERS)
SAFE = ["m_cup_pair", "m_book", "m_bowl"]
PAIR = ["m_cup_pair"]


def choose(mids, history=(), exclude=None):
    history = list(history)
    week = {}
    for h in history:
        week[h.goal_id] = week.get(h.goal_id, 0) + 1
    pairs = eligible_pairs(CAT, mids, STATES, exclude)
    c = choose_deterministic(CAT, pairs, STATES, week, history, mids, exclude)
    return c.pair.goal_id, c.pair.method_id


def h(goal, method, outcome="assisted"):
    return HistoryItem(goal, method, outcome, ())


def test_demo_profile_suggests_both_goals_with_modeling():
    assert {k: STATES[k] for k in ("g_instruction", "g_matching")} == {
        "g_instruction": {"suggested": True, "support_level": "modeling_allowed"},
        "g_matching": {"suggested": True, "support_level": "modeling_allowed"},
    }
    # v5: ön tanıma sorusu olmayan 8 hedef: suggested false, modeling_allowed
    assert len(STATES) == 10
    assert all(STATES[g] == {"suggested": False, "support_level": "modeling_allowed"}
               for g in STATES if g not in ("g_instruction", "g_matching"))


@pytest.mark.parametrize(
    "mids, history, first, alternative",
    [
        (SAFE, [], ("g_instruction", "meth_instr_give"), ("g_instruction", "meth_instr_put_in")),
        (SAFE, [h("g_instruction", "meth_instr_give")], ("g_matching", "meth_match_distractor"), ("g_matching", "meth_match_same")),
        (PAIR, [], ("g_instruction", "meth_instr_give"), ("g_instruction", "meth_instr_show")),
        (PAIR, [h("g_instruction", "meth_instr_give")], ("g_matching", "meth_match_same"), None),
    ],
)
def test_known_cases(mids, history, first, alternative):
    assert choose(mids, history) == first
    if alternative is None:
        with pytest.raises(NoEligibleMethod):
            choose(mids, history, exclude=first[1])
    else:
        assert choose(mids, history, exclude=first[1]) == alternative


def test_no_eligible_pair_on_first_plan():
    """S-1: ilk planda hiç uygun çift yoksa API 409 NO_ELIGIBLE_METHOD döner (api.py: `if not pairs`).
    Katalogla API üzerinden üretilemediği için birim düzeyinde sınanır."""
    # graspable etiketi olmayan sahte malzeme: hiçbir yöntemin yuvasını dolduramaz
    mats = dict(CAT.materials)
    mats["m_fake"] = {"id": "m_fake", "label": "Sahte", "tags": ["soft"], "phrase": "sahte", "phrase_acc": "sahteyi"}
    assert eligible_pairs(CAT, ["m_fake"], STATES, exclude_method_id=None, mats=mats) == []
    # Hiçbir hedef profilde yoksa
    assert eligible_pairs(CAT, SAFE, {}) == []
    # Destek düzeyi hiçbir yönteme uymuyorsa
    bad = {g: {"suggested": True, "support_level": "__none__"} for g in STATES}
    assert eligible_pairs(CAT, SAFE, bad) == []
    # Malzeme hiçbir yuvayı dolduramıyorsa
    assert eligible_pairs(CAT, [], STATES) == []
    with pytest.raises(NoEligibleMethod):
        choose_deterministic(CAT, [], STATES, {}, [], SAFE, None)


def test_adaptation_example():
    hist: list[HistoryItem] = []
    got = []
    for _ in range(3):
        goal, method = choose(SAFE, hist)
        got.append((goal, method))
        hist.insert(0, h(goal, method))  # yeniden eskiye
    assert got == [
        ("g_instruction", "meth_instr_give"),
        ("g_matching", "meth_match_distractor"),
        ("g_instruction", "meth_instr_put_in"),
    ]


def test_not_done_method_goes_last():
    # give ve show son 3 denemede birer kez kullanıldı (ölçüt 4 eşit); give'in son sonucu not_done.
    # Alfabetik sıra give'i öne alırdı, ölçüt 5 onu sona iter.
    hist = [h("g_instruction", "meth_instr_show", "assisted"), h("g_instruction", "meth_instr_give", "not_done")]
    states = {"g_instruction": STATES["g_instruction"]}
    pairs = eligible_pairs(CAT, PAIR, states)
    c = choose_deterministic(CAT, pairs, states, {"g_instruction": 2}, hist, PAIR)
    assert c.pair.method_id == "meth_instr_show"
    assert c.reason_code == "R_PREV_ASSISTED"


def test_reason_codes():
    pairs = eligible_pairs(CAT, SAFE, STATES)
    c = choose_deterministic(CAT, pairs, STATES, {}, [], SAFE)
    assert (c.goal_reason_code, c.reason_code) == ("G_SUGGESTED_LEAST", "R_FIRST_TRY")
    hist = [h("g_instruction", "meth_instr_give", "independent")]
    pairs = eligible_pairs(CAT, SAFE, STATES, "meth_instr_give")
    c = choose_deterministic(CAT, pairs, STATES, {"g_instruction": 1}, hist, SAFE, "meth_instr_give")
    assert (c.goal_reason_code, c.reason_code) == ("G_ONLY_ELIGIBLE", "R_ALTERNATIVE")
    states = {"g_instruction": {"suggested": False, "support_level": "verbal"},
              "g_matching": {"suggested": True, "support_level": "verbal"}}
    pairs = eligible_pairs(CAT, ["m_book"], states)  # yalnız instruction uygun
    c = choose_deterministic(CAT, pairs, states, {}, hist, ["m_book"])
    assert (c.goal_reason_code, c.reason_code) == ("G_ONLY_ELIGIBLE", "R_PREV_INDEPENDENT")


def test_slot_fill_and_steps():
    pairs = {p.method_id: p for p in eligible_pairs(CAT, SAFE, STATES)}
    assert pairs["meth_instr_put_in"].slot_materials == ["m_bowl", "m_cup_pair"]
    assert pairs["meth_match_distractor"].slot_materials == ["m_cup_pair", "m_book"]
    c = choose_deterministic(CAT, list(pairs.values()), STATES, {}, [], SAFE)
    assert render_steps(CAT, c.actions) == [
        "Masaya bir bardak koyun ve çocuğun dikkatini çekin.",
        "Elinizi uzatıp \"bardağı ver\" deyin ve 5 saniye bekleyin.",
    ]
    assert c.materials == ["m_cup_pair"]


def test_turkish_capitalization():
    assert tr_upper_first("iki bardak") == "İki bardak"
    assert tr_upper_first("ılık") == "Ilık"
    assert tr_upper_first('"ipi ver" deyin') == '"İpi ver" deyin'
    assert tr_upper_first("") == ""
    assert CAT.render_action("a_say_show", "m_cup_pair") == '"Bardağı göster" deyin ve parmağıyla göstermesini 5 saniye bekleyin.'
    for aid in CAT.actions:
        for mid in CAT.materials:
            step = CAT.render_action(aid, mid)
            first = next(ch for ch in step if ch.isalpha())
            assert first.isupper(), step
    assert CAT.render_action("a_model_match", "m_sock_pair").startswith("Çorap çiftini")


def _spark(**over):
    out = {
        "goal_id": "g_instruction", "method_id": "meth_instr_give", "method_version": 1,
        "actions": [{"action_id": "a_place", "material_id": "m_book"}, {"action_id": "a_model_give", "material_id": "m_book"}],
        "goal_reason_code": "G_SUGGESTED_LEAST", "reason_code": "R_FIRST_TRY",
    }
    out.update(over)
    return out


def test_spark_validation_accepts_valid():
    pairs = eligible_pairs(CAT, SAFE, STATES)
    c = validate_model_choice(CAT, _spark(), pairs, STATES, SAFE)
    assert c.pair.method_id == "meth_instr_give"
    assert c.materials == ["m_book"]


@pytest.mark.parametrize(
    "over",
    [
        {"method_id": "meth_unknown"},
        {"goal_id": "g_matching"},
        {"method_version": 2},
        {"actions": []},
        {"actions": [{"action_id": "a_place", "material_id": "m_book"}] * 4},
        {"actions": [{"action_id": "a_say_show", "material_id": "m_book"}]},
        {"actions": [{"action_id": "a_place", "material_id": "m_ball"}]},
        {"goal_reason_code": "G_X"},
        {"reason_code": "R_X"},
        {"method_id": "meth_instr_put_in", "actions": [{"action_id": "a_say_put_in", "material_id": "m_book"}]},
    ],
)
def test_spark_validation_rejects(over):
    pairs = eligible_pairs(CAT, SAFE, STATES)
    with pytest.raises(InvalidModelPlan):
        validate_model_choice(CAT, _spark(**over), pairs, STATES, SAFE)


def test_spark_modeling_action_requires_modeling_support():
    states = {"g_instruction": {"suggested": True, "support_level": "verbal"},
              "g_matching": {"suggested": True, "support_level": "verbal"}}
    pairs = eligible_pairs(CAT, SAFE, states)
    with pytest.raises(InvalidModelPlan):
        validate_model_choice(CAT, _spark(), pairs, states, SAFE)
