"""Ortak pytest fixture'ları."""
from __future__ import annotations

import os

import pytest

from lib.api import Api
from lib.server import External, Server


def _external_url():
    return os.environ.get("QA_BASE_URL")


@pytest.fixture(scope="session")
def shared_server():
    """Durumdan bağımsız testler için oturum boyu tek sunucu."""
    url = _external_url()
    if url:
        yield External(url)
        return
    s = Server().start()
    yield s
    s.cleanup()


@pytest.fixture
def server_factory():
    """Temiz seed'li yeni sunucu üretir. Harici sunucuda bu testler atlanır."""
    if _external_url():
        pytest.skip("QA_BASE_URL verildi: temiz durum gerektiren test atlandı")
    started = []

    def make(**kw) -> Server:
        s = Server(**kw).start()
        started.append(s)
        return s

    yield make
    for s in started:
        s.cleanup()


@pytest.fixture
def fresh(server_factory):
    return server_factory()


@pytest.fixture
def api_factory():
    made = []

    def make(base_url: str, **kw) -> Api:
        a = Api(base_url, **kw)
        made.append(a)
        return a

    yield make
    for a in made:
        a.close()
