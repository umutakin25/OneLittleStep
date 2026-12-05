"""Uçtan uca arayüz testleri (390 px, iki ayrı tarayıcı oturumu: öğretmen ve veli). Mock mod."""
from __future__ import annotations

import json
import re

import pytest
from playwright.sync_api import Page, expect

from lib import oracle as o
from lib.server import env_code

from . import ui

pytestmark = [pytest.mark.e2e, pytest.mark.fresh]

PARENT_CODE = env_code("PARENT_CODE")
TEACHER_CODE = env_code("TEACHER_CODE")
INVITE = env_code("INVITE_CODE")


def _attempt_posts(page: Page):
    posts = []
    page.on("request", lambda r: posts.append(r) if r.method == "POST" and r.url.endswith("/api/v1/parent/attempts") else None)
    return posts


# ---------------------------------------------------------------- kayıt ve ön tanıma
def test_qr_link_prefills_invite_and_registers(parent_page: Page, base):
    p = parent_page
    p.goto(f"{base}/kayit?davet={INVITE}")
    expect(ui.invite_field(p)).to_have_value(INVITE)
    p.get_by_label(re.compile("Adınız", re.I)).fill("Playwright Veli")
    ui.btn(p, "Kaydol").click()
    card = p.get_by_text(re.compile(r"yedek giriş kodunuz: \d{6}"))
    expect(card).to_be_visible()
    code = re.search(r"\d{6}", card.inner_text()).group(0)
    expect(p.get_by_text("Bu cihazda oturumunuz açık kalacak", exact=False)).to_be_visible()
    ui.btn(p, "Devam et").click()
    expect(p).to_have_url(re.compile(r"/tanisma$"))
    ui.complete_onboarding_ui(p)
    expect(p.get_by_text("Bu bir değerlendirme değildir", exact=False)).to_be_visible()
    body = o.tr_lower(p.locator("body").inner_text())
    for w in o.FORBIDDEN_WORDS:
        assert w not in body
    ui.btn(p, "Ana sayfaya geç").click()
    expect(p).to_have_url(re.compile(r"/ebeveyn$"))
    # çıkış ve yedek kodla giriş
    p.goto(base + "/ebeveyn/profil")
    ui.btn(p, "Çıkış").click()
    expect(p).to_have_url(re.compile(r"/giris$"))
    ui.login_parent_ui(p, base, code)


def test_manual_invite_starts_empty_and_wrong_code_error(parent_page: Page, base):
    p = parent_page
    p.goto(base + "/kayit")
    expect(ui.invite_field(p)).to_have_value("")
    ui.invite_field(p).fill("YANLIS")
    p.get_by_label(re.compile("Adınız", re.I)).fill("X")
    ui.btn(p, "Kaydol").click()
    expect(p.get_by_role("alert").or_(p.get_by_text(re.compile("davet", re.I))).first).to_be_visible()
    expect(p).to_have_url(re.compile(r"/kayit"))


def test_unonboarded_parent_redirected_to_tanisma(parent_page: Page, base):
    p = parent_page
    r = p.context.request.post(base + "/api/v1/parent/register", data={"invite_code": INVITE, "parent_name": "Yarım"})
    assert r.status == 201
    p.goto(base + "/ebeveyn")
    expect(p).to_have_url(re.compile(r"/tanisma"))


def test_camera_and_gallery_inputs(parent_page: Page, base):
    p = parent_page
    ui.login_api(p, base, "parent", PARENT_CODE)
    p.goto(base + "/ebeveyn")
    cam = ui.camera_input(p)
    gal = ui.gallery_input(p)
    expect(cam).to_have_count(1)
    expect(gal).to_have_count(1)
    assert cam.get_attribute("capture") == "environment"
    assert gal.get_attribute("capture") is None
    for inp in (cam, gal):
        acc = inp.get_attribute("accept") or ""
        assert {"image/jpeg", "image/png", "image/webp"} <= {a.strip() for a in acc.split(",")}, acc


