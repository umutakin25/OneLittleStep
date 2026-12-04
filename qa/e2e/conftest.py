"""Playwright fixture'ları: derlenmiş arayüzü sunan temiz backend, 390 px öğretmen ve veli bağlamları."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from lib.server import REPO_ROOT, Server

MOBILE = {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 3, "is_mobile": True, "has_touch": True, "locale": "tr-TR"}


def frontend_dist() -> Path:
    return Path(os.environ.get("QA_FRONTEND_DIST") or (REPO_ROOT / "frontend" / "dist")).resolve()


def pytest_collection_modifyitems(config, items):
    dist = frontend_dist()
    if (dist / "index.html").exists() or os.environ.get("QA_BASE_URL"):
        return
    skip = pytest.mark.skip(reason=f"Derlenmiş frontend yok: {dist} (QA_FRONTEND_DIST ile verin)")
    for item in items:
        if "e2e" in str(item.fspath):
            item.add_marker(skip)


@pytest.fixture
def app(server_factory):
    """Her test için temiz seed'li, FRONTEND_DIST sunan tek origin sunucu."""
    return server_factory(frontend_dist=str(frontend_dist()))


@pytest.fixture
def base(app):
    return app.base_url


@pytest.fixture
def parent_page(browser, base):
    ctx = browser.new_context(base_url=base, **MOBILE)
    page = ctx.new_page()
    yield page
    ctx.close()


@pytest.fixture
def teacher_page(browser, base):
    ctx = browser.new_context(base_url=base, **MOBILE)
    page = ctx.new_page()
    yield page
    ctx.close()
