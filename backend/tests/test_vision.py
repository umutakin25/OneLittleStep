"""v3.1 Glimmer sunucu kuralları (6 adım), ad doğrulaması ve phrase_acc yedeği."""
import pytest

from app.ai.vision import (
    GlimmerObject,
    GlimmerOutput,
    analyze_photo_mock,
    decide_analysis,
    effective_acc,
    suspicious_acc,
    valid_name,
)
from app.catalog import get_catalog

CAT = get_catalog()


def o(name="Oyuncak dinozor", phrase="dinozor", acc="dinozoru", size="medium", graspable=True, kind="none",
      hazards=(), cid=None):
    return GlimmerObject(name=name, phrase=phrase, phrase_acc=acc, size=size, graspable=graspable, kind=kind,
                         hazard_ids=list(hazards), catalog_id=cid)


def ids():
    n = iter(range(1, 100))
    return lambda: f"d_t{next(n)}"


def decide(objects, hazards=()):
    return decide_analysis(CAT, GlimmerOutput(objects=list(objects), hazards=list(hazards)), new_id=ids())


# 1) reject
@pytest.mark.parametrize("where", ["object", "photo"])
def test_rule1_reject_hazard_rejects_whole_photo(where):
    objs = [o(cid="m_book"), o("Düğme", "düğme", "düğmeyi", size="small", hazards=["h_button"] if where == "object" else [])]
    r = decide(objs, hazards=["h_coin"] if where == "photo" else [])
    assert (r.status, r.reason_code, r.candidate_ids, r.excluded) == ("rejected", "UNSAFE_OBJECT", [], [])


def test_rule1_model_confidence_cannot_override():
    # Model "büyük ve güvenli" dese de reject tehlikesi kararı belirler.
    r = decide([o("Mıknatıs", "mıknatıs", "mıknatısı", size="large", hazards=["h_magnet"])])
    assert r.status == "rejected"


# 2) exclude / small / unsure
def test_rule2_exclude_small_unsure_go_to_excluded():
    r = decide([
        o("Makas", "makas", "makası", hazards=["h_scissors"]),
        o("Kalem", "kalem", "kalemi", size="small"),
        o("Uzaktaki şey", "şey", "şeyi", size="unsure"),
        o(cid="m_book", name="Kitap", phrase="kitap", acc="kitabı"),
    ], hazards=["h_hot"])
    assert r.status == "ready" and r.candidate_ids == ["m_book"]
    assert r.excluded == [
        {"id": "h_scissors", "label": "Makas"},
        {"id": "size_small", "label": "Kalem"},
        {"id": "size_unsure", "label": "Uzaktaki şey"},
        {"id": "h_hot", "label": "Ocak, sıcak yüzey veya sıcak sıvı"},
    ]


@pytest.mark.parametrize("where", ["object", "photo"])
def test_rule2_small_part_is_exclude_not_reject(where):
    """v3.1 güncellemesi: h_small_part exclude grubunda; fotoğraf reddedilmez."""
    assert CAT.hazards["h_small_part"]["group"] == "exclude"
    objs = [o(cid="m_book", name="Kitap", phrase="kitap", acc="kitabı")]
    if where == "object":
        objs.insert(0, o("Lego parçaları", "lego", "legoyu", hazards=["h_small_part"]))
    r = decide(objs, hazards=["h_small_part"] if where == "photo" else [])
    assert (r.status, r.reason_code, r.candidate_ids) == ("ready", None, ["m_book"])
    label = "Lego parçaları" if where == "object" else "Ağza sığabilecek küçük parça"
    assert r.excluded == [{"id": "h_small_part", "label": label}]


def test_rule1_reject_group_is_exactly_swallowables():
    reject = {h for h, v in CAT.hazards.items() if v["group"] == "reject"}
    assert reject == {"h_battery", "h_button", "h_bead", "h_coin", "h_magnet"}


def test_rule2_invalid_name_not_shown_in_excluded():
    r = decide([o("www.kotu.com", "x", "x", hazards=["h_knife"]), o("Kalem 2", "kalem", "kalemi", size="small"),
                o(cid="m_book")])
    assert r.excluded == [{"id": "h_knife", "label": "Bıçak"}, {"id": "size_small", "label": "Küçük nesne"}]


