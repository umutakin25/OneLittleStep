"""Sözleşme v5 / v5.1: etkinliği Spark yazar (yalnız canlı), denetleyici, fallback kalıpları, gen_ mock öneki."""
from __future__ import annotations

import json
import re
import sqlite3

import pytest

from app.ai import generator as gen
from app.ai.client import ModelError
from app.ai.rules import HistoryItem
from app.catalog import load_catalog
from app.main import create_app
from app.profile import goal_states
from conftest import PARENT_EMAIL, TEACHER_EMAIL, _client, logged_in, make_settings, plan, upload
from test_live_paths import FakeClient, _o

CAT = load_catalog()
DEMO_ANSWERS = {"q_one_step": "sometimes", "q_matching": "not_yet", "q_age_band": "4_5"}
STATES = goal_states(CAT, DEMO_ANSWERS)
API = "/api/v1"


def mats_with(**colors):
    return CAT.lookup(None, colors)


# Varsayılan son planlar: dört yaklaşım kullanılmış, "play" hiç → sunucu her hedefe play verir (v5.3).
RECENT_PLAY = ["verbal", "model", "choice", "imitation"]


def ctx(mids=("m_cup_pair", "m_book", "m_bowl"), *, mats=None, notes=(), history=(), week=None, exclude=None,
        exclude_method_id=None, only_goal=None, states=None, recent=None):
    return gen.GenContext(
        mids=list(mids), mats=mats or CAT.materials, goal_states=states or STATES, week_counts=week or {},
        history=list(history), profile_codes={}, age_band="4_5", teacher_notes=list(notes),
        exclude_approach=exclude, exclude_method_id=exclude_method_id, only_goal=only_goal,
        recent_plan_approaches=list(RECENT_PLAY if recent is None else recent),
    )


def act(**kw):
    base = {
        "goal_id": "g_concepts", "based_on_note": False, "approach": "play", "title": "İçine, dışına",
        "steps": ["Kaseyi masaya koyun, yanına bardağı bırakın.",
                  "\"Bardağı kasenin içine koy\" deyin, sonra \"Şimdi dışına çıkar\" deyin.",
                  "Her doğru hamlede birlikte alkışlayın."],
        "materials_used": ["m_cup_pair", "m_bowl"], "duration_min": 5, "reason_code": "R_FIRST_TRY",
    }
    base.update(kw)
    return base


def validate(raw, c=None):
    c = c or ctx()
    return gen.validate_generated(CAT, raw, c, gen.eligible_goals(CAT, c))


def reject_code(raw, c=None):
    with pytest.raises(gen.GenReject) as e:
        validate(raw, c)
    return e.value.code


# --- Katalog ---------------------------------------------------------------------

def test_goals_v2_catalog():
    ids = [g["id"] for g in CAT.goals]
    assert ids == ["g_instruction", "g_matching", "g_imitation", "g_naming", "g_turn_taking", "g_joint_attention",
                   "g_concepts", "g_sorting", "g_counting", "g_attributes"]
    by = CAT.goals_by_id
    assert by["g_instruction"]["question_id"] == "q_one_step" and by["g_matching"]["question_id"] == "q_matching"
    assert all(by[g]["question_id"] is None for g in ids[2:])
    assert set(by["g_concepts"]["needs_tags"]) == {"container"} and by["g_concepts"]["min_materials"] == 2
    assert {m["id"]: m["approach"] for m in CAT.methods} == {
        "meth_instr_give": "verbal", "meth_instr_show": "verbal", "meth_instr_put_in": "verbal",
        "meth_match_same": "choice", "meth_match_distractor": "choice"}
    assert CAT.approach_labels == {"verbal": "Sözel yönerge", "model": "Model olma", "choice": "Seçim yapma",
                                   "imitation": "Taklit", "play": "Oyun içinde"}
    assert CAT.goal_reason_texts["G_TEACHER_NOTE"] == "Öğretmeninizin notuna göre seçildi"
    assert len(CAT.templates) == 15 and {t["goal_id"] for t in CAT.templates} == set(ids)


@pytest.mark.parametrize("mids, expected", [
    (["m_book"], ["g_instruction", "g_imitation", "g_naming", "g_turn_taking", "g_joint_attention"]),
    (["m_cup_pair"], ["g_instruction", "g_matching", "g_imitation", "g_naming", "g_turn_taking",
                      "g_joint_attention", "g_counting"]),
    # v5.3: farklı adlı iki malzeme eşleştirmeye uymaz; kase (medium) kitaptan (medium) büyük değil
    (["m_book", "m_ball"], ["g_instruction", "g_imitation", "g_naming", "g_turn_taking",
                            "g_joint_attention", "g_sorting", "g_counting", "g_attributes"]),
    (["m_bowl", "m_book"], ["g_instruction", "g_imitation", "g_naming", "g_turn_taking", "g_joint_attention",
                            "g_sorting", "g_counting", "g_attributes"]),
    (["m_bowl", "m_spoon"], ["g_instruction", "g_imitation", "g_naming", "g_turn_taking", "g_joint_attention",
                             "g_concepts", "g_sorting", "g_counting", "g_attributes"]),
])
def test_goal_eligibility(mids, expected):
    assert sorted(g["id"] for g in gen.eligible_goals(CAT, ctx(mids))) == sorted(expected)


def test_goal_order_week_then_suggested_then_catalog():
    c = ctx(week={"g_instruction": 1, "g_matching": 0, "g_imitation": 0})
    order = [g["id"] for g in gen.eligible_goals(CAT, c)]
    # bu hafta denemesi olmayanlar önce; aralarında suggested (g_matching) önce; sonra katalog sırası
    assert order[0] == "g_matching" and order[1] == "g_imitation" and order[-1] == "g_instruction"


# --- Denetleyici ---------------------------------------------------------------