# ---------------------------------------------------------------- temel akış (iki yol)
def test_main_flow_button_path(parent_page: Page, teacher_page: Page, base):
    p, t = parent_page, teacher_page
    ui.login_parent_ui(p, base, PARENT_CODE)
    ui.login_teacher_ui(t, base, TEACHER_CODE)
    expect(ui.student_block(t, "s_demo").get_by_text("Henüz deneme yok")).to_be_visible()

    posts = _attempt_posts(p)
    ui.upload(p, "safe_", via="camera")
    ui.find_materials(p)
    ui.confirm_and_prepare(p)
    expect(p.get_by_text('"Ver" yönergesi').first).to_be_visible()  # Bilinen durum: safe_, boş geçmiş
    expect(p.get_by_text("Tek adımlı yönergeye uyma").first).to_be_visible()
    ui.finish_activity(p)
    ui.choose_result(p, "Yardımla yaptı")
    with p.expect_response(lambda r: r.url.endswith("/api/v1/parent/attempts")) as resp:
        ui.btn(p, "^Kaydet$").click()
    att = resp.value.json()
    assert att["analysis_source"] == "parent" and att["outcome"] == "assisted"
    ui.saved(p)
    assert len(posts) == 1
    assert json.loads(posts[0].post_data) == {"plan_id": att["plan_id"], "outcome": "assisted"}
    expect(p.get_by_text(re.compile(r"Bu hafta 1 etkinlik"))).to_be_visible()

    # geri gezinme yeni kayıt göndermez
    p.go_back()
    p.wait_for_timeout(500)
    assert len(posts) == 1

    # öğretmen: sayfa odaklanınca/yenilenince yeni kayıt ve güncel rapor
    t.reload()
    expect(t.get_by_text('"Ver" yönergesi').first).to_be_visible()
    expect(t.get_by_text("Yardımla yaptı").first).to_be_visible()

    # veli ve öğretmenin gördüğü rapor aynı (API)
    pr = p.context.request.get(base + "/api/v1/parent/home").json()["week_report"]
    tr = next(s for s in t.context.request.get(base + "/api/v1/teacher/dashboard").json()["students"] if s["id"] == "s_demo")["week_report"]
    assert pr == tr and pr["total"] == 1 and pr["outcomes"]["assisted"] == 1


def test_main_flow_note_path_with_voice(browser, base, teacher_page: Page):
    ctx = browser.new_context(base_url=base, permissions=["microphone"], **_mobile())
    ctx.add_init_script(ui.FAKE_SPEECH)
    p = ctx.new_page()
    requests = []
    p.on("request", lambda r: requests.append(r))
    try:
        ui.login_api(p, base, "parent", PARENT_CODE)
        p.goto(base + "/ebeveyn")
        ui.upload(p, "safe_table.png", via="gallery")
        ui.find_materials(p)
        ui.confirm_and_prepare(p)
        ui.finish_activity(p)
        ui.choose_result(p, "Kendi cümlelerimle anlatayım")
        expect(p.get_by_text("Çocuğunuzun adını yazmanıza gerek yok", exact=False)).to_be_visible()
        p.evaluate("window.__fakeSpeechText = 'Gösterdim, sonra yaptı'")
        p.get_by_role("button", name=re.compile("mikrofon|sesle|dinle", re.I)).first.click()
        box = p.get_by_role("textbox").first
        expect(box).to_have_value(re.compile("Gösterdim, sonra yaptı"))
        with p.expect_response(lambda r: r.url.endswith("/api/v1/parent/attempts")) as resp:
            ui.btn(p, "Öğretmene gönder").click()
        att = resp.value.json()
        assert att["input"] == "note" and att["analysis_source"] == "mock" and att["outcome"] == "assisted"
        ui.saved(p)
        expect(p.get_by_text("Gösterme gerekti").first).to_be_visible()
        expect(p.get_by_text(o.MOCK_SUMMARY).first).to_be_visible()

        # sesle anlatım: sunucuya yalnız JSON metin gitti, ses dosyası yok
        posted = [r for r in requests if r.method == "POST"]
        for r in posted:
            ct = (r.headers.get("content-type") or "").lower()
            assert not ct.startswith("audio/") and "webm" not in ct and "ogg" not in ct, (r.url, ct)
            if r.url.endswith("/parent/attempts"):
                assert ct.startswith("application/json")
                body = json.loads(r.post_data)
                assert set(body) == {"plan_id", "note"}
            if "multipart" in ct:
                assert r.url.endswith("/parent/analyses"), r.url

        ui.login_teacher_ui(teacher_page, base, TEACHER_CODE)
        expect(teacher_page.get_by_text("Gösterme gerekti").first).to_be_visible()
    finally:
        ctx.close()