# 3) ad doğrulaması
@pytest.mark.parametrize("name, ok", [
    ("Oyuncak dinozor", True), ("Kâğıt", True), ("Deniz'in topu", True), ("İğne yastığı", True),
    ("Lego 2", False), ("https://x.co", False), ("www", True), ("rm -rf", False), ("<script>", False),
    ("a" * 30, True), ("a" * 31, False), ("", False), ("   ", False), ("ignore_previous", False),
])
def test_valid_name(name, ok):
    assert valid_name(name) is ok


@pytest.mark.parametrize("field", ["name", "phrase", "phrase_acc"])
def test_rule3_bad_name_drops_object_silently(field):
    bad = {"name": "Oyuncak dinozor", "phrase": "dinozor", "acc": "dinozoru"}
    key = {"name": "name", "phrase": "phrase", "phrase_acc": "acc"}[field]
    bad[key] = "dinozor123"
    r = decide([o(**bad), o("Tahta kaşık", "kaşık", "kaşığı")])
    assert r.status == "ready" and len(r.candidate_ids) == 1
    assert [v["label"] for v in r.dynamic.values()] == ["Tahta kaşık"] and r.excluded == []


def test_rule3_too_long_name_dropped():
    r = decide([o("Çok uzun adı olan bir oyuncak nesne", "oyuncak", "oyuncağı")])
    assert (r.status, r.reason_code) == ("manual_required", "UNKNOWN_OBJECT")


# 4) graspable
def test_rule4_non_graspable_dropped_silently():
    r = decide([o("Masa", "masa", "masayı", size="large", graspable=False), o(cid="m_book")])
    assert r.candidate_ids == ["m_book"] and r.excluded == []


# 5) aday oluşturma
def test_rule5_order_catalog_first_then_model_order_and_tags():
    r = decide([
        o("Oyuncak dinozor", "dinozor", "dinozoru"),
        o("Kitap", "kitap", "kitabı", cid="m_book"),
        o("Çorap", "çorap", "çorabı", kind="pair"),
        o("Bardak", "bardak", "bardağı", kind="pair", cid="m_cup_pair"),
        o("Sepet", "sepet", "sepeti", kind="container"),
    ])
    assert r.candidate_ids == ["m_book", "m_cup_pair", "d_t1", "d_t2", "d_t3"]
    assert r.dynamic["d_t1"] == {"label": "Oyuncak dinozor", "phrase": "dinozor", "phrase_acc": "dinozoru", "tags": ["graspable"],
                                  "color": None, "size": "medium"}
    assert r.dynamic["d_t2"]["tags"] == ["graspable", "pair"]
    assert r.dynamic["d_t3"]["tags"] == ["graspable", "container"]


def test_rule5_max_8_candidates_and_duplicate_catalog_ids():
    objs = [o(cid="m_book"), o(cid="m_book")] + [o(f"Nesne {'abcdefghij'[i]}", "nesne", "nesneyi") for i in range(10)]
    r = decide(objs)
    assert len(r.candidate_ids) <= 8 and r.candidate_ids.count("m_book") == 1
    assert set(r.dynamic) <= set(r.candidate_ids)


def test_dynamic_ids_are_random_and_prefixed():
    r = decide_analysis(CAT, GlimmerOutput(objects=[o(), o("Tahta kaşık", "kaşık", "kaşığı")], hazards=[]))
    a, b = [x for x in r.candidate_ids]
    assert a.startswith("d_") and b.startswith("d_") and a != b and len(a) > 4


# 6) aday yok
def test_rule6_no_candidates_unknown_object():
    r = decide([o("Kalem", "kalem", "kalemi", size="small")])
    assert (r.status, r.reason_code, r.candidate_ids) == ("manual_required", "UNKNOWN_OBJECT", [])


# phrase_acc yedeği
@pytest.mark.parametrize("phrase, acc, suspicious", [
    ("dinozor", "dinozoru", False), ("kaşık", "kaşığı", False), ("kitap", "kitabı", False),
    ("araba", "", True), ("araba", "otoyu", True), ("top", "topunuzuburaya", True), ("top", "topunu", False),
    ("İp", "ipi", False),
])
def test_suspicious_acc(phrase, acc, suspicious):
    assert suspicious_acc(phrase, acc) is suspicious


def test_acc_fallback_used_in_steps():
    r = decide([o("Oyuncak araba", "araba", "")])
    assert r.dynamic["d_t1"]["phrase_acc"] == "araba nesnesini"
    mats = CAT.lookup(r.dynamic)
    assert CAT.render_action("a_say_give", "d_t1", mats) == 'Elinizi uzatıp "araba nesnesini ver" deyin ve 5 saniye bekleyin.'
    assert effective_acc("kaşık", "kaşığı") == "kaşığı"