def test_valid_activity_accepted():
    out = validate(act())
    assert out.goal_id == "g_concepts" and out.approach == "play"


@pytest.mark.parametrize("raw, code", [
    (act(materials_used=["m_ball"]), "material_not_confirmed"),
    (act(materials_used=["m_book"]), "material_not_in_steps"),
    (act(steps=["Bardağı kaseye koyun ve ağzına götürmesine izin vermeyin.", "Kaseyi verin."]), "banned_term"),
    (act(steps=["Bardağı kaseye koyun.", "Kaseyi yere fırlatın ve yakalayın."]), "banned_term"),
    (act(steps=["Kaseyi masaya koyun.", "Bardağı ona verin, terapi gibi düşünmeyin."]), "banned_term"),
    (act(steps=["Kaseyi koyun.", "Bardağı verin.", "Alkışlayın hep birlikte.", "Bir daha yapın lütfen."]), "schema"),
    (act(steps=["Kaseyi masaya koyun, " + "x" * 141, "Bardağı verin lütfen."]), "step_length"),
    (act(steps=["Kaseyi masaya koyun, bardağı bırakın.", "Bakın: https://ornek.com"]), "forbidden_content"),
    (act(steps=["Kaseyi masaya koyun, bardağı bırakın.", "Yazın: veli@ornek.com"]), "forbidden_content"),
    (act(steps=["Kaseyi masaya koyun, bardağı bırakın.", "Birlikte alkışlayın 🎉"]), "forbidden_content"),
    (act(steps=["Kaseyi masaya koyun, bardağı {bırakın}."]), "forbidden_content"),
    (act(title="x" * 51), "schema"),
    (act(duration_min=11), "schema"),
    (act(extra=1), "schema"),
    (act(goal_id="g_nope"), "goal_not_eligible"),
    (act(based_on_note=True), "based_on_note_without_notes"),
    (act(reason_code="R_NOPE"), "reason_code"),
    (act(steps=["Kaseyi masaya koyun, yanına bardağı bırakın.", "\"Kırmızı olanı ver\" deyin."]), "color_mismatch"),
])
def test_validator_rejects(raw, code):
    assert reject_code(raw) == code


def test_validator_goal_must_be_in_eligible_list():
    c = ctx(["m_book"])  # g_concepts uygun değil
    assert reject_code(act(goal_id="g_concepts", materials_used=["m_book"], steps=["Kitabı masaya koyun."]),
                       c) == "goal_not_eligible"


def test_validator_verbal_goal_rejects_model():
    states = goal_states(CAT, {"q_one_step": "yes", "q_matching": "yes"})
    c = ctx(states=states)
    raw = act(goal_id="g_instruction", approach="model")
    assert reject_code(raw, c) == "support_level"
    assert validate(dict(raw, approach="play"), c).approach == "play"
    # verbal hedefte sunucu model yaklaşımını hiç vermez
    assert gen.goal_approach(CAT, ctx(states=states, recent=["verbal", "choice", "imitation", "play"]),
                             "g_instruction") != "model"


def test_validator_excluded_approach():
    assert reject_code(act(), ctx(exclude="play")) == "excluded_approach"


def test_validator_colors_only_from_materials():
    m = mats_with(m_cup_pair="yeşil", m_bowl="kırmızı")
    c = ctx(mats=m)
    ok = act(goal_id="g_attributes", steps=["Kaseyi ve bardağı yan yana koyun.", "\"Yeşil olanı ver\" deyin.",
                                            "Kırmızıyı da gösterip övün."])
    assert validate(ok, c).goal_id == "g_attributes"
    bad = dict(ok, steps=["Kaseyi ve bardağı yan yana koyun.", "\"Mavi olanı ver\" deyin."])
    assert reject_code(bad, c) == "color_mismatch"
    # "sarılın" (sarılmak) renk sayılmaz
    hug = dict(ok, steps=["Kaseyi ve bardağı yan yana koyun.", "Verince sarılın ve övün."])
    assert validate(hug, c)


def test_banned_terms_word_start_and_allowed_phrases():
    s = CAT.safety
    assert gen.banned_hit("bardağı yutmasın", s) == "yut*"
    assert gen.banned_hit("yeşil kaseyi verin", s) is None  # "ye" yalnız tam kelime
    assert gen.banned_hit("yemek kaşığını gösterin", s) is None  # izinli ifade
    assert gen.banned_hit("yemek yiyin", s) is not None
    assert gen.banned_hit("gün boyunca oynayın", s) is None and gen.banned_hit("boynuna takın", s) == "boynu*"
    assert gen.banned_hit("tanıdık bir oyun", s) is None


def test_material_name_is_not_banned():
    """Malzeme adı ("Yemek kaşığı") ret sebebi olmaz."""
    c = ctx(["m_spoon", "m_bowl"])
    raw = act(materials_used=["m_spoon", "m_bowl"],
              steps=["Yemek kaşığını kaseye koyun.", "\"Kaşığı çıkar\" deyin ve bekleyin."])
    assert validate(raw, c)


# --- Spark çağrısı: yeniden deneme, bütçe, notlar -----------------------------------------

class Client:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        self.settings = type("S", (), {"spark_model": "s", "spark_api_key": "k"})()

    def chat_json(self, **kw):
        self.calls.append(kw)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r(kw) if callable(r) else r


def test_first_reject_then_second_accepted(caplog):
    cl = Client(act(materials_used=["m_ball"]), act())
    with caplog.at_level("INFO", logger="ols.http"):
        g = gen.generate_live(cl, CAT, ctx(), "rid")
    assert g is not None and g.source == "spark" and g.method_id == "gen_play" and g.method_version == 0
    assert len(cl.calls) == 2
    second = cl.calls[1]["messages"][1]["content"]
    assert second.endswith("Previous answer was rejected: material_not_confirmed. Fix it.")
    assert "gen_reject=material_not_confirmed" in caplog.text and "m_ball" not in caplog.text
    assert cl.calls[0]["stage"] == "spark_generate" and cl.calls[0]["budget"] == 16.0