def _mobile():
    from .conftest import MOBILE

    return MOBILE


def test_note_fault_shows_unclear(parent_page: Page, base):
    p = parent_page
    ui.login_api(p, base, "parent", PARENT_CODE)
    p.route("**/api/v1/parent/attempts", lambda route: route.continue_(headers={**route.request.headers, "x-test-fault": "spark_timeout"}))
    p.goto(base + "/ebeveyn")
    ui.upload(p, "safe_")
    ui.find_materials(p)
    ui.confirm_and_prepare(p)
    ui.finish_activity(p)
    ui.choose_result(p, "Kendi cümlelerimle anlatayım")
    p.get_by_role("textbox").first.fill("Kendi buldu")
    ui.btn(p, "Öğretmene gönder").click()
    ui.saved(p)
    expect(p.get_by_text("Notunuz kaydedildi, otomatik özet oluşturulamadı", exact=False)).to_be_visible()


# ---------------------------------------------------------------- riskli fotoğraf ve elle seçim
@pytest.mark.parametrize(
    "prefix,message",
    [
        ("unsafe_", "küçük ve yutulabilir bir nesne"),
        ("unknown_", "Malzemeleri doğrulayamadık"),
        ("invalid_", "Malzemeleri doğrulayamadık"),
        ("timeout_", "Fotoğraf şu anda incelenemedi"),
    ],
)
def test_risky_photo_then_manual(parent_page: Page, base, prefix, message):
    p = parent_page
    ui.login_api(p, base, "parent", PARENT_CODE)
    p.goto(base + "/ebeveyn")
    ui.upload(p, prefix)
    ui.find_materials(p)
    expect(p).to_have_url(re.compile(r"/ebeveyn/fotograf/yeniden"))
    expect(p.get_by_text(message, exact=False)).to_be_visible()
    expect(p.locator("img[src^='blob:'], img[src^='data:']")).to_have_count(0)
    expect(ui.btn(p, "Yeniden çek").or_(p.get_by_role("link", name="Yeniden çek")).first).to_be_visible()
    plans = []
    p.on("request", lambda r: plans.append(r) if r.url.endswith("/parent/plans") else None)
    ui.btn(p, "Listeden seç").or_(p.get_by_role("link", name="Listeden seç")).first.click()
    expect(p.get_by_text("Malzemeleri seç")).to_be_visible()
    p.get_by_role("button", name="Kitap", exact=True).click()
    ui.confirm_and_prepare(p)
    assert plans and json.loads(plans[-1].post_data)["analysis_id"] is None


def test_manual_selection_from_photo_page(parent_page: Page, base):
    p = parent_page
    ui.login_api(p, base, "parent", PARENT_CODE)
    p.goto(base + "/ebeveyn/fotograf")
    ui.btn(p, "Malzemeyi elle seç").click()
    expect(p.get_by_text("Malzemeleri seç").first).to_be_visible()
    with p.expect_response(lambda r: r.url.endswith("/parent/plans")) as resp:
        p.get_by_role("button", name="Kitap", exact=True).click()
        ui.confirm_and_prepare(p)
    body = json.loads(resp.value.request.post_data)
    assert body["analysis_id"] is None and body["material_ids"] == ["m_book"]
    assert resp.value.json()["goal_reason"] == o.goal_reason_text("G_ONLY_ELIGIBLE")


def test_wrong_recognition_switch_to_catalog(parent_page: Page, base):
    """08 · "Yanlış mı tanındı? Listeden seç": fotoğraf sonrası aynı ekranda elle seçime geçer;
    plan `analysis_id: null` ve katalog ID'leriyle istenir. Elle yolda ve plan sonrasında bağlantı yok."""
    p = parent_page
    link = p.get_by_text("Yanlış mı tanındı? Listeden seç")
    ui.login_api(p, base, "parent", PARENT_CODE)
    p.goto(base + "/ebeveyn")
    ui.upload(p, "open_")
    ui.find_materials(p)
    expect(p.get_by_text("Oyuncak dinozor", exact=False).first).to_be_visible()
    expect(link).to_be_visible()
    link.click()
    expect(p.get_by_text("Malzemeleri seç").first).to_be_visible()
    expect(p.get_by_role("button", name="Kitap", exact=True)).to_be_visible()
    expect(p.get_by_text("Oyuncak dinozor")).to_have_count(0)
    expect(link).to_have_count(0)  # elle yolda bağlantı yok
    with p.expect_response(lambda r: r.url.endswith("/parent/plans")) as resp:
        p.get_by_role("button", name="Kitap", exact=True).click()
        ui.confirm_and_prepare(p)
    body = json.loads(resp.value.request.post_data)
    assert body["analysis_id"] is None and body["material_ids"] == ["m_book"], body
    assert resp.value.status == 201
    assert resp.value.json()["goal_reason"] == o.goal_reason_text("G_ONLY_ELIGIBLE")
    expect(link).to_have_count(0)  # plan sonrası bağlantı yok
    body_text = p.locator("body").inner_text()
    assert "d_mock" not in body_text and "undefined" not in body_text


