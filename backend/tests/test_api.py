"""Mock modda sözleşme v3 uç noktaları."""
from __future__ import annotations

import io
import json
import sqlite3
import threading

import pytest
from PIL import Image

from conftest import INVITE, INVITE2, ORIGIN, TEACHER, _client, jpeg_bytes, plan, upload

ALL_ANSWERS = {
    "q_age_band": "5_6", "q_communication": "unknown", "q_one_step": "yes", "q_matching": "sometimes",
    "q_counting": "unknown", "q_colors": "not_yet", "q_attention": "3_5",
}
FORBIDDEN_WORDS = ("eksik", "gecikme", "iyileştirme")


def answers_body(d=ALL_ANSWERS, consent=True):
    return {"consent": consent, "answers": [{"question_id": k, "value": v} for k, v in d.items()]}


# --- Genel / oturum ----------------------------------------------------------

def test_health(anon):
    assert anon.get("/api/v1/health").json() == {"status": "ok", "mode": "mock"}


def test_error_body_shape_and_unauth(anon):
    r = anon.get("/api/v1/parent/home")
    assert r.status_code == 401
    assert r.json() == {"error": {"code": "UNAUTHENTICATED", "message": r.json()["error"]["message"]}}


def test_wrong_role_is_403(parent, teacher):
    assert parent.get("/api/v1/teacher/dashboard").status_code == 403
    assert teacher.get("/api/v1/parent/home").status_code == 403