def test_two_rejects_give_none_and_fallback_template():
    cl = Client(act(goal_id="g_nope"), act(goal_id="g_nope"))
    c = ctx()
    assert gen.generate_live(cl, CAT, c, "rid") is None and len(cl.calls) == 2
    fb = gen.fallback_template(CAT, c)
    assert fb.source == "fallback" and fb.method_id.startswith("tpl_")


def test_model_timeout_no_retry():
    cl = Client(ModelError("timeout"), act())
    assert gen.generate_live(cl, CAT, ctx(), "rid") is None and len(cl.calls) == 1


def test_invalid_json_is_retried():
    cl = Client(ModelError("invalid"), act())
    assert gen.generate_live(cl, CAT, ctx(), "rid").source == "spark"


def _timed(t, seconds, resp):
    def f(kw):
        t[0] += seconds
        return resp
    return f


def test_v52_budgets_16s_call_22s_total_retry_needs_6s():
    t = [0.0]
    clock = lambda: t[0]  # noqa: E731
    # ilk ret 10. saniyede: 12 sn kaldı → ikinci çağrı kalan süreyle (12 sn) yapılır ve kabul edilir
    cl = Client(_timed(t, 10.0, act(goal_id="g_nope")), _timed(t, 5.0, act()))
    g = gen.generate_live(cl, CAT, ctx(), "rid", clock=clock)
    assert g.source == "spark" and [c["budget"] for c in cl.calls] == [16.0, pytest.approx(12.0)]
    # ilk ret 16. saniyede: tam 6 sn kaldı → ikinci çağrı yapılır (6 sn bütçeyle)
    t[0] = 0.0
    cl = Client(_timed(t, 16.0, act(goal_id="g_nope")), _timed(t, 3.0, act()))
    assert gen.generate_live(cl, CAT, ctx(), "rid", clock=clock).source == "spark"
    assert cl.calls[1]["budget"] == pytest.approx(6.0)
    # ilk ret 16,5. saniyede: 5,5 sn kaldı → ikinci çağrı yok, fallback
    t[0] = 0.0
    cl = Client(_timed(t, 16.5, act(goal_id="g_nope")), act())
    assert gen.generate_live(cl, CAT, ctx(), "rid", clock=clock) is None and len(cl.calls) == 1
    # ikinci cevap 22 saniyeyi aşarsa kabul edilmez
    t[0] = 0.0
    cl = Client(_timed(t, 10.0, act(goal_id="g_nope")), _timed(t, 12.5, act()))
    assert gen.generate_live(cl, CAT, ctx(), "rid", clock=clock) is None and len(cl.calls) == 2


def test_v52_slow_but_valid_first_answer_accepted():
    """Canlıda 12 sn'yi aşan ama 16 sn içinde gelen cevaplar artık kabul edilir."""
    t = [0.0]
    cl = Client(_timed(t, 15.0, act()))
    assert gen.generate_live(cl, CAT, ctx(), "rid", clock=lambda: t[0]).source == "spark"


def test_client_caps_spark_generate_at_16s(tmp_path):
    """İstemci: generator 16'dan büyük bütçe verse de spark_generate en fazla 16 sn bekler."""
    from app.ai.client import OpenRouterClient
    c = OpenRouterClient(make_settings(tmp_path))
    assert c.budget_for("spark_generate") == 16.0 and c.budget_for("spark_note") == 12.0
    c.close()


def test_spark_input_and_prompt():
    c = ctx(mats=mats_with(m_bowl="mavi"), notes=[{"text": "[çocuk] renklerle çalışsın", "days_ago": 2}],
            history=[HistoryItem("g_concepts", "gen_play", "assisted", ())], exclude="model")
    cl = Client(act(based_on_note=True))
    g = gen.generate_live(cl, CAT, c, "rid")
    assert g.based_on_note is True
    call = cl.calls[0]
    system = call["messages"][0]["content"]
    assert system == gen.SYSTEM and "teacher_notes are newest first; the newest note matters most" in system
    assert "Return only the JSON object." in system and "example" not in json.dumps(call["schema"])
    data = json.loads(call["messages"][1]["content"].split("\n", 1)[1])
    assert set(data) == {"eligible_goals", "teacher_notes", "age_band", "profile_codes", "materials",
                         "exclude_approach"}
    eg = {g["id"]: g for g in data["eligible_goals"]}
    assert set(eg["g_concepts"]) == {"id", "approach", "title", "description", "support_level", "suggested",
                                     "attempts_this_week", "recent_attempts"}
    assert {g["approach"] for g in data["eligible_goals"]} == {"play"}  # v5.3: sunucunun seçtiği yaklaşım
    assert "use exactly the approach given for the goal you choose" in system
    assert "Only ask to put an object inside a container if the container's size is larger" in system
    assert eg["g_concepts"]["recent_attempts"] == [{"approach": "play", "outcome": "assisted"}]
    assert data["teacher_notes"] == [{"text": "[çocuk] renklerle çalışsın", "days_ago": 2}]
    bowl = next(m for m in data["materials"] if m["id"] == "m_bowl")
    assert bowl == {"id": "m_bowl", "label": "Plastik kase", "phrase": "kase", "phrase_acc": "kaseyi",
                    "tags": ["graspable", "container"], "color": "mavi", "size": "medium"}
    assert data["exclude_approach"] == "model" and "model" not in call["schema"]["properties"]["approach"]["enum"]
    assert call["schema"]["properties"]["goal_id"]["enum"] == [g["id"] for g in data["eligible_goals"]]


# --- Fallback kalıpları -----------------------------------------------------------------

