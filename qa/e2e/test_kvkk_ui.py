"""KVKK onayı · arayüz (mock, 390 px, KVKK_ENFORCE=1).
Demo veli girişi → /onay → kutular → ana sayfa; demo öğretmen aynı akış; /kvkk oturumsuz açılır.
Kutu etiketleri content/kvkk.v1.json metinlerinden okunur. Seçiciler frontend #30'a (`lib/kvkk.ts`, `pages/Consent.tsx`) göre."""
from __future__ import annotations

import json
import re

import pytest
from playwright.sync_api import Page, expect

from lib.server import REPO_ROOT

from . import ui
from .conftest import MOBILE, frontend_dist

pytestmark = [pytest.mark.e2e, pytest.mark.fresh]

KVKK = json.loads((REPO_ROOT / "backend" / "content" / "kvkk.v1.json").read_text(encoding="utf-8"))
SUBMIT = re.compile(r"^Onayla ve devam et$")
DEMO_LABEL = {"parent": "Veli", "teacher": "Öğretmen"}


@pytest.fixture
def kvkk_page(server_factory, browser):
    s = server_factory(frontend_dist=str(frontend_dist()), extra_env={"KVKK_ENFORCE": "1"})
    ctx = browser.new_context(base_url=s.base_url, **MOBILE)
    page = ctx.new_page()
    page.base = s.base_url  # type: ignore[attr-defined]
    yield page
    ctx.close()


def _box(p: Page, text: str):
    """Etiket metninin başıyla kutuyu bulur (uzun metinler kısaltılmış olabilir)."""
    head = re.escape(text[:40])
    return p.get_by_role("checkbox", name=re.compile(head, re.I))


def _consent_flow(p: Page, role: str, extra_text: str, other_text: str):
    base = p.base  # type: ignore[attr-defined]
    p.goto(base + "/giris")
    expect(p.get_by_text("Demo hesapları")).to_be_visible()
    p.get_by_text(DEMO_LABEL[role], exact=True).last.click()
    expect(p).to_have_url(re.compile(r"/onay"))
    a, b = _box(p, KVKK["aydinlatma_checkbox"]), _box(p, extra_text)
    expect(a).to_be_visible()
    expect(b).to_be_visible()
    expect(_box(p, other_text)).to_have_count(0)  # veliye taahhüt, personele açık rıza sorulmaz
    submit = p.get_by_role("button", name=SUBMIT)
    # yalnız aydınlatma işaretliyken geçilemez
    a.check()
    if submit.is_enabled():
        submit.click()
        expect(p).to_have_url(re.compile(r"/onay"))
    b.check()
    with p.expect_response(lambda r: r.url.endswith("/api/v1/consent") and r.request.method == "POST") as rs:
        submit.click()
    assert rs.value.status == 200, rs.value.text()
    expect(p).to_have_url(re.compile(ui.HOME[role] + "$"))
    st = p.request.get(base + "/api/v1/consent").json()
    assert st["required"] is False and st["role"] == role
    # yeniden yükleme ve doğrudan /onay: ana sayfada kalır ya da geri döner
    p.reload()
    expect(p).to_have_url(re.compile(ui.HOME[role] + "$"))
    # onay verilmişken /onay ana sayfaya döner
    p.goto(base + "/onay")
    expect(p).to_have_url(re.compile(ui.HOME[role] + "$"))
    if role == "parent":
        # fotoğraf sayfasında KVKK fotoğraf uyarısı
        p.goto(base + "/ebeveyn/fotograf")
        expect(p.get_by_text(KVKK["photo_warning"]).first).to_be_visible()


def test_parent_demo_login_consent_to_home(kvkk_page: Page):
    _consent_flow(kvkk_page, "parent", KVKK["parent_consent_text"], KVKK["staff_pledge_text"])


def test_teacher_demo_login_consent_to_home(kvkk_page: Page):
    _consent_flow(kvkk_page, "teacher", KVKK["staff_pledge_text"], KVKK["parent_consent_text"])


def test_kvkk_page_without_session(kvkk_page: Page):
    p = kvkk_page
    p.goto(p.base + "/kvkk")  # type: ignore[attr-defined]
    expect(p).to_have_url(re.compile(r"/kvkk$"))  # girişe yönlendirmez
    expect(p.get_by_role("heading", name=re.compile("Aydınlatma Metni", re.I)).first).to_be_visible()
    expect(p.get_by_text(KVKK["contact_email"]).first).to_be_visible()
