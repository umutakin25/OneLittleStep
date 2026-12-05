"""Ortam ayarları. Canlı modda eksik ayar başlangıçta açık hata verir."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
CONTENT_DIR = BACKEND_DIR / "content"

log = logging.getLogger("ols.config")

# Yalnız mock modda kullanılan geliştirme varsayılanları.
MOCK_DEFAULTS = {
    "TEACHER_CODE": "246810",
    "PARENT_CODE": "135790",
    "INVITE_CODE": "DENIZ2026",
    "INVITE_CODE_2": "ELA2026",
    "SESSION_SECRET": "mock-only-session-secret-change-me",
    "APP_ORIGIN": "http://localhost:5173,http://localhost:4173,http://localhost:8000",
}

LIVE_REQUIRED = [
    "GLIMMER_MODEL",
    "SPARK_MODEL",
    "TEACHER_CODE",
    "PARENT_CODE",
    "INVITE_CODE",
    "INVITE_CODE_2",
    "SESSION_SECRET",
    "APP_ORIGIN",
]


class ConfigError(RuntimeError):
    pass


def _bool(value: str | None, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    v = value.strip().lower()
    if v in ("1", "true", "yes", "on"):
        return True
    if v in ("0", "false", "no", "off"):
        return False
    raise ConfigError(f"Geçersiz boolean değer: {value!r}")


@dataclass(frozen=True)
class Settings:
    app_mode: str
    openrouter_api_key: str
    glimmer_api_key: str
    spark_api_key: str
    glimmer_model: str
    spark_model: str
    teacher_code: str
    parent_code: str
    invite_code: str
    invite_code_2: str  # s_demo2 ("Ela")
    session_secret: str
    app_origins: tuple[str, ...]
    cookie_secure: bool
    sqlite_path: Path
    frontend_dist: Path | None
    rate_limit_per_min: int = 20
    glimmer_timeout_s: float = 20.0  # Glimmer çağrısının toplam süre bütçesi
    spark_timeout_s: float = 12.0  # Spark çağrılarının toplam süre bütçesi
    openrouter_url: str = "https://openrouter.ai/api/v1/chat/completions"
    reasoning_effort: str = "low"

    @property
    def is_mock(self) -> bool:
        return self.app_mode == "mock"


def load_settings(env: dict[str, str] | None = None, *, use_dotenv: bool = True) -> Settings:
    if env is None:
        if use_dotenv:
            load_dotenv(BACKEND_DIR / ".env", override=False)
        env = dict(os.environ)

    def get(name: str) -> str:
        return (env.get(name) or "").strip()

    mode = get("APP_MODE") or "mock"
    if mode not in ("mock", "live"):
        raise ConfigError(f"APP_MODE 'mock' veya 'live' olmalı, gelen: {mode!r}")

    values: dict[str, str] = {}
    # Anahtar: modele özel (GLIMMER_API_KEY / SPARK_API_KEY) yoksa ortak OPENROUTER_API_KEY.
    shared_key = get("OPENROUTER_API_KEY")
    glimmer_key = get("GLIMMER_API_KEY") or shared_key
    spark_key = get("SPARK_API_KEY") or shared_key
    if mode == "live":
        missing = [k for k in LIVE_REQUIRED if not get(k)]
        if not glimmer_key:
            missing.insert(0, "GLIMMER_API_KEY (ya da OPENROUTER_API_KEY)")
        if not spark_key:
            missing.insert(0, "SPARK_API_KEY (ya da OPENROUTER_API_KEY)")
        if missing:
            raise ConfigError(
                "APP_MODE=live için şu ayarlar eksik: " + ", ".join(missing)
                + ". backend/.env.example dosyasına bakın."
            )
        for k in LIVE_REQUIRED:
            values[k] = get(k)
    else:
        for k in LIVE_REQUIRED:
            values[k] = get(k) or MOCK_DEFAULTS.get(k, "")
        defaulted = [k for k in MOCK_DEFAULTS if not get(k)]
        if defaulted:
            log.warning("mock mode: using default values for %s", ", ".join(defaulted))

    # Davet kodları büyük/küçük harf duyarsız eşlenir; iki öğrencinin kodu aynı olamaz.
    if values["INVITE_CODE"].strip().upper() == values["INVITE_CODE_2"].strip().upper():
        raise ConfigError("INVITE_CODE_2, INVITE_CODE ile aynı olamaz.")

    origins = tuple(o.strip().rstrip("/") for o in values["APP_ORIGIN"].split(",") if o.strip())
    if not origins:
        raise ConfigError("APP_ORIGIN en az bir origin içermeli.")

    sqlite_path = Path(get("SQLITE_PATH") or (BACKEND_DIR / "data" / "onelittlestep.sqlite3"))
    if not sqlite_path.is_absolute():
        sqlite_path = (BACKEND_DIR / sqlite_path).resolve()

    dist = get("FRONTEND_DIST")
    frontend_dist = None
    if dist:
        p = Path(dist)
        frontend_dist = p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    rate = get("RATE_LIMIT_PER_MIN")
    return Settings(
        app_mode=mode,
        openrouter_api_key=shared_key,
        glimmer_api_key=glimmer_key,
        spark_api_key=spark_key,
        glimmer_model=values["GLIMMER_MODEL"] or "meta/muse-glimmer-30b",
        spark_model=values["SPARK_MODEL"] or "meta/muse-spark-1.3",
        teacher_code=values["TEACHER_CODE"],
        parent_code=values["PARENT_CODE"],
        invite_code=values["INVITE_CODE"],
        invite_code_2=values["INVITE_CODE_2"],
        session_secret=values["SESSION_SECRET"],
        app_origins=origins,
        cookie_secure=_bool(env.get("COOKIE_SECURE"), default=False),
        sqlite_path=sqlite_path,
        frontend_dist=frontend_dist,
        rate_limit_per_min=int(rate) if rate else 20,
        reasoning_effort=get("REASONING_EFFORT") or "low",
    )