TPL_MATS = {
    1: ["m_book"],
    "pair": ["m_cup_pair"],
    2: ["m_book", "m_ball"],
    "container": ["m_bowl", "m_spoon"],
    "same": ["d_a", "d_b"],
}
SAME = {"d_a": {"label": "Bardak", "phrase": "bardak", "phrase_acc": "bardağı", "tags": ["graspable"],
                "color": None, "size": "medium"},
        "d_b": {"label": "bardak ", "phrase": "bardak", "phrase_acc": "bardağı", "tags": ["graspable"],
                "color": None, "size": "medium"}}


def _mids_for(tpl):
    tags = tpl.get("needs_tags", [])
    if "pair" in tags:
        return TPL_MATS["pair"]
    if "container" in tags:
        return TPL_MATS["container"]
    if tpl.get("needs_same_label"):
        return TPL_MATS["same"]
    return TPL_MATS[2] if tpl["min_materials"] == 2 else TPL_MATS[1]


@pytest.mark.parametrize("tpl", CAT.templates, ids=[t["id"] for t in CAT.templates])
def test_every_fallback_template_renders(tpl):
    mids = _mids_for(tpl)
    mats = {**mats_with(m_book="kırmızı", m_ball="mavi"), **SAME}
    slots = gen._template_slots(tpl, mids, mats)
    assert slots is not None
    steps, used = gen.render_template(tpl, slots, mats)
    assert 1 <= len(steps) <= 3 and used
    for s in steps:
        assert "{" not in s and "}" not in s, s
        assert s[0].isupper() or s[0] == '"', s
        assert 10 <= len(s) <= 160
        assert gen.banned_hit(s, CAT.safety) is None
    assert all(m in mids for m in used)


def test_fallback_template_texts():
    mats = mats_with(m_book="kırmızı", m_ball="mavi")
    t = CAT.templates_by_id
    assert gen.render_template(t["tpl_give"], {"m1": "m_book", "m2": "m_book"}, mats)[0][:2] == [
        "Kitabı masaya koyun.", "Elinizi uzatıp \"Kitabı ver\" deyin."]
    assert gen.render_template(t["tpl_put_in"], {"m1": "m_bowl", "m2": "m_book", "c": "m_bowl", "o": "m_book"},
                               mats)[0][0] == "Kaseyi masaya koyun, kitabı yanına bırakın."
    assert gen.render_template(t["tpl_where"], {"m1": "m_book", "m2": "m_ball"}, mats)[0][1] == \
        "\"Kitap nerede?\" diye sorun ve göstermesini bekleyin."
    assert gen.render_template(t["tpl_color"], {"m1": "m_book", "m2": "m_ball"}, mats)[0][1] == \
        "\"Mavi olanı ver\" deyin."


def test_color_template_needs_two_different_colors():
    tpl = CAT.templates_by_id["tpl_color"]
    assert gen._template_slots(tpl, ["m_book", "m_ball"], CAT.materials) is None
    assert gen._template_slots(tpl, ["m_book", "m_ball"], mats_with(m_book="mavi", m_ball="mavi")) is None
    assert gen._template_slots(tpl, ["m_book", "m_ball"], mats_with(m_book="mavi", m_ball="sarı")) is not None


def test_fallback_prefers_unused_approach_and_next_goal():
    hist = [HistoryItem("g_instruction", "tpl_give", "assisted", ())]
    c = ctx(["m_book"], history=hist, only_goal="g_instruction")
    # g_instruction'da tek malzemeyle yalnız tpl_give tutar (verbal, kullanıldı) → gevşetilmiş ikinci tur
    assert gen.fallback_template(CAT, c).method_id == "tpl_give"
    c = ctx(["m_bowl", "m_spoon"], history=hist)
    fb = gen.fallback_template(CAT, c)
    assert fb.goal_id == gen.eligible_goals(CAT, c)[0]["id"]
    c = ctx(["m_bowl", "m_spoon"], history=hist, only_goal="g_instruction", exclude_method_id="tpl_give",
            exclude="verbal")
    fb = gen.fallback_template(CAT, c)
    assert (fb.method_id, fb.approach, fb.reason_code) == ("tpl_put_in", "model", "R_ALTERNATIVE")


# --- Uç nokta (canlı, sahte Spark) ---------------------------------------------------------

@pytest.fixture
def live(tmp_path):
    settings = make_settings(tmp_path, APP_MODE="live", OPENROUTER_API_KEY="k", GLIMMER_MODEL="g",
                             SPARK_MODEL="s", DEMO_MODE="true")
    app = create_app(settings)
    c = _client(app)  # her istemci açılışı model istemcisini yeniden kurar: sahte istemci en sonda
    t = _client(app)
    fake = FakeClient(settings)
    app.state.model_client.close()
    app.state.model_client = fake
    assert c.post(f"{API}/auth/demo", json={"account": "parent"}).status_code == 200
    assert t.post(f"{API}/auth/demo", json={"account": "teacher"}).status_code == 200
    yield app, c, t, fake


def _sent(fake):
    """Son Spark çağrısının girdisi (yeniden denemede sona eklenen ret cümlesi hariç)."""
    return json.JSONDecoder().raw_decode(fake.calls[-1]["messages"][1]["content"].split("\n", 1)[1])[0]


def _pick_first(kw_schema_goal="first"):
    """Şemadaki ilk hedefi seçen, malzemeleri kullanan sahte Spark."""
    def respond(schema, data):
        g = schema["properties"]["goal_id"]["enum"][0]
        ap = data["eligible_goals"][0]["approach"]  # v5.3: sunucunun verdiği yaklaşım
        mats = data["materials"]
        return {"goal_id": g, "based_on_note": False, "approach": ap, "title": "Birlikte oynayalım",
                "steps": [f"{m['phrase_acc'].capitalize()} masaya koyun." for m in mats[:2]],
                "materials_used": [m["id"] for m in mats[:2]], "duration_min": 5, "reason_code": "R_FIRST_TRY"}
    return respond