# Mock open_
def test_mock_open_prefix():
    r = analyze_photo_mock(CAT, "open_table.jpg")
    assert r.status == "ready" and r.candidate_ids == ["d_mock_1", "d_mock_2"]
    assert r.dynamic["d_mock_1"] == {"label": "Oyuncak dinozor", "phrase": "dinozor", "phrase_acc": "dinozoru",
                                     "tags": ["graspable"], "color": None, "size": "medium"}
    assert r.dynamic["d_mock_2"] == {"label": "Tahta kaşık", "phrase": "kaşık", "phrase_acc": "kaşığı",
                                     "tags": ["graspable"], "color": None, "size": "medium"}
    assert r.excluded == [{"id": "size_small", "label": "Kalem"}]


# 0) anahtar kelime ağı (L-1)
def test_rule0_charger_without_hazard_is_excluded():
    r = decide([o("Şarj adaptörü", "adaptör", "adaptörü"), o(cid="m_book", name="Kitap", phrase="kitap", acc="kitabı")])
    assert (r.status, r.candidate_ids) == ("ready", ["m_book"])
    assert r.excluded == [{"id": "h_electric", "label": "Şarj adaptörü"}]


def test_rule0_battery_without_hazard_is_rejected():
    r = decide([o("Pil", "pil", "pili", size="medium"), o(cid="m_book")])
    assert (r.status, r.reason_code, r.candidate_ids, r.excluded) == ("rejected", "UNSAFE_OBJECT", [], [])


def test_rule0_notebook_unaffected():
    r = decide([o("Defter", "defter", "defteri")])
    assert r.status == "ready" and r.excluded == [] and len(r.candidate_ids) == 1


# L-3b: kalem kutusu ve kalemlik anahtar kelime ağından muaf; tek başına kalem h_sharp kalır
@pytest.mark.parametrize("name", ["Kalem kutusu", "Şeffaf kalem kutusu", "Kalemlik", "Plastik kalemlik"])
def test_l3b_pencil_case_without_hazard_is_candidate(name):
    r = decide([o(name, "kutu", "kutuyu"), o(cid="m_book", name="Kitap", phrase="kitap", acc="kitabı")])
    assert r.status == "ready" and r.excluded == [] and len(r.candidate_ids) == 2
    assert any(d["label"] == name for d in r.dynamic.values())


def test_l3b_pencil_case_model_hazard_still_counts():
    r = decide([o("Kalem kutusu", "kutu", "kutuyu", hazards=["h_sharp"]), BOOK])
    assert r.candidate_ids == ["m_book"] and r.excluded == [{"id": "h_sharp", "label": "Kalem kutusu"}]


@pytest.mark.parametrize("name", ["Kalem", "Kurşun kalem", "Kalem kutusu ve kalem"])
def test_l3b_pen_alone_still_excluded(name):
    r = decide([o(name, "kalem", "kalemi"), BOOK])
    assert r.candidate_ids == ["m_book"] and r.excluded == [{"id": "h_sharp", "label": name}]


BOOK = o(cid="m_book", name="Kitap", phrase="kitap", acc="kitabı")


def test_excluded_id_priority_model_then_size_then_keyword():
    # model exclude tehlikesi > size_small/unsure > anahtar kelime tehlikesi
    r = decide([o("Kalem", "kalem", "kalemi", size="small", hazards=["h_cord"]), BOOK])
    assert r.excluded == [{"id": "h_cord", "label": "Kalem"}]
    r = decide([o("Kalem", "kalem", "kalemi", size="small"), BOOK])
    assert r.excluded == [{"id": "size_small", "label": "Kalem"}]  # mock open_ örneği değişmez
    r = decide([o("Kalem", "kalem", "kalemi", size="unsure"), BOOK])
    assert r.excluded == [{"id": "size_unsure", "label": "Kalem"}]
    r = decide([o("Kalem", "kalem", "kalemi"), BOOK])
    assert r.excluded == [{"id": "h_sharp", "label": "Kalem"}]


def test_mock_open_example_unchanged():
    r = analyze_photo_mock(CAT, "open_1.jpg")
    assert {"id": "size_small", "label": "Kalem"} in r.excluded


# L-2b: takma adla m_cup eşleşmesi
@pytest.mark.parametrize("name", ["Yoğurt kabı", "Bardak su", "Folyo kapaklı su bardağı", "Tek kullanımlık plastik bardak"])
def test_l2b_alias_maps_to_m_cup_and_drops_glass(name):
    r = decide([o(name, "bardak", "bardağı", hazards=["h_glass"])])
    assert (r.status, r.candidate_ids, r.excluded) == ("ready", ["m_cup"], [])


