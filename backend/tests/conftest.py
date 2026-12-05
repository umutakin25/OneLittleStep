from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import load_settings
from app.main import create_app

TEACHER = "111111"
PARENT = "222222"
INVITE = "DENIZTEST"
INVITE2 = "ELATEST"
ORIGIN = "http://localhost:5173"


def make_settings(tmp_path, **over):
    env = {
        "APP_MODE": "mock",
        "TEACHER_CODE": TEACHER,
        "PARENT_CODE": PARENT,
        "INVITE_CODE": INVITE,
        "INVITE_CODE_2": INVITE2,
        "SESSION_SECRET": "test-secret",
        "APP_ORIGIN": "http://localhost:5173,http://localhost:8000",
        "COOKIE_SECURE": "false",
        "SQLITE_PATH": str(tmp_path / "test.sqlite3"),
        "RATE_LIMIT_PER_MIN": "1000",
    }
    env.update(over)
    return load_settings(env)


@pytest.fixture
def settings(tmp_path):
    return make_settings(tmp_path)


@pytest.fixture
def app(settings):
    return create_app(settings)


def _client(app):
    c = TestClient(app, base_url="http://localhost:8000")
    c.__enter__()
    return c


@pytest.fixture
def anon(app):
    c = _client(app)
    yield c
    c.__exit__(None, None, None)


@pytest.fixture
def parent(app):
    c = _client(app)
    r = c.post("/api/v1/session", json={"role": "parent", "access_code": PARENT})
    assert r.status_code == 200, r.text
    yield c
    c.__exit__(None, None, None)


@pytest.fixture
def teacher(app):
    c = _client(app)
    r = c.post("/api/v1/session", json={"role": "teacher", "access_code": TEACHER})
    assert r.status_code == 200, r.text
    yield c
    c.__exit__(None, None, None)


def jpeg_bytes(size=(64, 48), color=(200, 100, 50), fmt="JPEG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format=fmt)
    return buf.getvalue()


def upload(client, filename="safe_1.jpg", data=None, ctype="image/jpeg", headers=None):
    data = data if data is not None else jpeg_bytes()
    return client.post("/api/v1/parent/analyses", files={"photo": (filename, data, ctype)}, headers=headers or {})


def plan(client, analysis_id=None, material_ids=None, exclude=None, headers=None):
    body = {
        "analysis_id": analysis_id,
        "material_ids": material_ids or ["m_cup_pair", "m_book", "m_bowl"],
        "confirmed": True,
        "exclude_method_id": exclude,
    }
    return client.post("/api/v1/parent/plans", json=body, headers=headers or {})
