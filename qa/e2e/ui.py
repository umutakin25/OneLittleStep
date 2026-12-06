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
DEMO_EMAILS = {"admin": "yonetici@demo.test", "teacher": "elif@demo.test", "parent": "ayse@demo.test"}
HOME = {"admin": "/yonetim", "teacher": "/ogretmen", "parent": "/ebeveyn"}


def outbox_code(page: Page, base: str, email: str, timeout_s: float = 5.0) -> str:
    """Kod maili outbox'a düşene kadar kısa süre bekler (istek arayüzden asenkron gider)."""
    import time
    deadline = time.time() + timeout_s
    while True:
        mails = page.context.request.get(base + API + "/test/outbox").json()["mails"]
        codes = [m for m in mails if m["to"] == email and m.get("code")]
        if codes:
            return max(codes, key=lambda m: m["created_at"])["code"]
        assert time.time() < deadline, f"outbox'ta {email} için kod yok"
        page.wait_for_timeout(100)


def login_email_ui(page: Page, base: str, email: str, home: str) -> None:
    """v4 giriş ekranı: e-posta → "Kod gönder" → kod (outbox'tan) → "Giriş yap"."""
    page.goto(base + "/giris")
    page.get_by_label(re.compile("E-posta adresiniz", re.I)).fill(email)
    btn(page, "Kod gönder").click()
    expect(page.get_by_text("Bu adres kayıtlıysa 6 haneli bir kod gönderdik", exact=False)).to_be_visible()
    code_box = page.locator('input[autocomplete="one-time-code"]')
    expect(code_box).to_be_visible()
    code_box.fill(outbox_code(page, base, email))
    btn(page, "^Giriş yap$").click()
    pass_consent_ui(page)
    expect(page).to_have_url(re.compile(re.escape(home) + r"$"))


def login_parent_ui(page: Page, base: str) -> None:
    login_email_ui(page, base, DEMO_EMAILS["parent"], HOME["parent"])


def login_teacher_ui(page: Page, base: str) -> None:
    login_email_ui(page, base, DEMO_EMAILS["teacher"], HOME["teacher"])


def login_api(page: Page, base: str, role: str) -> None:
    """Hızlı giriş (v4 demo hesabı): aynı tarayıcı bağlamının çerezini API ile al."""
    r = page.context.request.post(base + API + "/auth/demo", data={"account": role})
    assert r.ok, r.text()
    consent_api(page, base)


# ---------------------------------------------------------------- KVKK onayı (frontend #30)
CONSENT_SUBMIT = "^Onayla ve devam et$"


def consent_api(page: Page, base: str) -> None:
    """Bu bağlamın kullanıcısı için KVKK onayını API ile verir (onay ekranı konusu olmayan testler)."""
    st = page.context.request.get(base + API + "/consent").json()
    if not st["required"]:
        return
    body = {"version": st["version"], "aydinlatma": True}
    body["acik_riza" if st["role"] == "parent" else "taahhut"] = True
    r = page.context.request.post(base + API + "/consent", data=body)
    assert r.ok, r.text()


def pass_consent_ui(page: Page, timeout_ms: int = 5000) -> None:
    """Girişten/davetten sonra /onay açılırsa kutuları işaretleyip geçer; açılmazsa bir şey yapmaz."""
    page.wait_for_url(lambda u: "/giris" not in u and "/davet/" not in u, timeout=timeout_ms)
    if "/onay" not in page.url:
        return
    boxes = page.get_by_role("checkbox")
    expect(boxes.first).to_be_visible()
    for i in range(boxes.count()):
        boxes.nth(i).check()
    btn(page, CONSENT_SUBMIT).click()
    page.wait_for_url(lambda u: "/onay" not in u, timeout=timeout_ms)


def accept_confirm(page: Page, name: str) -> None:
    """Onay penceresi (ConfirmDialog, <dialog>): içindeki onay düğmesine bas."""
    dlg = page.locator("dialog[open]")
    expect(dlg).to_be_visible()
    dlg.get_by_role("button", name=re.compile(name, re.I)).click()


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
