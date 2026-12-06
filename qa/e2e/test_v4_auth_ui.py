"""Sözleşme v4 · Arayüz: mail koduyla giriş, /davet/{token}, öğretmen "Öğrenci ekle" / "Veli davet et" / "Çıkar",
yönetici "Öğretmen davet et" / "Erişimi kapat", demo hesapları bölümü. 390 px, mock; kod ve bağlantı outbox'tan."""
from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from lib.api import Api, ok, token_from_link, unique_email

from . import ui
from .conftest import MOBILE, frontend_dist

pytestmark = [pytest.mark.e2e, pytest.mark.fresh]


# ---------------------------------------------------------------- giriş
@pytest.mark.parametrize("role", ["parent", "teacher", "admin"])
def test_email_code_login_each_role(parent_page: Page, base, role):
    ui.login_email_ui(parent_page, base, ui.DEMO_EMAILS[role], ui.HOME[role])


def test_wrong_code_message_and_change_email(parent_page: Page, base):
    p = parent_page
    p.goto(base + "/giris")
    p.get_by_label(re.compile("E-posta adresiniz", re.I)).fill(ui.DEMO_EMAILS["parent"])
    ui.btn(p, "Kod gönder").click()
    code = ui.outbox_code(p, base, ui.DEMO_EMAILS["parent"])
    box = p.locator('input[autocomplete="one-time-code"]')
    assert box.get_attribute("inputmode") == "numeric"
    box.fill("000000" if code != "000000" else "111111")
    ui.btn(p, "^Giriş yap$").click()
    expect(p.get_by_text("Kod hatalı ya da süresi dolmuş", exact=False)).to_be_visible()
    expect(p).to_have_url(re.compile(r"/giris"))
    p.get_by_text("E-postayı değiştir").click()
    expect(p.get_by_label(re.compile("E-posta adresiniz", re.I))).to_be_visible()


def test_unregistered_email_same_message(parent_page: Page, base):
    p = parent_page
    p.goto(base + "/giris")
    p.get_by_label(re.compile("E-posta adresiniz", re.I)).fill(unique_email("yok"))
    ui.btn(p, "Kod gönder").click()
    expect(p.get_by_text("Bu adres kayıtlıysa 6 haneli bir kod gönderdik", exact=False)).to_be_visible()
    expect(p.get_by_text("Hesabınız yoksa merkezinizden ya da öğretmeninizden davet isteyin", exact=False)).to_have_count(1)


def test_login_input_attributes(parent_page: Page, base):
    p = parent_page
    p.goto(base + "/giris")
    email = p.get_by_label(re.compile("E-posta adresiniz", re.I))
    assert email.get_attribute("type") == "email"
    assert email.get_attribute("autocomplete") == "email"


def test_demo_section_visible_when_demo_mode(parent_page: Page, base):
    p = parent_page
    p.goto(base + "/giris")
    expect(p.get_by_text("Demo hesapları")).to_be_visible()
    p.get_by_text("Öğretmen", exact=True).last.click()
    ui.pass_consent_ui(p)
    expect(p).to_have_url(re.compile(r"/ogretmen$"))


def test_demo_section_hidden_when_demo_off(server_factory, browser):
    s = server_factory(frontend_dist=str(frontend_dist()), extra_env={"DEMO_MODE": "false"})
    ctx = browser.new_context(base_url=s.base_url, **MOBILE)
    try:
        p = ctx.new_page()
        p.goto(s.base_url + "/giris")
        expect(p.get_by_label(re.compile("E-posta adresiniz", re.I))).to_be_visible()
        expect(p.get_by_text("Demo hesapları")).to_have_count(0)
    finally:
        ctx.close()


# ---------------------------------------------------------------- davet sayfası
def test_parent_invite_page_accept_to_tanisma(parent_page: Page, base):
    t = Api(base).login_teacher()
    email = unique_email("ela-veli")
    try:
        link = ok(t.invite_parent("s_demo2", email), 201)["link"]
    finally:
        t.close()
    p = parent_page
    p.goto(base + "/davet/" + token_from_link(link))
    expect(p.get_by_text("Elif Hanım sizi Ela için davet etti", exact=False)).to_be_visible()
    shown = p.get_by_text(email).or_(p.locator(f'input[value="{email}"]')).first
    expect(shown).to_be_visible()
    ro = p.locator(f'input[value="{email}"]')
    if ro.count():
        assert ro.first.get_attribute("readonly") is not None or ro.first.is_disabled(), "e-posta düzenlenebilir"
    p.get_by_label(re.compile("Adınız", re.I)).fill("Ela'nın Annesi")
    ui.btn(p, "Daveti kabul et").click()
    ui.pass_consent_ui(p)  # KVKK (#30): yeni hesap önce /onay
    expect(p).to_have_url(re.compile(r"/tanisma"))
    ui.complete_onboarding_ui(p)
    ui.btn(p, "Ana sayfaya geç").click()
    expect(p).to_have_url(re.compile(r"/ebeveyn$"))
    # aynı bağlantı ikinci kez geçersiz
    p.goto(base + "/davet/" + token_from_link(link))
    expect(p.get_by_text("Bu davet geçersiz ya da süresi dolmuş", exact=False)).to_be_visible()


def test_invalid_invite_page(parent_page: Page, base):
    p = parent_page
    p.goto(base + "/davet/" + "x" * 43)
    expect(p.get_by_text("Bu davet geçersiz ya da süresi dolmuş", exact=False)).to_be_visible()
    p.get_by_text("Girişe dön").click()
    expect(p).to_have_url(re.compile(r"/giris"))