def test_scissors_excluded_notice(parent_page: Page, base):
    p = parent_page
    ui.login_api(p, base, "parent", PARENT_CODE)
    p.goto(base + "/ebeveyn")
    ui.upload(p, "scissors_")
    ui.find_materials(p)
    expect(p.get_by_text("güvenlik için etkinliğe alınmadı", exact=False)).to_be_visible()
    expect(p.get_by_text("Makas", exact=False).first).to_be_visible()


def test_wrong_type_and_size_errors(parent_page: Page, base):
    """GIF → 415. Büyük dosya: istemci çözebildiği >5 MiB fotoğrafı küçültür (tasarım gereği),
    bu yüzden çözülemeyen 5 MiB üstü bir dosya ile 413 yolu denenir."""
    p = parent_page
    ui.login_api(p, base, "parent", PARENT_CODE)
    files = [
        str(ui.photo_path("safe_badtype.gif")),
        {"name": "safe_huge.jpg", "mimeType": "image/jpeg", "buffer": b"\xff\xd8\xff" + b"x" * (5 * 1024 * 1024 + 10)},
    ]
    for f in files:
        p.goto(base + "/ebeveyn/fotograf")
        with p.expect_response(lambda r: r.url.endswith("/parent/analyses")) as resp:
            ui.gallery_input(p).set_input_files(f)
            ui.btn(p, "Malzemeleri bul").click()
        assert resp.value.status in (413, 415), resp.value.status
        expect(p.get_by_role("alert").first).to_be_visible()
        expect(p).to_have_url(re.compile(r"/ebeveyn/fotograf$"))


def test_oversize_decodable_photo_is_shrunk_client_side(parent_page: Page, base):
    p = parent_page
    ui.login_api(p, base, "parent", PARENT_CODE)
    p.goto(base + "/ebeveyn/fotograf")
    with p.expect_response(lambda r: r.url.endswith("/parent/analyses")) as resp:
        ui.gallery_input(p).set_input_files(str(ui.photo_path("safe_oversize.jpg")))
        ui.btn(p, "Malzemeleri bul").click()
    assert resp.value.status == 200, resp.value.status  # sunucuya 5 MiB altı gitti
    expect(p.get_by_text("Tanınan malzemeler").first).to_be_visible()


# ---------------------------------------------------------------- uyarlama ve alternatif
def test_alternative_none_keeps_plan(parent_page: Page, base):
    p = parent_page
    ui.login_api(p, base, "parent", PARENT_CODE)
    # bu hafta g_instruction'da 1 deneme (API ile)
    req = p.context.request
    a = req.post(base + "/api/v1/parent/analyses", multipart={"photo": {"name": "safe_a.jpg", "mimeType": "image/jpeg", "buffer": open(str(ui.photo_path("safe_")), "rb").read()}}).json()
    plan = req.post(base + "/api/v1/parent/plans", data={"analysis_id": a["analysis_id"], "material_ids": [m["id"] for m in a["candidates"]], "confirmed": True, "exclude_method_id": None}).json()
    assert plan["goal_id"] == "g_instruction"
    assert req.post(base + "/api/v1/parent/attempts", data={"plan_id": plan["id"], "outcome": "assisted"}).status == 201

    p.goto(base + "/ebeveyn")
    ui.upload(p, "pair_")
    ui.find_materials(p)
    ui.confirm_and_prepare(p)
    expect(p.get_by_text("Aynısını bul").first).to_be_visible()
    p.get_by_text("Başka yöntem dene").click()
    expect(p.get_by_text("Bu malzemelerle başka uygun yöntem yok", exact=False)).to_be_visible()
    expect(p.get_by_text("Aynısını bul").first).to_be_visible()
    expect(ui.btn(p, "Etkinliği bitirdik")).to_be_enabled()