class DynamicFake(FakeClient):
    def __init__(self, settings, fn):
        super().__init__(settings)
        self.fn = fn

    def chat_json(self, **kw):
        if kw["stage"] != "spark_generate":
            return super().chat_json(**kw)
        self.calls.append({"stage": kw["stage"], "messages": kw["messages"], "schema": kw["schema"]})
        data = json.loads(kw["messages"][1]["content"].split("\n", 1)[1])
        return self.fn(kw["schema"], data)


def test_live_plan_spark_activity(live):
    app, c, t, fake = live
    fake.responses["spark_generate"] = act(approach="verbal")  # planı olmayan öğrenci: sunucu verbal verir
    r = plan(c, None, ["m_cup_pair", "m_book", "m_bowl"])
    p = r.json()
    assert r.status_code == 201
    assert {g["approach"] for g in _sent(fake)["eligible_goals"]} == {"verbal"}
    assert (p["source"], p["goal_id"], p["method_id"], p["method_version"]) == ("spark", "g_concepts",
                                                                                "gen_verbal", 0)
    assert (p["title"], p["method_title"], p["approach"], p["based_on_note"]) == (
        "İçine, dışına", "İçine, dışına", "verbal", False)
    assert p["goal_title"] == "İç/dış, üst/alt kavramları" and p["duration_min"] == 5
    assert [m["id"] for m in p["materials"]] == ["m_cup_pair", "m_bowl"]
    sent = fake.calls[-1]["messages"][1]["content"]
    assert "Deniz" not in sent and "Ayşe" not in sent and "s_demo" not in sent
    # seed notu ("Merhaba Ayşe Hanım, ...") veli adı maskeli gider
    assert _sent(fake)["teacher_notes"][0]["text"].startswith("Merhaba [veli], evde")
    # deneme: yöntem başlığı plandan, yaklaşım geçmişe girer
    a = c.post(f"{API}/parent/attempts", json={"plan_id": p["id"], "outcome": "assisted"}).json()
    assert (a["method_id"], a["method_title"], a["goal_title"]) == ("gen_verbal", "İçine, dışına",
                                                                     "İç/dış, üst/alt kavramları")
    # "Başka yöntem dene": verbal dışarıda; son planlarda kullanılmamış ilk yaklaşım model
    fake.responses["spark_generate"] = act(approach="model", reason_code="R_ALTERNATIVE",
                                           title="Önce ben göstereyim")
    p2 = plan(c, None, ["m_cup_pair", "m_book", "m_bowl"], exclude="gen_verbal").json()
    data = _sent(fake)
    assert data["exclude_approach"] == "verbal" and [g["id"] for g in data["eligible_goals"]] == ["g_concepts"]
    assert data["eligible_goals"][0]["approach"] == "model"
    assert data["eligible_goals"][0]["recent_attempts"] == [{"approach": "verbal", "outcome": "assisted"}]
    assert p2["method_id"] == "gen_model" and p2["reason"] == CAT.reason_texts["R_ALTERNATIVE"]
    # dashboard ve rapor 10 hedeften başlıkları okur; by_goal yalnız denemesi olanlar
    wr = c.get(f"{API}/parent/home").json()["week_report"]
    assert [b["goal_id"] for b in wr["by_goal"]] == ["g_concepts"]
    assert wr["by_goal"][0]["goal_title"] == "İç/dış, üst/alt kavramları"
    dash = t.get(f"{API}/teacher/dashboard").json()
    assert dash["attempts"][0]["method_title"] == "İçine, dışına"


def test_live_approach_mismatch_rejected(live):
    _, c, _, fake = live
    fake.responses["spark_generate"] = [act(approach="play"), act(approach="verbal")]
    p = plan(c, None, ["m_cup_pair", "m_book", "m_bowl"]).json()
    assert p["source"] == "spark" and p["approach"] == "verbal" and len(fake.calls) == 2
    assert fake.calls[1]["messages"][1]["content"].endswith(
        "Previous answer was rejected: approach_mismatch. Fix it.")


def test_live_unknown_gen_exclude_is_422(live):
    _, c, _, fake = live
    assert plan(c, None, exclude="gen_play").status_code == 422  # bu öğrenci için gen_play planı yok
    assert plan(c, None, exclude="gen_nope").status_code == 422
    assert plan(c, None, exclude="tpl_nope").status_code == 422


def test_live_two_rejects_fall_back_to_template(live):
    _, c, _, fake = live
    fake.responses["spark_generate"] = [act(goal_id="g_nope"), act(steps=["Kaseyi yere fırlatın lütfen."])]
    p = plan(c, None, ["m_cup_pair", "m_book", "m_bowl"]).json()
    assert p["source"] == "fallback" and p["method_id"].startswith("tpl_") and p["based_on_note"] is False
    assert p["title"] == CAT.templates_by_id[p["method_id"]]["title"] == p["method_title"]
    assert p["approach"] == CAT.templates_by_id[p["method_id"]]["approach"]
    assert not any("{" in s for s in p["steps"])


def test_live_timeout_falls_back(live):
    _, c, _, fake = live
    fake.responses["spark_generate"] = ModelError("timeout")
    p = plan(c, None, ["m_book"]).json()
    assert p["source"] == "fallback" and p["goal_id"] == "g_instruction" and p["method_id"] == "tpl_give"
    assert p["steps"][0] == "Kitabı masaya koyun."