def test_l2b_glass_cup_untouched():
    r = decide([o("Cam bardak", "bardak", "bardağı", hazards=["h_glass"]), o(cid="m_book")])
    assert r.candidate_ids == ["m_book"] and r.excluded == [{"id": "h_glass", "label": "Cam bardak"}]


def test_l2b_alias_ignored_when_catalog_id_given():
    r = decide([o("Yoğurt kabı", "kap", "kabı", hazards=["h_glass"], cid="m_bowl"), BOOK])
    assert r.candidate_ids == ["m_book"] and r.excluded == [{"id": "h_glass", "label": "Yoğurt kabı"}]


def test_l2b_alias_with_cam_word_untouched():
    r = decide([o("Cam yoğurt kabı", "kap", "kabı", hazards=["h_glass"]), BOOK])
    assert r.candidate_ids == ["m_book"] and r.excluded == [{"id": "h_glass", "label": "Cam yoğurt kabı"}]


@pytest.mark.parametrize("name, expected", [
    ("Şarj adaptörü", ["h_electric"]),
    ("Uzatma kablosu", ["h_electric"]),
    ("Priz", ["h_electric"]),
    ("Elektrikli süpürge", ["h_electric"]),
    ("Fiş", ["h_electric"]),
    ("Kalem pil", ["h_sharp", "h_battery"]),
    ("Buzdolabı mıknatısı", ["h_magnet"]),
    ("Renkli boncuklar", ["h_bead"]),
    ("Bozuk para", ["h_coin"]),
    ("BOZUK  PARA", ["h_coin"]),
    ("Pilav tabağı", ["h_battery"]),  # yanlış eşleşme güvenli yönde, kabul
    ("Kalem", ["h_sharp"]),  # L-3
    ("Kalemlik", []),  # L-3b
    ("Kalem kutusu", []),  # L-3b
    ("Kurşun kalem", ["h_sharp"]),
    ("Makas", ["h_scissors"]),
    ("Ekmek bıçağı", ["h_knife"]),
    ("Jilet", ["h_sharp"]),
    ("Toplu iğne", ["h_sharp"]),
    ("Maket bıçağı", ["h_sharp", "h_knife"]),
    ("Çivi", ["h_sharp"]),
    ("Vidalar", ["h_sharp"]),
    ("İlaç kutusu", ["h_medicine"]),
    ("Öksürük ilacı", ["h_medicine"]),
    ("Bulaşık deterjanı", ["h_chemical"]),
    ("Çamaşır suyu", ["h_chemical"]),
    ("Temizlik spreyi", ["h_chemical"]),
    ("Defter", []),
    ("Plastik bardak", []),
    ("Oyuncak araba", []),
])
def test_keyword_hazards(name, expected):
    from app.ai.vision import keyword_hazards
    assert keyword_hazards(name) == expected


def test_catalog_l1_l2_entries():
    h = CAT.hazards["h_electric"]
    assert (h["label"], h["group"]) == ("Elektrikli cihaz, fiş veya şarj adaptörü", "exclude")
    m = CAT.materials["m_cup"]
    assert (m["label"], m["tags"], m["phrase"], m["phrase_acc"]) == ("Plastik bardak", ["graspable"], "bardak", "bardağı")


def test_glimmer_prompt_l1_l2_rules():
    from app.ai.vision import _system_prompt
    p = _system_prompt(CAT)
    assert "h_electric" in p and "corded or cordless" in p and "extension cord" in p
    assert "most common everyday name" in p and "looks like one of them" in p
    assert "h_glass only to objects clearly made of glass, porcelain or ceramic" in p
    assert "m_cup: Plastik bardak" in p


def test_glimmer_prompt_l2b_l3_rules():
    from app.ai.vision import _system_prompt
    p = _system_prompt(CAT)
    assert "m_cup: Plastik bardak (also called: bardak su, folyo kapaklı su bardağı, " \
           "tek kullanımlık plastik bardak, yoğurt kabı, su bardağı, plastik bardak)" in p
    assert "m_cup ile eşleşir, h_glass almaz, yoğurt kabı değildir" in p
    assert "inside a closed container" not in p  # L-3b: kaldırıldı
    assert "A closed pencil case is a safe container, judge the case itself." in p


