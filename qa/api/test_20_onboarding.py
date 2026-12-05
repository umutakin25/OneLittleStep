"""Ön tanıma: kapı, doğrulama, özet şablonları, hedef önerisi."""
from __future__ import annotations

import json

import pytest

from lib import oracle as o
from lib.api import Api, answers_with, assert_error, new_parent, ok


@pytest.fixture
def unboarded(shared_server):
    api = new_parent(shared_server.base_url, "Yeni Veli", onboard=False)
    yield api
    api.close()


def test_home_reports_not_completed(unboarded):
    home = unboarded.home()
    assert home["onboarding_completed"] is False


def test_other_parent_endpoints_require_onboarding(unboarded):
    assert_error(unboarded.get("/parent/attempts"), 403, "ONBOARDING_REQUIRED")
    assert_error(unboarded.get("/materials"), 403, "ONBOARDING_REQUIRED")
    assert_error(unboarded.analyze("safe_"), 403, "ONBOARDING_REQUIRED")
    assert_error(unboarded.plan(None, ["m_book"]), 403, "ONBOARDING_REQUIRED")
    assert_error(unboarded.attempt("pl_x", outcome="assisted"), 403, "ONBOARDING_REQUIRED")


def test_onboarding_get_shape(unboarded):
    body = unboarded.onboarding()
    assert body["completed"] is False
    assert body["consent_text"] == o.onboarding()["consent_text"]
    ids = [q["id"] for q in body["questions"]]
    assert ids == [q["id"] for q in o.onboarding()["questions"]]
    for q in body["questions"]:
        assert set(q) >= {"id", "area", "text", "type", "options"}
        assert q["type"] == "single"
        values = [opt["value"] for opt in q["options"]]
        if q["id"] == "q_age_band":
            assert "unknown" not in values
        else:
            assert "unknown" in values, q["id"]
            assert values[-1] == "unknown"


def test_consent_required_422(unboarded):
    assert_error(unboarded.submit_onboarding(answers_with(), consent=None), 422, "VALIDATION_ERROR")
    assert_error(unboarded.submit_onboarding(answers_with(), consent=False), 422, "VALIDATION_ERROR")


def test_missing_answer_422(unboarded):
    a = answers_with()
    a.pop("q_colors")
    assert_error(unboarded.submit_onboarding(a), 422, "VALIDATION_ERROR")


def test_invalid_value_422(unboarded):
    assert_error(unboarded.submit_onboarding(answers_with(q_colors="belki")), 422, "VALIDATION_ERROR")
    # yaş sorusunda "Bilmiyorum" yok
    assert_error(unboarded.submit_onboarding(answers_with(q_age_band="unknown")), 422, "VALIDATION_ERROR")


def test_unknown_is_valid_and_produces_no_line(unboarded):
    a = answers_with(one_step="unknown", matching="unknown", q_communication="unknown", q_counting="unknown", q_colors="unknown", q_attention="unknown")
    prof = ok(unboarded.submit_onboarding(a))["profile"]
    assert prof["summary"] == o.expected_summary(a)
    assert len(prof["summary"]) == 1  # yalnız yaş satırı
    home = unboarded.home()
    assert home["onboarding_completed"] is True


@pytest.mark.parametrize("variant", ["all_first", "mixed", "last_before_unknown"])
def test_summary_matches_templates(unboarded, variant):
    qs = o.onboarding()["questions"]
    if variant == "all_first":
        a = {q["id"]: q["options"][0]["value"] for q in qs}
    elif variant == "mixed":
        a = {q["id"]: q["options"][i % len(q["options"])]["value"] for i, q in enumerate(qs)}
    else:
        a = {q["id"]: (q["options"][-2] if q["options"][-1]["value"] == "unknown" else q["options"][-1])["value"] for q in qs}
    prof = ok(unboarded.submit_onboarding(a))["profile"]
    assert prof["answers"] == a
    assert prof["age_band"] == a["q_age_band"]
    assert prof["completed_at"]
    assert prof["summary"] == o.expected_summary(a)
    templates = o.all_summary_templates()
    assert all(line in templates for line in prof["summary"])


