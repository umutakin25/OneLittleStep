from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import load_settings
from app.main import create_app

ORIGIN = "http://localhost:5173"
ADMIN_EMAIL = "yonetici@demo.test"
TEACHER_EMAIL = "elif@demo.test"
PARENT_EMAIL = "ayse@demo.test"
OTHER_ADMIN_EMAIL = "diger-yonetici@demo.test"
OTHER_TEACHER_EMAIL = "diger@demo.test"


def make_settings(tmp_path, **over):
    env = {
        "APP_MODE": "mock",
        "SESSION_SECRET": "test-secret",
        "APP_ORIGIN": "http://localhost:5173,http://localhost:8000",
        "APP_PUBLIC_URL": "http://localhost:5173",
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


def reset_auth_limits(app) -> None:
    """Test kolaylığı: v4 giriş hız sınırlarını sıfırlar (çok sayıda giriş yapan testler için)."""
    app.state.code_email_limiter.reset()
    app.state.auth_ip_limiter.reset()


def last_mail(app, to: str, kind: str | None = None) -> dict:
    for m in app.state.mailer.outbox():  # yeniden eskiye
        if m["to"] == to and (kind is None or m["kind"] == kind):
            return m
    raise AssertionError(f"{to} adresine mail yok")


def login(app, client, email: str) -> dict:
    """E-posta koduyla giriş (console mailer outbox'ından kod okunur)."""
    reset_auth_limits(app)
    r = client.post("/api/v1/auth/request-code", json={"email": email})
    assert r.status_code == 202, r.text
    code = last_mail(app, email.strip().lower(), "login_code")["code"]
    r = client.post("/api/v1/auth/verify-code", json={"email": email, "code": code})
    assert r.status_code == 200, r.text
    return r.json()


def logged_in(app, email: str):
    c = _client(app)
    login(app, c, email)
    return c


@pytest.fixture
def anon(app):
    c = _client(app)
    yield c
    c.__exit__(None, None, None)


@pytest.fixture
def parent(app):
    c = logged_in(app, PARENT_EMAIL)
    yield c
    c.__exit__(None, None, None)


@pytest.fixture
def teacher(app):
    c = logged_in(app, TEACHER_EMAIL)
    yield c
    c.__exit__(None, None, None)


@pytest.fixture
def admin(app):
    c = logged_in(app, ADMIN_EMAIL)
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