def test_alternative_same_goal(parent_page: Page, base):
    p = parent_page
    ui.login_api(p, base, "parent", PARENT_CODE)
    p.goto(base + "/ebeveyn")
    ui.upload(p, "safe_")
    ui.find_materials(p)
    ui.confirm_and_prepare(p)
    expect(p.get_by_text('"Ver" yönergesi').first).to_be_visible()
    with p.expect_response(lambda r: r.url.endswith("/parent/plans")) as resp:
        p.get_by_text("Başka yöntem dene").click()
    plan = resp.value.json()
    assert plan["method_id"] == "meth_instr_put_in" and plan["goal_id"] == "g_instruction"
    assert json.loads(resp.value.request.post_data)["exclude_method_id"] == "meth_instr_give"
    expect(p.get_by_text('"Kaseye koy" yönergesi').first).to_be_visible()


def test_open_recognition_dynamic_names(parent_page: Page, base):
    """v3.1: dinamik adlar çiplerde, plan kartında ve 'Kaydedildi' özetinde; boş çip, ham ID ya da hata yok."""
    p = parent_page
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    ui.login_api(p, base, "parent", PARENT_CODE)
    p.goto(base + "/ebeveyn")
    ui.upload(p, "open_")
    with p.expect_response(lambda r: r.url.endswith("/parent/analyses")) as an:
        ui.find_materials(p)
    assert [m["id"] for m in an.value.json()["candidates"]] == ["d_mock_1", "d_mock_2"]

    # çipler: dinamik adlar görünür, elenen "Kalem" uyarıda
    expect(p.get_by_text("Oyuncak dinozor", exact=False).first).to_be_visible()
    expect(p.get_by_text("Tahta kaşık", exact=False).first).to_be_visible()
    expect(p.get_by_text("Kalem", exact=False).first).to_be_visible()
    chips = p.locator(".chip, .pill, [role=checkbox], [aria-pressed]")
    for i in range(chips.count()):
        assert chips.nth(i).inner_text().strip() != "", "boş çip"
    body = p.locator("body").inner_text()
    assert "d_mock" not in body and "undefined" not in body

    with p.expect_response(lambda r: r.url.endswith("/parent/plans")) as resp:
        ui.confirm_and_prepare(p)
    assert json.loads(resp.value.request.post_data)["material_ids"] == ["d_mock_1", "d_mock_2"]
    plan = resp.value.json()
    assert (plan["goal_id"], plan["method_id"]) == ("g_instruction", "meth_instr_give")
    # plan kartı: adımlarda dinamik ad
    expect(p.get_by_text("dinozor", exact=False).first).to_be_visible()
    expect(p.get_by_text('"dinozoru ver"', exact=False).first).to_be_visible()
    body = p.locator("body").inner_text()
    assert "d_mock" not in body and "undefined" not in body

    ui.finish_activity(p)
    ui.choose_result(p, "Yardımla yaptı")
    ui.btn(p, "^Kaydet$").click()
    ui.saved(p)
    expect(p.get_by_text("Tek adımlı yönergeye uyma").first).to_be_visible()
    body = p.locator("body").inner_text()
    assert "d_mock" not in body and "undefined" not in body and "null" not in body
    assert not errors, errors


def test_double_click_single_attempt(parent_page: Page, base):
    p = parent_page
    ui.login_api(p, base, "parent", PARENT_CODE)
    posts = _attempt_posts(p)
    p.goto(base + "/ebeveyn")
    ui.upload(p, "safe_")
    ui.find_materials(p)
    ui.confirm_and_prepare(p)
    ui.finish_activity(p)
    ui.choose_result(p, "Tamamen kendi yaptı")
    ui.btn(p, "^Kaydet$").dblclick()
    ui.saved(p)
    assert len(posts) == 1