def test_live_teacher_note_masked_and_based_on_note(live):
    app, c, t, fake = live
    for text in ["Deniz sırasını beklemeyi çalışsın.", "Deniz'le sayma çalışın.", "DENİZ çok iyi gidiyor.",
                 "Bu hafta Deniz'in renk ayırt etme üzerine çalışın."]:
        assert t.post(f"{API}/teacher/notes", json={"student_id": "s_demo", "text": text}).status_code == 201
    # rengi olan iki malzeme: Glimmer renkleri adaylara yazılır
    fake.responses["glimmer"] = {"objects": [
        dict(_o("Plastik kase", "kase", "kaseyi", kind="container", cid="m_bowl"), color="yeşil"),
        dict(_o("Top", "top", "topu", cid="m_ball"), color="kırmızı"),
    ], "hazards": []}
    a = upload(c, "x.jpg").json()
    assert {m["id"]: m["color"] for m in a["candidates"]} == {"m_bowl": "yeşil", "m_ball": "kırmızı"}
    fake.responses["spark_generate"] = {
        "goal_id": "g_attributes", "based_on_note": True, "approach": "verbal", "title": "Renkleri seç",
        "steps": ["Kaseyi ve topu yan yana koyun.", "\"Yeşil olanı ver\" deyin.", "Verince rengini söyleyip övün."],
        "materials_used": ["m_bowl", "m_ball"], "duration_min": 4, "reason_code": "R_FIRST_TRY"}
    p = plan(c, a["analysis_id"], ["m_bowl", "m_ball"]).json()
    assert p["source"] == "spark" and p["based_on_note"] is True and p["goal_id"] == "g_attributes"
    assert p["goal_reason"] == "Öğretmeninizin notuna göre seçildi"
    assert p["materials"] == [{"id": "m_bowl", "label": "Plastik kase", "color": "yeşil"},
                              {"id": "m_ball", "label": "Büyük yumuşak top", "color": "kırmızı"}]
    data = _sent(fake)
    notes = data["teacher_notes"]
    assert [n["text"] for n in notes] == ["Bu hafta [çocuk] renk ayırt etme üzerine çalışın.",
                                          "[çocuk] çok iyi gidiyor.", "[çocuk] sayma çalışın."]  # son 3, yeniden eskiye
    assert all(n["days_ago"] == 0 for n in notes)
    assert "Deniz" not in json.dumps(data, ensure_ascii=False) and "DENİZ" not in json.dumps(data, ensure_ascii=False)
    assert {m["id"]: m["color"] for m in data["materials"]} == {"m_bowl": "yeşil", "m_ball": "kırmızı"}
    # malzemede olmayan renk: iki kez ret → fallback (renk kalıbı iki farklı renkle tutar)
    fake.responses["spark_generate"] = [
        dict(fake_resp := {"goal_id": "g_attributes", "based_on_note": True, "approach": "choice", "title": "Renk",
                           "steps": ["Kaseyi ve topu yan yana koyun.", "\"Mavi olanı ver\" deyin."],
                           "materials_used": ["m_bowl", "m_ball"], "duration_min": 4, "reason_code": "R_FIRST_TRY"}),
        dict(fake_resp)]
    p = plan(c, a["analysis_id"], ["m_bowl", "m_ball"]).json()
    assert p["source"] == "fallback" and p["based_on_note"] is False


def test_live_based_on_note_without_notes_rejected(live):
    """Notu olmayan öğrencide based_on_note: true reddedilir (iki kez → fallback)."""
    app, c, _, fake = live
    conn = sqlite3.connect(app.state.settings.sqlite_path)
    conn.execute("DELETE FROM notes WHERE student_id = 's_demo'"); conn.commit(); conn.close()
    fake.responses["spark_generate"] = [act(based_on_note=True), act(based_on_note=True)]
    p = plan(c, None).json()
    assert p["source"] == "fallback" and p["based_on_note"] is False
    assert _sent(fake)["teacher_notes"] == []


def test_live_goal_rotation(tmp_path):
    settings = make_settings(tmp_path, APP_MODE="live", OPENROUTER_API_KEY="k", GLIMMER_MODEL="g",
                             SPARK_MODEL="s", DEMO_MODE="true")
    app = create_app(settings)
    c = _client(app)
    app.state.model_client.close()
    app.state.model_client = DynamicFake(settings, _pick_first())
    c.post(f"{API}/auth/demo", json={"account": "parent"})
    goals = []
    for outcome in ("assisted", "independent", "not_done"):
        p = plan(c, None, ["m_book", "m_bowl"]).json()
        assert p["source"] == "spark", p
        goals.append(p["goal_id"])
        c.post(f"{API}/parent/attempts", json={"plan_id": p["id"], "outcome": outcome})
    assert len(set(goals)) == 3


# --- Mock: gen_ öneki ve eski yol --------------------------------------------------------

def test_mock_gen_prefix_fixed_activity_and_alternative(parent):
    a = upload(parent, "gen_masa.jpg").json()
    safe = upload(parent, "safe_1.jpg").json()
    assert a["status"] == "ready" and [m["id"] for m in a["candidates"]] == [m["id"] for m in safe["candidates"]]
    p = plan(parent, a["analysis_id"]).json()
    assert (p["goal_id"], p["approach"], p["method_id"], p["title"], p["duration_min"], p["based_on_note"],
            p["source"]) == ("g_concepts", "play", "gen_play", "İçine, dışına", 5, False, "mock")
    assert p["steps"] == ["Kaseyi masaya koyun, yanına bardağı bırakın.",
                          "\"Bardağı kasenin içine koy\" deyin, sonra \"Şimdi dışına çıkar\" deyin.",
                          "Her doğru hamlede birlikte alkışlayın."]
    assert p["method_title"] == "İçine, dışına" and p["method_version"] == 0
    p2 = plan(parent, a["analysis_id"], exclude="gen_play").json()
    assert (p2["approach"], p2["method_id"], p2["title"]) == ("imitation", "gen_imitation", "Benim yaptığımı yap")
    assert p2["steps"] == ["Bardağı kasenin içine koyun ve çocuğunuza gösterin.",
                           "\"Sen de yap\" deyip bardağı ona uzatın."]
    assert p2["reason"] == CAT.reason_texts["R_ALTERNATIVE"]
    r = plan(parent, a["analysis_id"], exclude="gen_imitation")
    assert r.status_code == 409 and r.json()["error"]["code"] == "NO_ELIGIBLE_METHOD"