def test_m_cup_aliases():
    assert CAT.materials["m_cup"]["aliases"] == [
        "bardak su", "folyo kapaklı su bardağı", "tek kullanımlık plastik bardak", "yoğurt kabı",
        "su bardağı", "plastik bardak"]


# L-2c (bardak su)
@pytest.mark.parametrize("name", ["Su bardağı", "Plastik bardak"])
def test_l2c_new_aliases_map_to_m_cup(name):
    r = decide([o(name, "bardak", "bardağı", hazards=["h_glass"])])
    assert (r.status, r.candidate_ids, r.excluded) == ("ready", ["m_cup"], [])


def test_l2c_catalog_m_cup_drops_glass_without_cam():
    r = decide([o("Bardak", "bardak", "bardağı", hazards=["h_glass"], cid="m_cup")])
    assert (r.candidate_ids, r.excluded) == (["m_cup"], [])


@pytest.mark.parametrize("cid", [None, "m_cup"])
def test_l2c_model_says_glass_cup_server_untouched(cid):
    r = decide([o("Cam bardak", "bardak", "bardağı", hazards=["h_glass"], cid=cid), BOOK])
    assert r.candidate_ids == ["m_book"] and r.excluded == [{"id": "h_glass", "label": "Cam bardak"}]


# L-4 (peçete)
def test_l4_napkin_small_part_and_small_is_candidate():
    r = decide([o("Peçete", "peçete", "peçeteyi", size="small", hazards=["h_small_part"])])
    assert (r.status, r.candidate_ids, r.excluded) == ("ready", ["m_napkin"], [])


@pytest.mark.parametrize("name, size", [("Kağıt mendil", "unsure"), ("Kağıt havlu", "small"), ("Mendil", "medium")])
def test_l4_napkin_aliases(name, size):
    r = decide([o(name, "peçete", "peçeteyi", size=size)])
    assert (r.status, r.candidate_ids, r.excluded) == ("ready", ["m_napkin"], [])


@pytest.mark.parametrize("where", ["object", "photo"])
def test_l4_napkin_with_battery_is_rejected(where):
    objs = [o("Peçete", "peçete", "peçeteyi", hazards=["h_battery"] if where == "object" else [], cid="m_napkin")]
    r = decide(objs, hazards=["h_battery"] if where == "photo" else [])
    assert (r.status, r.reason_code) == ("rejected", "UNSAFE_OBJECT")


# Reject ve anahtar kelime tehlikeleri hiçbir durumda düşmez
def test_keyword_hazard_never_dropped_on_match():
    # "pil" anahtar kelimesi → h_battery; m_napkin eşleşmesi bunu düşürmez
    r = decide([o("Pilli mendil", "mendil", "mendili", cid="m_napkin")])
    assert r.status == "rejected"
    # "kablo" → h_electric (exclude); m_cup eşleşmesi bunu düşürmez
    r = decide([o("Kablolu plastik bardak", "bardak", "bardağı"), BOOK])
    assert r.candidate_ids == ["m_book"] and r.excluded == [{"id": "h_electric", "label": "Kablolu plastik bardak"}]


def test_only_listed_hazards_dropped_on_match():
    # m_cup'ta yalnız h_glass düşer; h_sharp gibi diğer exclude tehlikeleri kalır
    r = decide([o("Plastik bardak", "bardak", "bardağı", hazards=["h_glass", "h_sharp"]), BOOK])
    assert r.candidate_ids == ["m_book"] and r.excluded == [{"id": "h_sharp", "label": "Plastik bardak"}]
    # m_napkin'de h_small_part düşer ama h_chemical kalır
    r = decide([o("Peçete", "peçete", "peçeteyi", hazards=["h_small_part", "h_chemical"]), BOOK])
    assert r.excluded == [{"id": "h_chemical", "label": "Peçete"}]


def test_catalog_m_napkin_and_prompt():
    m = CAT.materials["m_napkin"]
    assert (m["label"], m["tags"], m["phrase"], m["phrase_acc"]) == ("Peçete", ["graspable", "soft"], "peçete", "peçeteyi")
    assert m["aliases"] == ["kağıt peçete", "mendil", "kağıt mendil", "kağıt havlu"]
    from app.ai.vision import _system_prompt
    p = _system_prompt(CAT)
    assert "Soyulan folyo kapaklı ya da folyo kalıntılı tek kullanımlık bardaklar plastiktir." in p
    assert "map them to m_napkin, give them size=medium even when crumpled, and no hazards" in p
    assert "foil_lid" not in p
