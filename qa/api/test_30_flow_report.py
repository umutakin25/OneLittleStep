"""Temel akış (düğme ve not yolu), haftalık rapor, öğretmen notu."""
from __future__ import annotations

import pytest

from lib import oracle as o
from lib.api import Api, assert_error, demo_student, ok

PLAN_KEYS = {
    "id", "goal_id", "goal_title", "goal_reason", "method_id", "method_title", "method_version",
    "duration_min", "support_level", "reason", "materials", "steps", "source", "created_at",
}
ATTEMPT_KEYS = {
    "id", "plan_id", "goal_id", "goal_title", "method_id", "method_title", "input", "outcome",
    "note", "observations", "summary", "analysis_source", "created_at",
}


def check_plan(plan: dict, material_pool) -> None:
    assert set(plan) >= PLAN_KEYS, PLAN_KEYS - set(plan)
    meths = o.methods()
    m = meths[plan["method_id"]]
    assert plan["goal_id"] == m["goal_id"]
    assert plan["method_title"] == m["title"]
    assert plan["method_version"] == m["version"]
    assert plan["duration_min"] == m["duration_min"]
    assert plan["support_level"] in m["support_levels"]
    assert plan["source"] in ("spark", "fallback", "mock")
    assert plan["reason"] in o.methods_catalog()["reason_texts"].values()
    assert plan["goal_reason"] in o.methods_catalog()["goal_reason_texts"].values()
    assert 1 <= len(plan["steps"]) <= 3
    used = [x["id"] for x in plan["materials"]]
    assert set(used) <= set(material_pool)
    allowed = o.allowed_step_texts(m, used or material_pool)
    for s in plan["steps"]:
        assert s in allowed, f"Adım katalog şablonlarından değil: {s!r}"


def check_week(rep: dict, expected_outcomes: dict, expected_by_goal: dict) -> None:
    assert rep["total"] == sum(expected_outcomes.values())
    for k in o.OUTCOMES:
        assert rep["outcomes"][k] == expected_outcomes.get(k, 0), (k, rep["outcomes"])
    by = {b["goal_id"]: b for b in rep["by_goal"]}
    for gid, counts in expected_by_goal.items():
        row = by[gid]
        assert row["goal_title"] == o.goal_by_id(gid)["title"]
        assert row["total"] == sum(counts.values()), row
        for k in o.OUTCOMES:
            assert row[k] == counts.get(k, 0), (gid, k, row)
    assert rep["week_start"]
    assert len(rep["top_observations"]) <= 3


def _bump(exp_out, exp_goal, goal_id, outcome):
    exp_out[outcome] = exp_out.get(outcome, 0) + 1
    exp_goal.setdefault(goal_id, {})
    exp_goal[goal_id][outcome] = exp_goal[goal_id].get(outcome, 0) + 1


@pytest.mark.fresh
def test_main_flow_button_and_note(fresh, api_factory):
    parent = api_factory(fresh.base_url).login_demo_parent()
    teacher = api_factory(fresh.base_url).login_teacher()

    # başlangıç: boş hafta, veli ve öğretmen aynı raporu görür
    assert parent.home()["week_report"] == demo_student(teacher.dashboard())["week_report"]
    assert parent.home()["week_report"]["total"] == 0
    assert parent.home()["week_report"]["last_activity_at"] is None

    exp_out, exp_goal = {}, {}

    # --- Düğme yolu: kamera dosyası adı (image.jpg) → analiz → onay → plan → "Yardımla yaptı"
    a = ok(parent.analyze("image.jpg"))
    assert a["status"] == "ready" and a["reason_code"] is None
    assert [m["id"] for m in a["candidates"]] == o.PREFIX_CANDIDATES["safe_"]
    assert a["excluded"] == []
    plan = ok(parent.plan(a["analysis_id"], [m["id"] for m in a["candidates"]]), 201)
    check_plan(plan, o.PREFIX_CANDIDATES["safe_"])
    assert plan["source"] == "mock"
    att = ok(parent.attempt(plan["id"], outcome="assisted"), 201)
    assert set(att) >= ATTEMPT_KEYS
    assert att["input"] == "button"
    assert att["outcome"] == "assisted"
    assert att["analysis_source"] == "parent"
    assert att["note"] in (None, "")
    assert att["plan_id"] == plan["id"]
    assert (att["goal_id"], att["method_id"]) == (plan["goal_id"], plan["method_id"])
    _bump(exp_out, exp_goal, plan["goal_id"], "assisted")

    dash = teacher.dashboard()
    assert any(x["id"] == att["id"] and x["outcome"] == "assisted" for x in dash["attempts"])
    check_week(demo_student(dash)["week_report"], exp_out, exp_goal)
    assert parent.home()["week_report"] == demo_student(dash)["week_report"]

    # --- Not yolu: galeriden yükleme (safe_ png) → plan → serbest not
    a = ok(parent.analyze("safe_table.png"))
    assert a["status"] == "ready"
    plan2 = ok(parent.plan(a["analysis_id"], [m["id"] for m in a["candidates"]]), 201)
    check_plan(plan2, o.PREFIX_CANDIDATES["safe_"])
    note = "Önce gösterdim, sonra kendisi denedi."
    att2 = ok(parent.attempt(plan2["id"], note=note), 201)
    assert att2["input"] == "note"
    assert att2["note"] == note
    assert att2["analysis_source"] == "mock"
    exp_outcome, exp_obs = o.mock_note_expect(note)
    assert att2["outcome"] == exp_outcome == "assisted"
    assert att2["observations"] == exp_obs
    assert att2["summary"] == o.MOCK_SUMMARY
    _bump(exp_out, exp_goal, plan2["goal_id"], exp_outcome)

    dash = teacher.dashboard()
    rep = demo_student(dash)["week_report"]
    check_week(rep, exp_out, exp_goal)
    assert rep["top_observations"][0]["code"] == "needed_modeling"
    assert rep["top_observations"][0]["label"] == "Gösterme gerekti"
    assert rep["top_observations"][0]["count"] == 1
    assert rep["last_activity_at"]
    assert parent.home()["week_report"] == rep

    # veli geçmişi yeniden eskiye
    hist = ok(parent.get("/parent/attempts"))["attempts"]
    assert [h["id"] for h in hist[:2]] == [att2["id"], att["id"]]

    # öğretmen deneme listesi de aynı kayıtları içerir
    ids = {x["id"] for x in dash["attempts"]}
    assert {att["id"], att2["id"]} <= ids