def test_mock_old_path_unchanged_with_v5_fields(parent):
    p = plan(parent, upload(parent, "safe_1.jpg").json()["analysis_id"]).json()
    assert (p["method_id"], p["title"], p["approach"], p["based_on_note"], p["source"]) == (
        "meth_instr_give", "\"Ver\" yönergesi", "verbal", False, "mock")
    assert all(m["color"] is None for m in p["materials"])
    assert all(m["color"] is None for m in parent.get(f"{API}/materials").json()["materials"])


def test_old_db_plans_get_v5_fields(tmp_path):
    """v5 öncesi plan satırı (title/approach yok) okunurken katalogdan doldurulur."""
    from app.api import _plan_public
    row = {"id": "pl_x", "goal_id": "g_matching", "goal_reason_code": "G_ONLY_ELIGIBLE",
           "method_id": "meth_match_same", "method_version": 1, "duration_min": 5,
           "support_level": "modeling_allowed", "reason_code": "R_FIRST_TRY", "material_ids": '["m_cup_pair"]',
           "materials": '[{"id": "m_cup_pair", "label": "İki aynı plastik bardak"}]', "steps": "[]",
           "source": "spark", "created_at": "2026-12-01T00:00:00Z"}

    class Row(dict):
        def keys(self):
            return list(super().keys())

    p = _plan_public(CAT, Row(row))
    assert (p["title"], p["approach"], p["based_on_note"]) == (p["method_title"], "choice", False)
    assert p["materials"] == [{"id": "m_cup_pair", "label": "İki aynı plastik bardak", "color": None}]


# --- Glimmer rengi (v5.1) --------------------------------------------------------------------

def test_glimmer_color_schema_prompt_and_candidates():
    from app.ai.vision import GlimmerObject, GlimmerOutput, _system_prompt, decide_analysis, glimmer_schema
    item = glimmer_schema(CAT)["properties"]["objects"]["items"]
    assert "color" in item["required"]
    assert item["properties"]["color"]["anyOf"][0]["enum"] == ["kırmızı", "mavi", "yeşil", "sarı", "turuncu", "mor",
                                                              "pembe", "siyah", "beyaz", "gri", "kahverengi"]
    assert "dominant colour of the object, in Turkish, from the list" in _system_prompt(CAT)

    def obj(name, phrase, acc, color, cid=None):
        return GlimmerObject(name=name, phrase=phrase, phrase_acc=acc, size="medium", graspable=True, kind="none",
                             hazard_ids=[], catalog_id=cid, color=color)

    r = decide_analysis(CAT, GlimmerOutput(objects=[obj("Kitap", "kitap", "kitabı", "mavi", "m_book"),
                                                    obj("Oyuncak araba", "araba", "arabayı", "sarı"),
                                                    obj("Küp", "küp", "küpü", None)], hazards=[]),
                        new_id=iter(["d_1", "d_2"]).__next__)
    assert r.colors == {"m_book": "mavi", "d_1": "sarı"}
    assert r.dynamic["d_1"]["color"] == "sarı" and r.dynamic["d_2"]["color"] is None
    mats = CAT.lookup(r.dynamic, r.colors)
    assert [CAT.material_public(m, mats) for m in r.candidate_ids] == [
        {"id": "m_book", "label": "Kitap", "color": "mavi"}, {"id": "d_1", "label": "Oyuncak araba", "color": "sarı"},
        {"id": "d_2", "label": "Küp", "color": None}]
    assert CAT.materials["m_book"].get("color") is None  # katalog kopyası değişmez
    with pytest.raises(Exception):
        GlimmerObject.model_validate(dict(obj("Kitap", "kitap", "kitabı", None).model_dump(), color="lacivert"))


# --- v5.3 düzeltmeleri ---------------------------------------------------------------------

def _dyn(label, size="medium", tags=("graspable",), phrase=None, acc=None):
    w = label.split()[-1].lower()
    return {"label": label, "phrase": phrase or w, "phrase_acc": acc or w, "tags": list(tags), "color": None,
            "size": size}


def test_v53_matching_needs_pair_or_same_label():
    mats = {**CAT.materials, "d_1": _dyn("Bardak"), "d_2": _dyn(" BARDAK "), "d_3": _dyn("Kaşık")}
    goals = lambda mids: [g["id"] for g in gen.eligible_goals(CAT, ctx(mids, mats=mats))]  # noqa: E731
    assert "g_matching" in goals(["d_1", "d_2"])  # aynı ad (Türkçe küçük harf, kırpılmış)
    assert "g_matching" not in goals(["d_1", "d_3"])  # farklı ad
    assert "g_matching" not in goals(["m_book", "m_ball"])
    assert "g_matching" in goals(["m_cup_pair"])  # pair
    tpl = CAT.templates_by_id["tpl_match_choice"]
    assert tpl["needs_same_label"] is True
    assert gen._template_slots(tpl, ["d_1", "d_3"], mats) is None
    assert gen._template_slots(tpl, ["d_3", "d_1", "d_2"], mats) == {"m1": "d_1", "m2": "d_2"}


