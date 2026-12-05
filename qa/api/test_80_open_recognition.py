"""Sözleşme v3.1 · Yarı açık nesne tanıma (mock, `open_` öneki).

- `open_` fotoğrafı: dinamik adaylar `d_mock_1` / `d_mock_2`, `excluded` içinde `size_small` / "Kalem".
- Açık tanıma örneği: plan adımları "dinozor"/"dinozoru", "Başka yöntem dene" → `meth_instr_show`.
- Dinamik ID yalnız kendi analizinde geçerli: elle seçim 422, başka analiz 409/422, süresi dolmuş 409 STALE_ANALYSIS.
- Elle seçim listesi (`GET /materials`) yalnız katalogdur.
"""
from __future__ import annotations

import sqlite3

import pytest

from lib import oracle as o
from lib.api import assert_error, ok

OPEN_CANDIDATES = [("d_mock_1", "Oyuncak dinozor"), ("d_mock_2", "Tahta kaşık")]
OPEN_IDS = [i for i, _ in OPEN_CANDIDATES]
OPEN_STEPS = [
    "Masaya bir dinozor koyun ve çocuğun dikkatini çekin.",
    'Elinizi uzatıp "dinozoru ver" deyin ve 5 saniye bekleyin.',
]


@pytest.fixture
def parent(shared_server, api_factory):
    return api_factory(shared_server.base_url).login_demo_parent()


def test_open_prefix_dynamic_candidates_and_excluded(parent):
    a = ok(parent.analyze("open_"))
    assert a["status"] == "ready", a
    assert a["reason_code"] is None
    assert isinstance(a["analysis_id"], str) and a["analysis_id"]
    assert [(m["id"], m["label"]) for m in a["candidates"]] == OPEN_CANDIDATES
    for m in a["candidates"]:
        assert m["id"].startswith("d_"), m
        assert m["id"] not in o.materials(), "dinamik ID katalog ID'siyle çakışmamalı"
    assert [{"id": e["id"], "label": e["label"]} for e in a["excluded"]] == [{"id": "size_small", "label": "Kalem"}]
    # elenen nesne aday olamaz
    assert "Kalem" not in [m["label"] for m in a["candidates"]]


def test_manual_list_is_catalog_only(parent):
    ok(parent.analyze("open_"))
    mats = ok(parent.get("/materials"))["materials"]
    ids = {m["id"] for m in mats}
    assert ids == set(o.materials())
    assert not any(i.startswith("d_") for i in ids)


@pytest.mark.fresh
def test_open_example_plan_and_alternative(fresh, api_factory):
    """Açık tanıma örneği (geçmiş boş): g_instruction / meth_instr_give, adımlar birebir; alternatif meth_instr_show."""
    p = api_factory(fresh.base_url).login_demo_parent()
    a = ok(p.analyze("open_"))
    plan = ok(p.plan(a["analysis_id"], OPEN_IDS), 201)
    assert (plan["goal_id"], plan["method_id"]) == ("g_instruction", "meth_instr_give")
    assert plan["steps"] == OPEN_STEPS
    text = o.tr_lower(" ".join(plan["steps"]))
    assert "dinozor" in text and "dinozoru" in text
    used = {m["id"]: m.get("label") for m in plan["materials"]}
    assert set(used) <= set(OPEN_IDS) and used
    for mid, label in used.items():
        assert label == dict(OPEN_CANDIDATES)[mid], plan["materials"]

    a2 = ok(p.analyze("open_"))
    alt = ok(p.plan(a2["analysis_id"], OPEN_IDS, exclude_method_id=plan["method_id"]), 201)
    assert alt["goal_id"] == "g_instruction"
    assert alt["method_id"] == "meth_instr_show"
    assert not any("d_mock" in s for s in alt["steps"]), "ham ID adımlara sızmamalı"


@pytest.mark.parametrize("ids", [["d_mock_1"], ["d_mock_1", "d_mock_2"], ["m_book", "d_mock_2"]])
def test_dynamic_id_on_manual_path_422(parent, ids):
    ok(parent.analyze("open_"))  # aynı oturumda geçerli bir open_ analizi olsa bile
    assert_error(parent.plan(None, ids), 422)


def test_dynamic_id_with_other_analysis_rejected(parent):
    ok(parent.analyze("open_"))
    other = ok(parent.analyze("safe_"))
    r = parent.plan(other["analysis_id"], ["d_mock_1"])
    assert r.status_code in (409, 422), r.text
    assert_error(r, r.status_code)


def test_dynamic_id_with_other_sessions_analysis_rejected(shared_server, api_factory):
    a_parent = api_factory(shared_server.base_url).login_demo_parent()
    b_parent = api_factory(shared_server.base_url).login_demo_parent()
    a = ok(a_parent.analyze("open_"))
    r = b_parent.plan(a["analysis_id"], ["d_mock_1"])
    assert r.status_code in (404, 409, 422), r.text
    assert_error(r, r.status_code)


@pytest.mark.fresh
def test_stale_analysis_with_dynamic_id_409(fresh, api_factory):
    """Süre (15 dk) beklemek yerine analiz kaydının bitiş zamanı geçmişe çekilir."""
    p = api_factory(fresh.base_url).login_demo_parent()
    a = ok(p.analyze("open_"))
    con = sqlite3.connect(str(fresh.sqlite_path))
    try:
        cur = con.execute("UPDATE analyses SET expires_at = ? WHERE id = ?", ("2000-01-01T00:00:00+00:00", a["analysis_id"]))
        con.commit()
        assert cur.rowcount == 1, "analiz kaydı bulunamadı (şema değişmiş olabilir)"
    finally:
        con.close()
    assert_error(p.plan(a["analysis_id"], OPEN_IDS), 409, "STALE_ANALYSIS")