@pytest.mark.fresh
def test_week_report_counts_each_outcome(fresh, api_factory):
    parent = api_factory(fresh.base_url).login_demo_parent()
    teacher = api_factory(fresh.base_url).login_teacher()
    exp_out, exp_goal = {}, {}
    for outcome, note in [("independent", None), ("not_done", None), (None, "asdf qwerty"), ("assisted", None)]:
        plan = parent.photo_plan("safe_")
        att = ok(parent.attempt(plan["id"], outcome=outcome, note=note), 201)
        _bump(exp_out, exp_goal, plan["goal_id"], att["outcome"])
        rep = parent.home()["week_report"]
        check_week(rep, exp_out, exp_goal)
        assert demo_student(teacher.dashboard())["week_report"] == rep
    assert exp_out.get("unclear") == 1


def test_teacher_note_visible_to_parent(shared_server, api_factory):
    teacher = api_factory(shared_server.base_url).login_teacher()
    parent = api_factory(shared_server.base_url).login_demo_parent()
    text = "Bu hafta eşleştirmeye ağırlık verelim. 👍"
    note = ok(teacher.post("/teacher/notes", json={"student_id": "s_demo", "text": text}), 201)
    assert set(note) >= {"id", "student_id", "text", "created_at"}
    assert note["student_id"] == "s_demo" and note["text"] == text
    assert parent.home()["teacher_note"]["text"] == text
    assert any(n["id"] == note["id"] for n in teacher.dashboard()["notes"])


def test_teacher_note_validation(shared_server, api_factory):
    teacher = api_factory(shared_server.base_url).login_teacher()
    assert_error(teacher.post("/teacher/notes", json={"student_id": "s_demo", "text": ""}), 422, "VALIDATION_ERROR")
    assert_error(teacher.post("/teacher/notes", json={"student_id": "s_demo", "text": "x" * 501}), 422, "VALIDATION_ERROR")
    ok(teacher.post("/teacher/notes", json={"student_id": "s_demo", "text": "x" * 500}), 201)


def test_dashboard_shape(shared_server, api_factory):
    d = api_factory(shared_server.base_url).login_teacher().dashboard()
    assert d["teacher_name"] == "Elif Hanım"
    assert d["center_name"] == "Demo Rehabilitasyon Merkezi"
    ids = [s["id"] for s in d["students"]]
    assert "s_demo" in ids and "s_other" not in ids
    s = demo_student(d)
    assert set(s) >= {"id", "label", "parents", "invites", "profile", "week_report"}  # v4 Student
    assert "invite_code" not in s, "v4: öğrenci davet kodu kalktı"
    assert s["label"] == "Deniz"


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH"])
@pytest.mark.parametrize("path", ["/teacher/assignments", "/teacher/goals", "/teacher/students/s_demo/goals"])
def test_no_teacher_goal_assignment(shared_server, api_factory, method, path):
    teacher = api_factory(shared_server.base_url).login_teacher()
    r = teacher.c.request(method, path, json={"student_id": "s_demo", "goal_id": "g_matching"})
    assert r.status_code in (404, 405), r.status_code