def test_v53_container_must_be_larger():
    mats = {**CAT.materials,
            "d_case": _dyn("Kalem kutusu", "small", ("graspable", "container"), "kalem kutusu", "kalem kutusunu"),
            "d_box": _dyn("Oyuncak kutusu", "large", ("graspable", "container"), "kutu", "kutuyu"),
            "d_unsure": _dyn("Sepet", "unsure", ("graspable", "container"), "sepet", "sepeti")}
    goals = lambda mids: [g["id"] for g in gen.eligible_goals(CAT, ctx(mids, mats=mats))]  # noqa: E731
    assert "g_concepts" not in goals(["d_case", "m_notebook"])  # kalem kutusu (small) + defter (medium)
    assert "g_concepts" in goals(["m_bowl", "m_spoon"])  # kase (medium) + kaşık (small)
    assert "g_concepts" not in goals(["m_bowl", "m_book"])  # eşit boy
    assert "g_concepts" not in goals(["d_unsure", "m_spoon"])  # kabın boyutu bilinmiyor
    assert "g_concepts" in goals(["m_book", "d_box"])
    # kalıplarda {o_acc} kaptan küçük malzeme
    tpl = CAT.templates_by_id["tpl_in_out"]
    assert gen._template_slots(tpl, ["m_bowl", "m_book"], mats) is None
    slots = gen._template_slots(tpl, ["m_ball", "m_bowl", "m_spoon"], mats)
    assert (slots["c"], slots["o"]) == ("m_bowl", "m_spoon")
    assert gen.render_template(tpl, slots, mats)[0][0] == "Kaseyi masaya koyun, kaşığı yanına bırakın."


def test_v53_catalog_sizes():
    assert all(m.get("size") in ("small", "medium", "large") for m in CAT.materials.values())
    assert (CAT.materials["m_bowl"]["size"], CAT.materials["m_box"]["size"], CAT.materials["m_spoon"]["size"]) == (
        "medium", "large", "small")


def test_v53_glimmer_size_stored_and_sent(live):
    _, c, _, fake = live
    fake.responses["glimmer"] = {"objects": [
        _o("Plastik kase", "kase", "kaseyi", size="large", kind="container", cid="m_bowl"),
        _o("Kitap", "kitap", "kitabı", cid="m_book"),
        _o("Oyuncak araba", "araba", "arabayı", size="medium")], "hazards": []}
    a = upload(c, "x.jpg").json()
    did = next(m["id"] for m in a["candidates"] if m["id"].startswith("d_"))
    assert all(set(m) == {"id", "label", "color"} for m in a["candidates"])  # Material biçimi değişmedi
    fake.responses["spark_generate"] = ModelError("timeout")
    p = plan(c, a["analysis_id"], ["m_bowl", "m_book", did]).json()
    sizes = {m["id"]: m["size"] for m in _sent(fake)["materials"]}
    assert sizes == {"m_bowl": "large", "m_book": "medium", did: "medium"}  # fotoğraftaki boy katalogdakinin yerine
    assert "g_concepts" in [g["id"] for g in _sent(fake)["eligible_goals"]]  # büyük kase > kitap
    assert p["source"] == "fallback"


def test_v53_approach_rules():
    base = dict(recent=[])
    # plan yoksa sıra: verbal
    assert gen.goal_approach(CAT, ctx(**base), "g_naming") == "verbal"
    # en az kullanılan; eşitlikte en uzun süredir kullanılmayan
    assert gen.goal_approach(CAT, ctx(recent=["verbal", "model", "choice", "imitation", "play"]), "g_naming") == \
        "play"
    assert gen.goal_approach(CAT, ctx(recent=["play", "verbal", "verbal"]), "g_naming") == "model"
    # dışlanan yaklaşım ve verbal hedefte model yok
    assert gen.goal_approach(CAT, ctx(recent=[], exclude="verbal"), "g_naming") == "model"
    verbal_states = goal_states(CAT, {"q_one_step": "yes", "q_matching": "yes"})
    assert gen.goal_approach(CAT, ctx(recent=["verbal"], states=verbal_states), "g_instruction") == "choice"
    # bu hedefte son sonucu not_done olan yaklaşım (başka seçenek kaldıkça) atlanır
    hist = [HistoryItem("g_naming", "gen_verbal", "not_done", ())]
    assert gen.goal_approach(CAT, ctx(recent=[], history=hist), "g_naming") == "model"
    # tek seçenek kaldıysa not_done olan da kullanılır
    only = [HistoryItem("g_naming", f"gen_{a}", "not_done", ()) for a in ("verbal", "model", "choice", "imitation",
                                                                         "play")]
    assert gen.goal_approach(CAT, ctx(recent=[], history=only), "g_naming") == "verbal"
    hist_other = [HistoryItem("g_sorting", "gen_verbal", "not_done", ())]
    assert gen.goal_approach(CAT, ctx(recent=[], history=hist_other), "g_naming") == "verbal"


def test_v53_approach_rotation_five_plans(tmp_path):
    """Aynı öğrenci 5 planda 5 farklı yaklaşım (kısıt yokken)."""
    settings = make_settings(tmp_path, APP_MODE="live", OPENROUTER_API_KEY="k", GLIMMER_MODEL="g",
                             SPARK_MODEL="s", DEMO_MODE="true")
    app = create_app(settings)
    c = _client(app)
    app.state.model_client.close()
    app.state.model_client = DynamicFake(settings, _pick_first())
    c.post(f"{API}/auth/demo", json={"account": "parent"})
    approaches = []
    for _ in range(5):
        p = plan(c, None, ["m_book", "m_ball"]).json()
        assert p["source"] == "spark", p
        approaches.append(p["approach"])
    assert approaches == ["verbal", "model", "choice", "imitation", "play"]


def test_v53_consent_text():
    assert CAT.consent_text == (
        "Bu bilgiler teşhis için değil, evde yapılacak etkinlikleri çocuğunuza uygun hale getirmek için kullanılır "
        "ve öğretmeninizle paylaşılır. Etkinlik önerileri için fotoğraflar, notlarınız ve öğretmen notları adlar "
        "gizlenerek yapay zekâ ile işlenir; fotoğraflar saklanmaz. Dilediğiniz zaman güncelleyebilirsiniz.")
