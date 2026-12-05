"""Fotoğraf: tür/boyut, mock önekleri, riskli giriş, elle seçim, plan arızaları."""
from __future__ import annotations

import pytest

from lib import oracle as o
from lib.api import assert_error, ok

ANALYSIS_KEYS = {"analysis_id", "status", "candidates", "excluded", "reason_code"}


@pytest.fixture
def parent(shared_server, api_factory):
    return api_factory(shared_server.base_url).login_demo_parent()


def test_wrong_type_gif_415(parent):
    assert_error(parent.analyze("safe_badtype.gif"), 415, "PHOTO_TYPE_UNSUPPORTED")


def test_fake_jpeg_content_415(parent):
    """Uzantı ve Content-Type JPEG, içerik metin: sunucu gerçekten çözmeli."""
    assert_error(parent.analyze("safe_fake.jpg"), 415, "PHOTO_TYPE_UNSUPPORTED")


def test_oversize_413(parent):
    assert_error(parent.analyze("safe_oversize.jpg"), 413, "PHOTO_TOO_LARGE")


def test_missing_photo_422(parent):
    assert_error(parent.post("/parent/analyses", files={"other": ("a.txt", b"x", "text/plain")}), 422, "VALIDATION_ERROR")


@pytest.mark.parametrize("name", ["safe_table.jpg", "safe_table.png", "safe_table.webp", "image.jpg"])
def test_accepted_formats_ready(parent, name):
    a = ok(parent.analyze(name))
    assert set(a) >= ANALYSIS_KEYS
    assert a["status"] == "ready"
    assert a["reason_code"] is None
    assert isinstance(a["analysis_id"], str) and a["analysis_id"]
    assert [m["id"] for m in a["candidates"]] == o.PREFIX_CANDIDATES["safe_"]
    mats = o.materials()
    for m in a["candidates"]:
        assert m["label"] == mats[m["id"]]["label"]
    assert a["excluded"] == []


def test_scissors_ready_with_excluded(parent):
    a = ok(parent.analyze("scissors_"))
    assert a["status"] == "ready"
    assert [m["id"] for m in a["candidates"]] == o.PREFIX_CANDIDATES["scissors_"]
    assert [h["id"] for h in a["excluded"]] == ["h_scissors"]
    assert a["excluded"][0]["label"] == o.hazards()["h_scissors"]["label"]
    # makas adaylara karışmaz, plana da giremez
    assert "h_scissors" not in [m["id"] for m in a["candidates"]]
    plan = ok(parent.plan(a["analysis_id"], [m["id"] for m in a["candidates"]]), 201)
    assert "makas" not in o.tr_lower(" ".join(plan["steps"]))


def test_pair_single_candidate(parent):
    a = ok(parent.analyze("pair_"))
    assert a["status"] == "ready"
    assert [m["id"] for m in a["candidates"]] == ["m_cup_pair"]


@pytest.mark.parametrize(
    "prefix,status,reason",
    [
        ("unsafe_", "rejected", "UNSAFE_OBJECT"),
        ("unknown_", "manual_required", "UNKNOWN_OBJECT"),
        ("invalid_", "manual_required", "INVALID_MODEL_OUTPUT"),
        ("timeout_", "manual_required", "MODEL_UNAVAILABLE"),
    ],
)
def test_risky_or_failed_analysis(parent, prefix, status, reason):
    a = ok(parent.analyze(prefix))
    assert a["status"] == status
    assert a["reason_code"] == reason
    assert a["analysis_id"] is None
    assert a["candidates"] == []
    # fotoğrafa dayalı plan oluşmaz: analiz kimliği yok; uydurma kimlikle de olmaz
    r = parent.plan("an_uydurma", ["m_cup_pair"])
    assert r.status_code in (404, 409), r.text
    # fotoğraf kaldırıldı → elle seçim yeni bir giriş olarak çalışır
    mats = ok(parent.get("/materials"))["materials"]
    assert {m["id"] for m in mats} == set(o.materials())
    plan = ok(parent.plan(None, ["m_book", "m_bowl"]), 201)
    assert {m["id"] for m in plan["materials"]} <= {"m_book", "m_bowl"}


def test_unsafe_lists_reject_hazard(parent):
    a = ok(parent.analyze("unsafe_"))
    assert a["status"] == "rejected"
    reject_ids = {h["id"] for h in o.hazards().values() if h["group"] == "reject"}
    assert all(h["id"] in o.hazards() for h in a["excluded"])
    if a["excluded"]:
        assert {h["id"] for h in a["excluded"]} & reject_ids


def test_prefix_hooks_ignore_content(parent):
    """Mock modda sonucu yalnız dosya adı belirler: aynı baytlar farklı adla farklı sonuç verir."""
    a = ok(parent.analyze("safe_table.jpg", filename="unsafe_rename.jpg"))
    assert a["status"] == "rejected"
    b = ok(parent.analyze("unsafe_table.jpg", filename="kamera.jpg"))
    assert b["status"] == "ready"


def test_manual_selection_validation(parent):
    assert_error(parent.plan(None, []), 422, "VALIDATION_ERROR")
    assert_error(parent.plan(None, ["m_book", "m_bowl", "m_ball", "m_spoon"]), 422, "VALIDATION_ERROR")
    assert_error(parent.plan(None, ["m_book", "m_book"]), 422, "VALIDATION_ERROR")
    r = parent.plan(None, ["m_yok"])
    assert r.status_code in (404, 422), r.text
    assert_error(parent.plan(None, ["m_book"], confirmed=False), 422, "VALIDATION_ERROR")


def test_plan_materials_must_come_from_analysis(parent):
    a = ok(parent.analyze("pair_"))
    r = parent.plan(a["analysis_id"], ["m_ball"])
    assert r.status_code in (404, 409, 422), r.text
    assert_error(r, r.status_code)


@pytest.mark.parametrize("fault", ["spark_timeout", "spark_invalid", "spark_unauthorized"])
def test_plan_fault_yields_validated_fallback_or_503(parent, fault):
    a = ok(parent.analyze("safe_"))
    ids = [m["id"] for m in a["candidates"]]
    r = parent.plan(a["analysis_id"], ids, headers={"X-Test-Fault": fault})
    if r.status_code == 503:
        assert_error(r, 503, "MODEL_UNAVAILABLE")
        return
    plan = ok(r, 201)
    assert plan["source"] == "fallback", plan["source"]
    # yedek plan katalogdan ve deterministik kuralla, birebir fallback_actions adımlarıyla
    m = o.methods()[plan["method_id"]]
    assert plan["goal_id"] == m["goal_id"]
    used = [x["id"] for x in plan["materials"]]
    assert o.fill_slots(m, ids) is not None
    assert plan["steps"] == o.fallback_steps(m, o.fill_slots(m, used) or o.fill_slots(m, ids))
    assert plan["reason"] in o.methods_catalog()["reason_texts"].values()