@pytest.mark.parametrize(
    "one_step,matching",
    [("yes", "sometimes"), ("sometimes", "not_yet"), ("not_yet", "yes"), ("unknown", "yes"), ("yes", "yes")],
)
def test_goal_flags(unboarded, one_step, matching):
    a = answers_with(one_step, matching)
    ok(unboarded.submit_onboarding(a))
    home = unboarded.home()
    exp = o.expected_goal_flags(a)
    goals = {g["id"]: g for g in home["goals"]}
    assert set(goals) == {g["id"] for g in o.goals()}
    for gid, flags in exp.items():
        assert goals[gid]["suggested"] is flags["suggested"], (gid, a)
        assert goals[gid]["support_level"] == flags["support_level"], (gid, a)
        assert goals[gid]["title"] == o.goal_by_id(gid)["title"]
    # önerilenler önce
    sug = [g["suggested"] for g in home["goals"]]
    assert sug == sorted(sug, reverse=True)


def test_resubmit_updates_suggestions(unboarded):
    ok(unboarded.submit_onboarding(answers_with("sometimes", "yes")))
    g1 = {g["id"]: g for g in unboarded.home()["goals"]}
    assert g1["g_instruction"]["suggested"] and not g1["g_matching"]["suggested"]
    assert g1["g_matching"]["support_level"] == "verbal"
    ok(unboarded.submit_onboarding(answers_with("yes", "not_yet")))
    g2 = {g["id"]: g for g in unboarded.home()["goals"]}
    assert not g2["g_instruction"]["suggested"] and g2["g_matching"]["suggested"]
    assert g2["g_instruction"]["support_level"] == "verbal"
    assert g2["g_matching"]["support_level"] == "modeling_allowed"
    got = unboarded.onboarding()
    assert got["completed"] is True
    assert got["answers"]  # biçim: backend README'ye göre {question_id: value}


def test_no_forbidden_words_anywhere(unboarded, shared_server, api_factory):
    ok(unboarded.submit_onboarding(answers_with("not_yet", "not_yet")))
    texts = [
        json.dumps(unboarded.onboarding(), ensure_ascii=False),
        json.dumps(unboarded.home(), ensure_ascii=False),
        json.dumps(api_factory(shared_server.base_url).login_teacher().dashboard(), ensure_ascii=False),
    ]
    for t in texts:
        low = o.tr_lower(t)
        for w in o.FORBIDDEN_WORDS:
            assert w not in low, f"'{w}' yanıtta geçti"


def test_demo_parent_seed(shared_server, api_factory):
    api = api_factory(shared_server.base_url).login_demo_parent()
    home = api.home()
    assert home["parent_name"] == "Ayşe Hanım"
    assert home["student"] == {"id": "s_demo", "label": "Deniz"} or home["student"]["id"] == "s_demo"
    assert home["teacher_name"] == "Elif Hanım"
    assert home["center_name"] == "Demo Rehabilitasyon Merkezi"
    assert home["onboarding_completed"] is True
    for g in home["goals"]:
        assert g["suggested"] is True
        assert g["support_level"] == "modeling_allowed"


def test_plan_request_has_no_goal_and_system_picks(shared_server, api_factory):
    api = api_factory(shared_server.base_url).login_demo_parent()
    plan = api.photo_plan("safe_")
    assert plan["goal_id"] in {g["id"] for g in o.goals()}
    assert plan["goal_title"] == o.goal_by_id(plan["goal_id"])["title"]
    assert plan["goal_reason"] in o.methods_catalog()["goal_reason_texts"].values()


CONSENT_V53 = (
    "Bu bilgiler teşhis için değil, evde yapılacak etkinlikleri çocuğunuza uygun hale getirmek için kullanılır "
    "ve öğretmeninizle paylaşılır. Etkinlik önerileri için fotoğraflar, notlarınız ve öğretmen notları adlar "
    "gizlenerek yapay zekâ ile işlenir; fotoğraflar saklanmaz. Dilediğiniz zaman güncelleyebilirsiniz."
)


def test_consent_text_v53(unboarded):
    """v5.3: onay metni sözleşmedeki cümleyle birebir (yapay zekâ ile işleme ve fotoğrafların saklanmadığı söyleniyor)."""
    assert unboarded.onboarding()["consent_text"] == CONSENT_V53