# ---------------------------------------------------------------- öğretmen
def test_teacher_student_blocks_separate_attempts(teacher_page: Page, base):
    """v3.1 çok öğrenci: Ela'nın bloğunda Deniz'in denemesi, Deniz'in bloğunda Ela'nınki görünmez."""
    from lib.api import Api, answers_with, ok

    deniz_p = Api(base).login_demo_parent()
    ela_p = Api(base)
    try:
        ok(ela_p.register("Ela'nın Velisi", invite=env_code("INVITE_CODE_2")), 201)
        ok(ela_p.submit_onboarding(answers_with()))
        ok(deniz_p.attempt(deniz_p.photo_plan("safe_")["id"], outcome="assisted"), 201)
        ok(ela_p.attempt(ela_p.photo_plan("pair_")["id"], outcome="independent"), 201)
    finally:
        deniz_p.close()
        ela_p.close()

    t = teacher_page
    ui.login_teacher_ui(t, base, TEACHER_CODE)
    deniz, ela = ui.student_block(t, "s_demo"), ui.student_block(t, "s_demo2")
    expect(deniz.get_by_role("heading", name="Deniz")).to_be_visible()
    expect(ela.get_by_role("heading", name="Ela")).to_be_visible()
    # yalnız "Son denemeler" bölümü (haftalık rapor özetinde her etiket 0 sayısıyla da geçer)
    deniz_att = t.locator('section[aria-labelledby="att-s_demo"]')
    ela_att = t.locator('section[aria-labelledby="att-s_demo2"]')
    expect(deniz_att.get_by_text("Yardımla yaptı")).to_have_count(1)
    expect(ela_att.get_by_text("Tamamen kendi yaptı")).to_have_count(1)
    expect(ela_att.get_by_text("Yardımla yaptı")).to_have_count(0)
    expect(deniz_att.get_by_text("Tamamen kendi yaptı")).to_have_count(0)
    expect(ela_att.get_by_text("Henüz deneme yok")).to_have_count(0)
    expect(t.get_by_text("Ece")).to_have_count(0)  # başka öğretmenin öğrencisi


def test_teacher_invite_qr_and_note(teacher_page: Page, parent_page: Page, base):
    t, p = teacher_page, parent_page
    ui.login_teacher_ui(t, base, TEACHER_CODE)
    deniz = ui.student_block(t, "s_demo")
    ui.btn(deniz, "Davet").click()
    expect(t.get_by_text(INVITE).first).to_be_visible()
    expect(t.locator("canvas, svg, img").first).to_be_visible()
    t.keyboard.press("Escape")
    text = "Playwright öğretmen notu"
    deniz.get_by_role("textbox").fill(text)
    ui.btn(deniz, "^Gönder$").click()
    expect(t.get_by_text(text).first).to_be_visible()
    ui.login_api(p, base, "parent", PARENT_CODE)
    p.goto(base + "/ebeveyn")
    expect(p.get_by_text("Öğretmeninden not")).to_be_visible()
    expect(p.get_by_text(text)).to_be_visible()


# ---------------------------------------------------------------- oturum ve PWA
def test_expired_session_returns_to_login(parent_page: Page, base):
    p = parent_page
    ui.login_api(p, base, "parent", PARENT_CODE)
    p.goto(base + "/ebeveyn")
    expect(p.get_by_text("Merhaba", exact=False).first).to_be_visible()
    p.context.clear_cookies()
    p.reload()
    expect(p).to_have_url(re.compile(r"/giris"))


def test_service_worker_cache_has_no_api_data(parent_page: Page, base):
    p = parent_page
    ui.login_api(p, base, "parent", PARENT_CODE)
    p.goto(base + "/ebeveyn")
    p.wait_for_timeout(1500)
    p.reload()
    p.wait_for_load_state("networkidle")
    urls = p.evaluate(
        """async () => {
            if (!('caches' in window)) return [];
            const out = [];
            for (const name of await caches.keys()) {
              const c = await caches.open(name);
              for (const req of await c.keys()) out.push(req.url);
            }
            return out;
        }"""
    )
    bad = [u for u in urls if "/api/" in u or u.startswith("blob:")]
    assert not bad, f"Statik önbellekte API verisi: {bad}"


def test_bundle_has_no_secrets():
    from .conftest import frontend_dist

    pats = [re.compile(rb"sk-or-[A-Za-z0-9-]{8,}"), re.compile(rb"OPENROUTER_API_KEY"), re.compile(rb"Bearer\s+[A-Za-z0-9._-]{20,}")]
    for f in frontend_dist().rglob("*"):
        if f.is_file() and f.suffix in {".js", ".html", ".css", ".json", ".map", ".webmanifest", ".txt"}:
            data = f.read_bytes()
            for pat in pats:
                assert not pat.search(data), f"{f.name}: {pat.pattern!r}"
