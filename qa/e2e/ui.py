"""Arayüz seçicileri ve akış adımları tek yerde.

Seçiciler sözleşmedeki ve Frontend görev dosyasındaki görünür Türkçe metinlerden türetilir
(rol + erişilebilir ad). Frontend değişirse yalnız bu dosya güncellenir.
"""
from __future__ import annotations

import re

from playwright.sync_api import Page, expect

from lib.api import photo_path

API = "/api/v1"


def btn(page: Page, name: str):
    return page.get_by_role("button", name=re.compile(name, re.I))


def camera_input(page: Page):
    return page.locator('input[type="file"][capture]').first


def gallery_input(page: Page):
    return page.locator('input[type="file"]:not([capture])').first


# ---------------------------------------------------------------- giriş / kayıt
def login_parent_ui(page: Page, base: str, code: str) -> None:
    page.goto(base + "/giris")
    page.get_by_role("tab", name="Veli").or_(btn(page, "^Veli$")).first.click()
    page.get_by_label(re.compile("Giriş kodu", re.I)).fill(code)
    btn(page, "Giriş yap").click()
    expect(page).to_have_url(re.compile(r"/ebeveyn$"))


def login_teacher_ui(page: Page, base: str, code: str) -> None:
    page.goto(base + "/giris")
    page.get_by_role("tab", name="Öğretmen").or_(btn(page, "^Öğretmen$")).first.click()
    page.get_by_label(re.compile("erişim kodu|giriş kodu", re.I)).fill(code)
    btn(page, "Giriş yap").click()
    expect(page).to_have_url(re.compile(r"/ogretmen$"))


def login_api(page: Page, base: str, role: str, code: str) -> None:
    """Hızlı giriş: aynı tarayıcı bağlamının çerezini API ile al."""
    r = page.context.request.post(base + API + "/session", data={"role": role, "access_code": code})
    assert r.ok, r.text()


def invite_field(page: Page):
    return page.get_by_label(re.compile("Davet kodu", re.I))


# ---------------------------------------------------------------- ön tanıma
def complete_onboarding_ui(page: Page) -> None:
    expect(page.get_by_text("Biraz tanışalım")).to_be_visible()
    start = btn(page, "Başlayalım")
    expect(start).to_be_disabled()
    page.get_by_role("checkbox").first.check()
    expect(start).to_be_enabled()
    start.click()
    for i in range(1, 8):
        expect(page.get_by_text(f"{i}/7", exact=True)).to_be_visible()
        page.get_by_role("radio").first.check()
        expect(btn(page, "Devam et")).to_be_enabled()
        btn(page, "Devam et").click()
    expect(page.get_by_text("Başlangıç notları")).to_be_visible(timeout=10000)


# ---------------------------------------------------------------- etkinlik akışı
def upload(page: Page, photo: str, via: str = "camera") -> None:
    inp = camera_input(page) if via == "camera" else gallery_input(page)
    inp.set_input_files(str(photo_path(photo)))


def find_materials(page: Page) -> None:
    expect(page).to_have_url(re.compile(r"/ebeveyn/fotograf"))
    btn(page, "Malzemeleri bul").click()


def confirm_and_prepare(page: Page) -> None:
    expect(page.get_by_text("Bugünün etkinliği").or_(page.get_by_text("Malzemeleri seç")).first).to_be_visible()
    page.get_by_role("checkbox", name=re.compile("Malzemeler evde var", re.I)).check()
    btn(page, "Etkinliği hazırla").click()
    expect(page.get_by_text(re.compile("Çalışılan beceri"))).to_be_visible()


def finish_activity(page: Page) -> None:
    btn(page, "Etkinliği bitirdik").click()
    expect(page.get_by_text("Nasıl geçti?")).to_be_visible()


def choose_result(page: Page, label: str) -> None:
    page.get_by_role("radio", name=re.compile(label, re.I)).or_(page.get_by_text(label, exact=True)).first.click()


def student_block(page: Page, student_id: str):
    """13 Öğrencilerim: tek öğrencinin bloğu (article[aria-labelledby=st-<id>])."""
    return page.locator(f'article[aria-labelledby="st-{student_id}"]')


def saved(page: Page) -> None:
    expect(page.get_by_text("Kaydedildi").first).to_be_visible(timeout=15000)


FAKE_SPEECH = """
(() => {
  class FakeRec {
    constructor() { this.lang = ''; this.continuous = false; this.interimResults = false; }
    start() {
      window.__speechStarted = (window.__speechStarted || 0) + 1;
      setTimeout(() => {
        const text = window.__fakeSpeechText || 'Kendi buldu';
        const alt = { transcript: text, confidence: 0.9 };
        const res = [alt]; res.isFinal = true;
        const results = [res];
        const ev = { results, resultIndex: 0 };
        this.onstart && this.onstart();
        this.onresult && this.onresult(ev);
        this.dispatchEvent && this.dispatchEvent(new Event('result'));
        this.onend && this.onend();
      }, 150);
    }
    stop() { this.onend && this.onend(); }
    abort() { this.onend && this.onend(); }
    addEventListener(type, fn) { this['on' + type] = this['on' + type] || ((e) => fn(e)); }
    removeEventListener() {}
  }
  window.SpeechRecognition = FakeRec;
  window.webkitSpeechRecognition = FakeRec;
})();
"""
