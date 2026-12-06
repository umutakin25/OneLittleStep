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
    "SESSION_SECRET": "mock-only-session-secret-change-me",
    "APP_ORIGIN": "http://localhost:5173,http://localhost:4173,http://localhost:8000",
}

LIVE_REQUIRED = [
    "GLIMMER_MODEL",
    "SPARK_MODEL",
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
    session_secret: str
    app_origins: tuple[str, ...]
    cookie_secure: bool
    sqlite_path: Path
    frontend_dist: Path | None
    mail_mode: str = "console"  # console | resend
    resend_api_key: str = ""
    mail_from: str = ""
    app_public_url: str = "http://localhost:5173"  # davet bağlantılarının kökü
    demo_mode: bool = False  # true iken POST /auth/demo açık
    kvkk_enforce: bool = False  # true iken onayı olmayan kullanıcıya veri uçlarında 403 consent_required
    auth_ip_limit: int = 60  # aynı IP'den 15 dakikada giriş isteği (kod iste + doğrula)
    rate_limit_per_min: int = 20
    glimmer_timeout_s: float = 20.0  # Glimmer çağrısının toplam süre bütçesi
    spark_timeout_s: float = 12.0  # Spark çağrılarının toplam süre bütçesi
    spark_generate_timeout_s: float = 16.0  # v5.2: Spark etkinlik üretimi çağrısı (canlı ölçümden)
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

    origins = tuple(o.strip().rstrip("/") for o in values["APP_ORIGIN"].split(",") if o.strip())
    if not origins:
        raise ConfigError("APP_ORIGIN en az bir origin içermeli.")

    # Mail (v4): console (varsayılan; log + /test/outbox) ya da resend.
    mail_mode = get("MAIL_MODE").lower() or "console"
    if mail_mode not in ("console", "resend"):
        raise ConfigError(f"MAIL_MODE 'console' veya 'resend' olmalı, gelen: {mail_mode!r}")
    resend_key, mail_from = get("RESEND_API_KEY"), get("MAIL_FROM")
    if mail_mode == "resend":
        missing = [k for k, v in (("RESEND_API_KEY", resend_key), ("MAIL_FROM", mail_from)) if not v]
        if missing:
            raise ConfigError("MAIL_MODE=resend için şu ayarlar eksik: " + ", ".join(missing) + ".")
        if mode == "mock":
            # Mock modda dış ağ çağrısı yapılmaz.
            log.warning("mock mode: MAIL_MODE=resend yok sayıldı, mailler console'a yazılır")
            mail_mode = "console"
    # Davet bağlantılarının kökü; verilmezse APP_ORIGIN listesinin ilki.
    public_url = (get("APP_PUBLIC_URL") or origins[0]).rstrip("/")

    sqlite_path = Path(get("SQLITE_PATH") or (BACKEND_DIR / "data" / "onelittlestep.sqlite3"))
    if not sqlite_path.is_absolute():
        sqlite_path = (BACKEND_DIR / sqlite_path).resolve()

    dist = get("FRONTEND_DIST")
    frontend_dist = None
    if dist:
        p = Path(dist)
        frontend_dist = p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    rate = get("RATE_LIMIT_PER_MIN")
    auth_ip = get("AUTH_IP_LIMIT")
    try:
        auth_ip_limit = int(auth_ip) if auth_ip else 60
    except ValueError:
        raise ConfigError(f"AUTH_IP_LIMIT tam sayı olmalı, gelen: {auth_ip!r}")
    if auth_ip_limit < 1:
        raise ConfigError("AUTH_IP_LIMIT en az 1 olmalı.")
    return Settings(
        app_mode=mode,
        openrouter_api_key=shared_key,
        glimmer_api_key=glimmer_key,
        spark_api_key=spark_key,
        glimmer_model=values["GLIMMER_MODEL"] or "meta/muse-glimmer-30b",
        spark_model=values["SPARK_MODEL"] or "meta/muse-spark-1.3",
        session_secret=values["SESSION_SECRET"],
        app_origins=origins,
        cookie_secure=_bool(env.get("COOKIE_SECURE"), default=False),
        sqlite_path=sqlite_path,
        frontend_dist=frontend_dist,
        mail_mode=mail_mode,
        resend_api_key=resend_key,
        mail_from=mail_from,
        app_public_url=public_url,
        demo_mode=_bool(env.get("DEMO_MODE"), default=False),
        kvkk_enforce=_bool(env.get("KVKK_ENFORCE"), default=False),
        auth_ip_limit=auth_ip_limit,
        rate_limit_per_min=int(rate) if rate else 20,
        reasoning_effort=get("REASONING_EFFORT") or "low",
    )