def test_invalid_access_code(anon):
    r = anon.post("/api/v1/session", json={"role": "parent", "access_code": "000000"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_ACCESS_CODE"


def test_teacher_cookie_attributes(anon):
    r = anon.post("/api/v1/session", json={"role": "teacher", "access_code": TEACHER})
    sc = r.headers["set-cookie"]
    assert "HttpOnly" in sc and "SameSite=lax" in sc and "Max-Age=43200" in sc and "Secure" not in sc


def test_logout(parent):
    assert parent.delete("/api/v1/session").status_code == 204
    assert parent.get("/api/v1/parent/home").status_code == 401


def test_origin_check(parent):
    r = parent.post("/api/v1/teacher/notes", json={"student_id": "s_demo", "text": "x"},
                    headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN"
    r = parent.post("/api/v1/parent/plans", json={}, headers={"Origin": ORIGIN})
    assert r.status_code == 422  # izinli origin geçer


def test_cookie_secure_flag(tmp_path):
    from conftest import make_settings
    from app.main import create_app
    c = _client(create_app(make_settings(tmp_path, COOKIE_SECURE="true")))
    r = c.post("/api/v1/session", json={"role": "teacher", "access_code": TEACHER})
    assert "Secure" in r.headers["set-cookie"]


def test_rate_limit(tmp_path):
    from conftest import make_settings
    from app.main import create_app
    c = _client(create_app(make_settings(tmp_path, RATE_LIMIT_PER_MIN="3")))
    codes = [c.post("/api/v1/session", json={"role": "parent", "access_code": "x"}).status_code for _ in range(4)]
    assert codes == [401, 401, 401, 429]


def test_no_assignment_endpoint(teacher):
    assert teacher.post("/api/v1/teacher/assignments", json={}).status_code in (404, 405)


# --- Kayıt ve ön tanıma --------------------------------------------------------

def register(client, invite=INVITE, name="Test Veli"):
    return client.post("/api/v1/parent/register", json={"invite_code": invite, "parent_name": name})


def test_register_invalid_invite(anon):
    r = register(anon, invite="YANLIS")
    assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_INVITE_CODE"


def test_register_login_and_onboarding_flow(app, anon):
    r = register(anon)
    assert r.status_code == 201
    body = r.json()
    assert body["role"] == "parent" and len(body["access_code"]) == 6 and body["access_code"].isdigit()
    assert "Max-Age=2592000" in r.headers["set-cookie"]

    home = anon.get("/api/v1/parent/home").json()
    assert home["onboarding_completed"] is False and home["age_band"] is None
    for path in ("/api/v1/materials", "/api/v1/parent/attempts"):
        r = anon.get(path)
        assert r.status_code == 403 and r.json()["error"]["code"] == "ONBOARDING_REQUIRED"
    assert upload(anon).json()["error"]["code"] == "ONBOARDING_REQUIRED"

    ob = anon.get("/api/v1/parent/onboarding").json()
    assert ob["completed"] is False and ob["answers"] == {} and "teşhis" in ob["consent_text"]
    for q in ob["questions"]:
        assert set(q) == {"id", "area", "text", "type", "options"}
        assert (q["id"] == "q_age_band") != any(o["value"] == "unknown" for o in q["options"])

    assert anon.post("/api/v1/parent/onboarding", json=answers_body(consent=False)).status_code == 422
    partial = dict(ALL_ANSWERS); partial.pop("q_colors")
    assert anon.post("/api/v1/parent/onboarding", json=answers_body(partial)).status_code == 422
    bad = dict(ALL_ANSWERS, q_age_band="unknown")
    assert anon.post("/api/v1/parent/onboarding", json=answers_body(bad)).status_code == 422

    r = anon.post("/api/v1/parent/onboarding", json=answers_body())
    assert r.status_code == 200
    prof = r.json()["profile"]
    assert prof["age_band"] == "5_6"
    assert prof["summary"] == [
        "Yaş grubu: 5–6.",
        "Tek adımlı yönergeleri yerine getirebiliyor.",
        "Aynı nesneleri bazen eşleştiriyor.",
        "Renkler üzerinde çalışılıyor.",
        "Masa başı etkinliklere genelde 3–5 dakika katılıyor.",
    ]
    home = anon.get("/api/v1/parent/home").json()
    assert home["onboarding_completed"] is True
    assert home["goals"] == [
        {"id": "g_matching", "title": "Aynı nesneleri eşleştirme", "suggested": True, "support_level": "modeling_allowed"},
        {"id": "g_instruction", "title": "Tek adımlı yönergeye uyma", "suggested": False, "support_level": "verbal"},
    ]
    # Güncelleme önerileri değiştirir
    anon.post("/api/v1/parent/onboarding", json=answers_body(dict(ALL_ANSWERS, q_matching="yes", q_one_step="not_yet")))
    goals = anon.get("/api/v1/parent/home").json()["goals"]
    assert [(g["id"], g["suggested"]) for g in goals] == [("g_instruction", True), ("g_matching", False)]

    # Yedek kodla çıkış + tekrar giriş
    anon.delete("/api/v1/session")
    r = anon.post("/api/v1/session", json={"role": "parent", "access_code": body["access_code"]})
    assert r.status_code == 200 and anon.get("/api/v1/parent/home").json()["parent_name"] == "Test Veli"

    # Kod düz halde saklanmaz
    conn = sqlite3.connect(app.state.settings.sqlite_path)
    dump = "\n".join(conn.iterdump())
    assert body["access_code"] not in dump


def test_no_forbidden_words_in_texts(parent):
    blob = json.dumps(
        [parent.get("/api/v1/parent/onboarding").json(), parent.get("/api/v1/parent/home").json()], ensure_ascii=False
    ).lower()
    for w in FORBIDDEN_WORDS:
        assert w not in blob


# --- Ana sayfa / seed --------------------------------------------------------------

def test_parent_home_seed(parent):
    h = parent.get("/api/v1/parent/home").json()
    assert h["parent_name"] == "Ayşe Hanım" and h["student"] == {"id": "s_demo", "label": "Deniz"}
    assert h["teacher_name"] == "Elif Hanım" and h["center_name"] == "Demo Rehabilitasyon Merkezi"
    assert all(g["suggested"] and g["support_level"] == "modeling_allowed" for g in h["goals"])
    wr = h["week_report"]
    assert wr["total"] == 0 and wr["outcomes"] == {"independent": 0, "assisted": 0, "not_done": 0, "unclear": 0}
    assert wr["week_start"].endswith("Z")


# --- Analiz -------------------------------------------------------------------

@pytest.mark.parametrize(
    "name, status, reason, cands, excluded",
    [
        ("safe_1.jpg", "ready", None, ["m_cup_pair", "m_book", "m_bowl"], []),
        ("image.jpg", "ready", None, ["m_cup_pair", "m_book", "m_bowl"], []),
        ("scissors_1.jpg", "ready", None, ["m_cup_pair", "m_book", "m_bowl"], ["h_scissors"]),
        ("pair_1.jpg", "ready", None, ["m_cup_pair"], []),
        ("unsafe_1.jpg", "rejected", "UNSAFE_OBJECT", [], []),
        ("unknown_1.jpg", "manual_required", "UNKNOWN_OBJECT", [], []),
        ("invalid_1.jpg", "manual_required", "INVALID_MODEL_OUTPUT", [], []),
        ("timeout_1.jpg", "manual_required", "MODEL_UNAVAILABLE", [], []),
    ],
)
def test_analysis_prefixes(parent, name, status, reason, cands, excluded):
    r = upload(parent, name)
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["status"] == status and b["reason_code"] == reason
    assert [c["id"] for c in b["candidates"]] == cands
    assert [h["id"] for h in b["excluded"]] == excluded
    assert (b["analysis_id"] is not None) == (status == "ready")


def test_photo_type_and_size(parent):
    r = upload(parent, "safe_x.gif", data=b"GIF89a" + b"\0" * 100, ctype="image/gif")
    assert r.status_code == 415 and r.json()["error"]["code"] == "PHOTO_TYPE_UNSUPPORTED"
    r = upload(parent, "safe_x.jpg", data=b"not an image", ctype="image/jpeg")
    assert r.status_code == 415
    buf = io.BytesIO(); Image.new("RGB", (10, 10)).save(buf, format="BMP")
    assert upload(parent, "safe_x.bmp", data=buf.getvalue(), ctype="image/bmp").status_code == 415
    big = b"\xff\xd8" + b"\0" * (5 * 1024 * 1024 + 10)
    r = upload(parent, "safe_big.jpg", data=big)
    assert r.status_code == 413 and r.json()["error"]["code"] == "PHOTO_TOO_LARGE"
    for fmt in ("PNG", "WEBP"):
        assert upload(parent, f"safe.{fmt.lower()}", data=jpeg_bytes(fmt=fmt), ctype=f"image/{fmt.lower()}").status_code == 200


def test_prepare_photo_resizes_and_strips_metadata():
    from app.photo import prepare_photo
    img = Image.new("RGB", (3000, 1500), (10, 20, 30))
    exif = Image.Exif(); exif[0x010F] = "SecretCam"
    buf = io.BytesIO(); img.save(buf, format="JPEG", exif=exif)
    out = Image.open(io.BytesIO(prepare_photo(buf.getvalue())))
    assert max(out.size) == 1024 and out.format == "JPEG"
    assert not out.getexif() and "exif" not in out.info


# --- Plan ----------------------------------------------------------------------

def test_plan_from_analysis_and_alternative(parent):
    a = upload(parent, "safe_1.jpg").json()
    r = plan(parent, a["analysis_id"])
    assert r.status_code == 201, r.text
    p = r.json()
    assert (p["goal_id"], p["method_id"], p["source"]) == ("g_instruction", "meth_instr_give", "mock")
    assert p["goal_title"] and p["goal_reason"] and p["reason"]
    assert p["materials"] == [{"id": "m_cup_pair", "label": "İki aynı plastik bardak"}]
    assert 1 <= len(p["steps"]) <= 3 and p["method_version"] == 1 and p["duration_min"] == 5
    assert set(p) == {"id", "goal_id", "goal_title", "goal_reason", "method_id", "method_title", "method_version",
                      "duration_min", "support_level", "reason", "materials", "steps", "source", "created_at"}
    r = plan(parent, a["analysis_id"], exclude="meth_instr_give")
    assert r.status_code == 201
    assert (r.json()["goal_id"], r.json()["method_id"]) == ("g_instruction", "meth_instr_put_in")
    assert r.json()["reason"] == "Ebeveynin isteğiyle önceki yöntem dışarıda bırakıldı."


def test_plan_validation(parent):
    a = upload(parent, "pair_1.jpg").json()
    assert plan(parent, a["analysis_id"], ["m_book"]).status_code == 422  # analizde yok
    r = parent.post("/api/v1/parent/plans", json={"analysis_id": None, "material_ids": ["m_book"], "confirmed": False})
    assert r.status_code == 422
    assert plan(parent, None, ["m_book", "m_book"]).status_code == 422
    assert plan(parent, None, ["m_book", "m_ball", "m_cloth", "m_bowl"]).status_code == 422
    assert plan(parent, None, ["m_nope"]).status_code == 422
    assert plan(parent, "an_unknown", ["m_book"]).status_code == 404


def test_plan_without_analysis_from_catalog(parent):
    r = plan(parent, None, ["m_sock_pair"])
    assert r.status_code == 201 and r.json()["materials"][0]["id"] == "m_sock_pair"


def test_stale_analysis(app, parent):
    a = upload(parent, "safe_1.jpg").json()
    conn = sqlite3.connect(app.state.settings.sqlite_path)
    conn.execute("UPDATE analyses SET expires_at = '2000-01-01T00:00:00Z'")
    conn.commit(); conn.close()
    r = plan(parent, a["analysis_id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "STALE_ANALYSIS"


def test_analysis_bound_to_session(app, parent):
    a = upload(parent, "safe_1.jpg").json()
    other = _client(app)
    from conftest import PARENT
    other.post("/api/v1/session", json={"role": "parent", "access_code": PARENT})
    assert plan(other, a["analysis_id"]).status_code == 404


@pytest.mark.parametrize("fault", ["spark_timeout", "spark_invalid", "spark_unauthorized"])
def test_plan_fault_gives_fallback(parent, fault):
    r = plan(parent, None, headers={"X-Test-Fault": fault})
    assert r.status_code == 201 and r.json()["source"] == "fallback"
    assert r.json()["method_id"] == "meth_instr_give"


def attempt(client, plan_id, **kw):
    return client.post("/api/v1/parent/attempts", json={"plan_id": plan_id, **kw})


def test_known_cases_pair_no_alternative(parent):
    a = upload(parent, "pair_1.jpg").json()
    p1 = plan(parent, a["analysis_id"], ["m_cup_pair"]).json()
    assert (p1["goal_id"], p1["method_id"]) == ("g_instruction", "meth_instr_give")
    assert attempt(parent, p1["id"], outcome="assisted").status_code == 201
    p2 = plan(parent, a["analysis_id"], ["m_cup_pair"]).json()
    assert (p2["goal_id"], p2["method_id"]) == ("g_matching", "meth_match_same")
    r = plan(parent, a["analysis_id"], ["m_cup_pair"], exclude="meth_match_same")
    assert r.status_code == 409 and r.json()["error"]["code"] == "NO_ELIGIBLE_METHOD"


def test_first_plan_no_eligible_pair_is_409(parent, monkeypatch):
    """S-1: ilk planda (exclude_method_id: null) uygun çift yoksa 409 NO_ELIGIBLE_METHOD."""
    import app.api as api_mod
    monkeypatch.setattr(api_mod, "eligible_pairs", lambda *a, **k: [])
    r = plan(parent, None, ["m_book"], exclude=None)
    assert r.status_code == 409 and r.json()["error"]["code"] == "NO_ELIGIBLE_METHOD"


def test_adaptation_example_end_to_end(parent):
    seq = []
    for _ in range(3):
        a = upload(parent, "safe_1.jpg").json()
        p = plan(parent, a["analysis_id"]).json()
        seq.append((p["goal_id"], p["method_id"]))
        assert attempt(parent, p["id"], outcome="assisted").status_code == 201
    assert seq == [
        ("g_instruction", "meth_instr_give"),
        ("g_matching", "meth_match_distractor"),
        ("g_instruction", "meth_instr_put_in"),
    ]


# --- Sonuç girişi -------------------------------------------------------------

def test_attempt_button_and_idempotency(parent, teacher):
    p = plan(parent, None).json()
    assert attempt(parent, p["id"]).status_code == 422
    assert attempt(parent, p["id"], outcome="assisted", note="x").status_code == 422
    assert attempt(parent, p["id"], outcome="unclear").status_code == 422
    r = attempt(parent, p["id"], outcome="assisted")
    assert r.status_code == 201
    at = r.json()
    assert at["input"] == "button" and at["analysis_source"] == "parent" and at["note"] is None
    assert at["observations"] == [] and at["summary"] is None
    r2 = attempt(parent, p["id"], outcome="assisted")
    assert r2.status_code == 200 and r2.json()["id"] == at["id"]
    r3 = attempt(parent, p["id"], outcome="independent")
    assert r3.status_code == 409 and r3.json()["error"]["code"] == "ATTEMPT_ALREADY_RECORDED"
    assert attempt(parent, p["id"], note="Kendi yaptı").status_code == 409

    lst = parent.get("/api/v1/parent/attempts").json()["attempts"]
    assert [a["id"] for a in lst] == [at["id"]]
    wr = parent.get("/api/v1/parent/home").json()["week_report"]
    assert wr["total"] == 1 and wr["outcomes"]["assisted"] == 1
    bg = {g["goal_id"]: g for g in wr["by_goal"]}
    assert bg["g_instruction"]["assisted"] == 1 and bg["g_instruction"]["total"] == 1
    dash = teacher.get("/api/v1/teacher/dashboard").json()
    assert dash["students"][0]["week_report"] == wr
    assert dash["attempts"][0]["id"] == at["id"]


@pytest.mark.parametrize(
    "note, outcome, obs",
    [
        ("Kendi buldu", "independent", ["enjoyed"]),
        ("Gösterdim, sonra yaptı", "assisted", ["needed_modeling"]),
        ("Yapamadı", "not_done", ["refused"]),
        ("YAPAMADI ama kendi denedi", "not_done", ["refused"]),
        ("İpucu verince oldu", "assisted", ["needed_modeling"]),
        ("asdf qwer", "unclear", []),
    ],
)
def test_mock_note_rules(parent, note, outcome, obs):
    p = plan(parent, None).json()
    r = attempt(parent, p["id"], note=note)
    assert r.status_code == 201
    a = r.json()
    assert (a["input"], a["outcome"], a["observations"], a["analysis_source"]) == ("note", outcome, obs, "mock")
    assert a["summary"] == "Mock özet: veli notu kaydedildi." and a["note"] == note


@pytest.mark.parametrize("fault", ["spark_timeout", "spark_invalid"])
def test_note_fault(parent, fault):
    p = plan(parent, None).json()
    r = parent.post("/api/v1/parent/attempts", json={"plan_id": p["id"], "note": "Kendi yaptı"},
                    headers={"X-Test-Fault": fault})
    a = r.json()
    assert r.status_code == 201
    assert (a["outcome"], a["observations"], a["summary"], a["analysis_source"]) == ("unclear", [], None, "none")


def test_note_length(parent):
    p = plan(parent, None).json()
    assert attempt(parent, p["id"], note="   ").status_code == 422
    assert attempt(parent, p["id"], note="a" * 1001).status_code == 422


def test_concurrent_same_attempt_single_record(app, parent):
    p = plan(parent, None).json()
    results = []

    def go():
        results.append(attempt(parent, p["id"], note="Kendi yaptı").status_code)

    ts = [threading.Thread(target=go) for _ in range(5)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert sorted(results) == [200, 200, 200, 200, 201]
    conn = sqlite3.connect(app.state.settings.sqlite_path)
    assert conn.execute("SELECT COUNT(*) FROM attempts WHERE plan_id = ?", (p["id"],)).fetchone()[0] == 1


# --- Başka ilişki / öğretmen -----------------------------------------------------

def test_other_relation_hidden(parent, teacher):
    assert attempt(parent, "pl_other", outcome="assisted").status_code == 404
    ids = [a["id"] for a in parent.get("/api/v1/parent/attempts").json()["attempts"]]
    assert "at_other" not in ids
    assert teacher.post("/api/v1/teacher/notes", json={"student_id": "s_other", "text": "x"}).status_code == 404
    dash = teacher.get("/api/v1/teacher/dashboard").json()
    assert [s["id"] for s in dash["students"]] == ["s_demo", "s_demo2"]
    assert all(a["id"] != "at_other" for a in dash["attempts"])


def test_teacher_dashboard_and_note(parent, teacher):
    d = teacher.get("/api/v1/teacher/dashboard").json()
    assert d["teacher_name"] == "Elif Hanım" and d["center_name"] == "Demo Rehabilitasyon Merkezi"
    s = d["students"][0]
    assert s["invite_code"] == INVITE and s["profile"]["age_band"] == "5_6"
    assert teacher.post("/api/v1/teacher/notes", json={"student_id": "s_demo", "text": ""}).status_code == 422
    assert teacher.post("/api/v1/teacher/notes", json={"student_id": "s_demo", "text": "a" * 501}).status_code == 422
    r = teacher.post("/api/v1/teacher/notes", json={"student_id": "s_demo", "text": "  Harika gidiyorsunuz.  "})
    assert r.status_code == 201
    n = r.json()
    assert set(n) == {"id", "student_id", "text", "created_at"} and n["text"] == "Harika gidiyorsunuz."
    assert parent.get("/api/v1/parent/home").json()["teacher_note"] == n


# --- Çok öğrenci -------------------------------------------------------------------

def test_second_demo_student_seed(teacher):
    d = teacher.get("/api/v1/teacher/dashboard").json()
    ela = next(s for s in d["students"] if s["id"] == "s_demo2")
    assert ela["label"] == "Ela" and ela["invite_code"] == INVITE2 and ela["profile"] is None
    assert all(a["student_id"] != "s_demo2" for a in d["attempts"])  # hazır denemesi yok


def test_attempt_has_student_id_and_is_scoped(app, parent, teacher):
    p = plan(parent, None).json()
    a = attempt(parent, p["id"], outcome="assisted")
    assert a.status_code == 201 and a.json()["student_id"] == "s_demo"

    ela = _client(app)
    assert register(ela, invite=INVITE2.lower(), name="Ela Veli").status_code == 201
    assert ela.post("/api/v1/parent/onboarding", json=answers_body()).status_code == 200
    pe = plan(ela, None).json()
    ae = attempt(ela, pe["id"], outcome="independent")
    assert ae.status_code == 201 and ae.json()["student_id"] == "s_demo2"

    mine = parent.get("/api/v1/parent/attempts").json()["attempts"]
    assert mine and all(x["student_id"] == "s_demo" for x in mine)
    assert ae.json()["id"] not in {x["id"] for x in mine}
    theirs = ela.get("/api/v1/parent/attempts").json()["attempts"]
    assert [x["id"] for x in theirs] == [ae.json()["id"]]

    d = teacher.get("/api/v1/teacher/dashboard").json()
    assert [s["id"] for s in d["students"]] == ["s_demo", "s_demo2"]
    by_id = {x["id"]: x["student_id"] for x in d["attempts"]}
    assert by_id[a.json()["id"]] == "s_demo" and by_id[ae.json()["id"]] == "s_demo2"
    assert "at_other" not in by_id and all(x["student_id"] in ("s_demo", "s_demo2") for x in d["attempts"])
    ela.__exit__(None, None, None)


def test_invite_codes_resync_on_restart_even_if_swapped(tmp_path):
    from app.main import create_app
    from conftest import make_settings
    for a, b in (("AAA1", "BBB2"), ("BBB2", "AAA1")):
        c = _client(create_app(make_settings(tmp_path, INVITE_CODE=a, INVITE_CODE_2=b)))
        t = c.post("/api/v1/session", json={"role": "teacher", "access_code": TEACHER})
        assert t.status_code == 200
        codes = {s["id"]: s["invite_code"] for s in c.get("/api/v1/teacher/dashboard").json()["students"]}
        assert codes == {"s_demo": a, "s_demo2": b}
        c.__exit__(None, None, None)


def test_invite_code_2_config():
    from app.config import ConfigError, load_settings
    mock = load_settings({"APP_MODE": "mock"})
    assert mock.invite_code_2 == "ELA2026" and mock.invite_code != mock.invite_code_2
    live = {"APP_MODE": "live", "OPENROUTER_API_KEY": "k", "GLIMMER_MODEL": "g", "SPARK_MODEL": "s",
            "TEACHER_CODE": "1", "PARENT_CODE": "2", "INVITE_CODE": "DENIZ", "SESSION_SECRET": "x",
            "APP_ORIGIN": "http://a"}
    with pytest.raises(ConfigError) as e:
        load_settings(live)
    assert "INVITE_CODE_2" in str(e.value)
    for dup in ("DENIZ", " deniz "):
        with pytest.raises(ConfigError) as e:
            load_settings(dict(live, INVITE_CODE_2=dup))
        assert "aynı olamaz" in str(e.value)
    assert load_settings(dict(live, INVITE_CODE_2="ELA")).invite_code_2 == "ELA"


def test_no_photo_or_note_in_db(app, parent):
    upload(parent, "safe_1.jpg")
    p = plan(parent, None).json()
    attempt(parent, p["id"], note="Deniz kendi yaptı")
    conn = sqlite3.connect(app.state.settings.sqlite_path)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(analyses)")}
    assert not {"photo", "image", "data"} & cols
    for (blob,) in conn.execute("SELECT candidate_ids FROM analyses"):
        assert len(blob) < 200


def test_live_mode_requires_settings(tmp_path):
    from app.config import ConfigError, load_settings
    with pytest.raises(ConfigError) as e:
        load_settings({"APP_MODE": "live", "SQLITE_PATH": str(tmp_path / "x.db")})
    assert "GLIMMER_API_KEY" in str(e.value) and "SPARK_API_KEY" in str(e.value)


def test_mock_mode_makes_no_network_calls(app, parent, monkeypatch):
    import httpx

    def boom(*a, **k):
        raise AssertionError("mock modda dış ağ çağrısı yapıldı")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", boom)
    assert app.state.model_client is None
    a = upload(parent, "safe_1.jpg").json()
    p = plan(parent, a["analysis_id"]).json()
    assert attempt(parent, p["id"], note="kendi yaptı").status_code == 201


def test_malformed_json_is_422(parent):
    r = parent.post("/api/v1/parent/plans", content=b"{bozuk", headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = parent.post("/api/v1/parent/plans", content="{\"a\": \"Tünel\"}".encode("cp1254"),
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


# --- v3.1 yarı açık tanıma ------------------------------------------------------

def test_open_recognition_example(parent):
    a = upload(parent, "open_table.jpg").json()
    assert a["status"] == "ready"
    assert a["candidates"] == [{"id": "d_mock_1", "label": "Oyuncak dinozor"}, {"id": "d_mock_2", "label": "Tahta kaşık"}]
    assert a["excluded"] == [{"id": "size_small", "label": "Kalem"}]
    p = plan(parent, a["analysis_id"], ["d_mock_1", "d_mock_2"]).json()
    assert (p["goal_id"], p["method_id"]) == ("g_instruction", "meth_instr_give")
    assert p["steps"] == ["Masaya bir dinozor koyun ve çocuğun dikkatini çekin.",
                          "Elinizi uzatıp \"dinozoru ver\" deyin ve 5 saniye bekleyin."]
    assert p["materials"] == [{"id": "d_mock_1", "label": "Oyuncak dinozor"}]
    alt = plan(parent, a["analysis_id"], ["d_mock_1", "d_mock_2"], exclude="meth_instr_give").json()
    assert (alt["goal_id"], alt["method_id"]) == ("g_instruction", "meth_instr_show")


def test_dynamic_id_rules(app, parent):
    a = upload(parent, "open_table.jpg").json()
    r = plan(parent, None, ["d_mock_1"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    other = upload(parent, "safe_1.jpg").json()
    assert plan(parent, other["analysis_id"], ["d_mock_1"]).status_code == 422  # başka analizin ID'si
    p = plan(parent, a["analysis_id"], ["d_mock_2"]).json()
    conn = sqlite3.connect(app.state.settings.sqlite_path)
    conn.execute("UPDATE analyses SET expires_at = '2000-01-01T00:00:00Z'")
    conn.commit(); conn.close()
    r = plan(parent, a["analysis_id"], ["d_mock_1"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "STALE_ANALYSIS"
    # Plan, analiz süresi dolsa da dinamik malzemenin adını gösterir; sonuç da kaydedilir.
    assert p["materials"] == [{"id": "d_mock_2", "label": "Tahta kaşık"}]
    at = attempt(parent, p["id"], outcome="independent")
    assert at.status_code == 201 and at.json()["method_title"]


def test_materials_endpoint_is_catalog_only(parent):
    ids = [m["id"] for m in parent.get("/api/v1/materials").json()["materials"]]
    assert len(ids) == 26 and "m_cup" in ids and "m_napkin" in ids and not any(i.startswith("d_") for i in ids)


def test_migration_adds_columns_to_old_db(tmp_path):
    import sqlite3 as s3
    from conftest import make_settings
    from app.db import SCHEMA, init_db
    old = SCHEMA.replace("  dynamic_materials TEXT NOT NULL DEFAULT '{}',\n", "").replace("  materials TEXT,\n", "")
    st = make_settings(tmp_path)
    conn = s3.connect(st.sqlite_path); conn.executescript(old); conn.close()
    init_db(st)
    conn = s3.connect(st.sqlite_path)
    assert "dynamic_materials" in {r[1] for r in conn.execute("PRAGMA table_info(analyses)")}
    assert "materials" in {r[1] for r in conn.execute("PRAGMA table_info(plans)")}
