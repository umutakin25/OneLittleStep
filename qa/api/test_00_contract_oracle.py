"""Sunucusuz: kâhinin sözleşmedeki 'Bilinen durumlar' ve 'Uyarlama örneği' ile tutarlı olduğunu doğrular.

Bu testler kalırsa sorun katalogda ya da sözleşme metnindedir; uygulamada değil.
"""
from __future__ import annotations

import pytest

from lib import oracle as o
from lib.oracle import Attempt, History

SAFE = o.PREFIX_CANDIDATES["safe_"]
PAIR = o.PREFIX_CANDIDATES["pair_"]


@pytest.mark.parametrize(
    "mats,history,first,alt",
    [
        (SAFE, [], ("g_instruction", "meth_instr_give"), "meth_instr_put_in"),
        (SAFE, [Attempt("g_instruction", "meth_instr_give", "assisted")], ("g_matching", "meth_match_distractor"), "meth_match_same"),
        (PAIR, [], ("g_instruction", "meth_instr_give"), "meth_instr_show"),
        (PAIR, [Attempt("g_instruction", "meth_instr_give", "assisted")], ("g_matching", "meth_match_same"), None),
    ],
)
def test_known_cases(mats, history, first, alt):
    h = History(list(history))
    sel = o.select(mats, o.DEMO_FLAGS, h)
    assert (sel["goal_id"], sel["method_id"]) == first
    alt_sel = o.select(mats, o.DEMO_FLAGS, h, exclude_method_id=first[1])
    assert (alt_sel["method_id"] if alt_sel else None) == alt
    if alt_sel:
        assert alt_sel["goal_id"] == first[0]


def test_adaptation_example():
    h = History()
    seq = []
    for outcome in ("assisted", "assisted", "assisted"):
        s = o.select(SAFE, o.DEMO_FLAGS, h)
        seq.append((s["goal_id"], s["method_id"]))
        h.attempts.append(Attempt(s["goal_id"], s["method_id"], outcome))
    assert seq == [
        ("g_instruction", "meth_instr_give"),
        ("g_matching", "meth_match_distractor"),
        ("g_instruction", "meth_instr_put_in"),
    ]


def test_mock_note_rules():
    assert o.mock_note_expect("Kendi buldu")[0] == "independent"
    assert o.mock_note_expect("Gösterdim, sonra yaptı")[0] == "assisted"
    assert o.mock_note_expect("Yapamadı")[0] == "not_done"
    assert o.mock_note_expect("asdf qwer zxcv")[0] == "unclear"
    assert o.mock_note_expect("BUGÜN İSTEMEDİ")[0] == "not_done"  # Türkçe küçültme


def test_no_eligible_pair_reachable_with_catalog():
    """Sözleşme 'hiç uygun çift yoksa ilk plan 409' der. Mevcut katalogda bunun mümkün olup olmadığını kaydeder."""
    unreachable = [mid for mid in o.materials() if o.select([mid], o.DEMO_FLAGS, History()) is None]
    # Her katalog malzemesi 'graspable' olduğundan meth_instr_give her zaman uygundur.
    # Bu yüzden 409 NO_ELIGIBLE_METHOD ilk planda katalog malzemeleriyle üretilemez (bkz. RESULTS.md bulgusu).
    assert unreachable == []