def test_teacher_invite_page_accept_to_ogretmen(parent_page: Page, base):
    a = Api(base).login_admin()
    try:
        link = ok(a.invite_teacher(unique_email("ogretmen")), 201)["link"]
    finally:
        a.close()
    p = parent_page
    p.goto(base + "/davet/" + token_from_link(link))
    expect(p.get_by_text("sizi öğretmen olarak davet etti", exact=False)).to_be_visible()
    p.get_by_label(re.compile("Adınız", re.I)).fill("Yeni Öğretmen")
    ui.btn(p, "Daveti kabul et").click()
    ui.pass_consent_ui(p)  # KVKK (#30): yeni hesap önce /onay
    expect(p).to_have_url(re.compile(r"/ogretmen$"))


# ---------------------------------------------------------------- öğretmen paneli
def test_teacher_add_student_invite_and_remove_parent(teacher_page: Page, base):
    t = teacher_page
    ui.login_api(t, base, "teacher")
    t.goto(base + "/ogretmen")
    ui.btn(t, "Öğrenci ekle").click()
    t.get_by_label("Öğrencinin adı").fill("Mert")
    with t.expect_response(lambda r: r.url.endswith("/teacher/students") and r.request.method == "POST") as resp:
        ui.btn(t, "^Ekle$").click()
    sid = resp.value.json()["id"]
    block = ui.student_block(t, sid)
    expect(block.get_by_role("heading", name="Mert")).to_be_visible()

    email = unique_email("mert-veli")
    block.get_by_label("Veli davet et").fill(email)
    with t.expect_response(lambda r: r.url.endswith(f"/teacher/students/{sid}/invites")) as inv:
        ui.btn(block, "^Davet et$").click()
    link = inv.value.json()["link"]
    expect(t.get_by_text("Davet maili gönderildi").first).to_be_visible()
    expect(t.get_by_text("Bağlantıyı paylaş").first).to_be_visible()
    expect(block.get_by_text(email)).to_be_visible()  # bekleyen davet

    # başka hesaptaki adres
    block.get_by_label("Veli davet et").fill(ui.DEMO_EMAILS["parent"])
    ui.btn(block, "^Davet et$").click()
    expect(t.get_by_text("Bu adres başka bir hesapta kullanılıyor").first).to_be_visible()

    # veli kabul eder → öğretmen "Çıkar"
    pa = Api(base)
    ok(pa.accept_invite(token_from_link(link), "Mert'in Babası"), 201)
    t.reload()
    block = ui.student_block(t, sid)
    expect(block.get_by_text("Mert'in Babası")).to_be_visible()
    with t.expect_response(lambda r: "/parents/" in r.url and r.request.method == "DELETE") as rm:
        block.get_by_role("button", name="Mert'in Babası adlı veliyi çıkar").click()
        ui.accept_confirm(t, "^Çıkar$")
    assert rm.value.status == 204
    expect(block.get_by_text("Mert'in Babası")).to_have_count(0)
    assert pa.get("/parent/home").status_code == 401
    pa.close()


def test_teacher_revokes_pending_invite(teacher_page: Page, base):
    t = teacher_page
    email = unique_email("iptal")
    a = Api(base).login_teacher()
    try:
        link = ok(a.invite_parent("s_demo2", email), 201)["link"]
    finally:
        a.close()
    ui.login_api(t, base, "teacher")
    t.goto(base + "/ogretmen")
    ela = ui.student_block(t, "s_demo2")
    with t.expect_response(lambda r: "/teacher/invites/" in r.url and r.request.method == "DELETE") as rv:
        ela.get_by_role("button", name=f"{email} davetini iptal et").click()  # iptal onaysız (yalnız Çıkar/Erişimi kapat onaylı)
    assert rv.value.status == 204
    expect(ela.get_by_text(email)).to_have_count(0)
    assert Api(base).accept_invite(token_from_link(link), "X").status_code == 404


# ---------------------------------------------------------------- yönetici paneli
def test_admin_invite_teacher_and_close_access(parent_page: Page, base):
    p = parent_page
    ui.login_api(p, base, "admin")
    p.goto(base + "/yonetim")
    expect(p.get_by_text("Elif Hanım").first).to_be_visible()
    for s in ("Deniz", "Ela"):
        expect(p.get_by_text(s, exact=True)).to_have_count(0)  # yöneticiye öğrenci verisi yok

    email = unique_email("ogr")
    p.get_by_label("Öğretmenin e-posta adresi").fill(email)
    with p.expect_response(lambda r: r.url.endswith("/admin/invites") and r.request.method == "POST") as inv:
        ui.btn(p, "^Davet et$").click()
    expect(p.get_by_text("Davet maili gönderildi").first).to_be_visible()
    nt = Api(base)
    ok(nt.accept_invite(token_from_link(inv.value.json()["link"]), "Kapanacak Öğretmen"), 201)
    p.reload()
    with p.expect_response(lambda r: "/admin/teachers/" in r.url and r.request.method == "DELETE") as rm:
        p.get_by_role("button", name="Kapanacak Öğretmen için erişimi kapat").click()
        expect(p.get_by_text("artık giriş yapamayacak", exact=False)).to_be_visible()
        ui.accept_confirm(p, "^Erişimi kapat$")
    assert rm.value.status == 204
    assert nt.get("/teacher/dashboard").status_code == 401
    nt.close()
