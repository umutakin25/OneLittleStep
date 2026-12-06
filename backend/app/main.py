"""FastAPI uygulaması: /api rotaları, Origin kontrolü, loglama ve SPA sunumu."""
from __future__ import annotations

import logging
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse

from .api import router
from .auth import router as auth_router
from .catalog import get_catalog
from .consent import router as consent_router
from .config import Settings, load_settings
from .db import init_db
from .errors import error_response, install_handlers
from .mail import make_mailer
from .security import RateLimiter

log = logging.getLogger("ols.http")
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    catalog = get_catalog()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db(settings)
        client = None
        if not settings.is_mock:
            from .ai.client import OpenRouterClient

            client = OpenRouterClient(settings)
        app.state.model_client = client
        log.info("started mode=%s mail=%s demo=%s db=%s", settings.app_mode, settings.mail_mode,
                 settings.demo_mode, settings.sqlite_path.name)
        try:
            yield
        finally:
            if client is not None:
                client.close()
            app.state.mailer.close()

    app = FastAPI(title="OneLittleStep API", version="4.0.0", lifespan=lifespan, docs_url="/api/docs",
                  openapi_url="/api/openapi.json", redoc_url=None)
    app.state.settings = settings
    app.state.catalog = catalog
    app.state.rate_limiter = RateLimiter(settings.rate_limit_per_min)
    # v4 giriş hız sınırı: aynı adrese 15 dakikada 3 kod; aynı IP'den 15 dakikada AUTH_IP_LIMIT istek
    # (varsayılan 60: etkinlikte herkes aynı ağdan, tek IP'den çıkar).
    app.state.code_email_limiter = RateLimiter(3, 15 * 60)
    app.state.auth_ip_limiter = RateLimiter(settings.auth_ip_limit, 15 * 60)
    app.state.mailer = make_mailer(settings)
    app.state.model_client = None
    install_handlers(app)

    @app.middleware("http")
    async def guard_and_log(request: Request, call_next):
        rid = secrets.token_hex(6)
        request.state.request_id = rid
        t0 = time.perf_counter()
        path = request.url.path
        if request.method in WRITE_METHODS and path.startswith("/api/"):
            origin = request.headers.get("origin")
            # Tarayıcı yazma isteklerinde Origin gönderir; eşleşmezse reddedilir.
            # Origin içermeyen istekler (curl, test istemcisi) tarayıcı dışıdır ve çerez kuralları geçerlidir.
            if origin is not None and origin.rstrip("/") not in settings.app_origins:
                log.info("rid=%s stage=origin status=403 error=origin_mismatch", rid)
                return error_response(403, "FORBIDDEN", "Bu kaynaktan gelen isteğe izin verilmiyor.")
        status, err = 500, "-"
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = rid
            if path.startswith("/api/"):
                response.headers["Cache-Control"] = "no-store"
            return response
        except Exception as e:  # pragma: no cover
            err = type(e).__name__
            raise
        finally:
            ms = int((time.perf_counter() - t0) * 1000)
            # Yalnız istek kimliği, aşama, süre ve hata sınıfı; gövde ve sorgu dizesi loglanmaz.
            log.info("rid=%s stage=http method=%s path=%s status=%s duration_ms=%d error=%s",
                     rid, request.method, path, status, ms, err)

    app.include_router(auth_router)
    app.include_router(consent_router)
    app.include_router(router)
    _mount_spa(app, settings.frontend_dist)
    return app


def _mount_spa(app: FastAPI, dist: Path | None) -> None:
    """/api rotalarından sonra gelir. Dosya varsa onu, yoksa index.html döner (/davet/… dahil)."""

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    async def api_not_found(rest: str):
        return error_response(404, "NOT_FOUND", "Kayıt bulunamadı.")

    if dist is None:
        return
    root = dist.resolve()
    index = root / "index.html"

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path:
            candidate = (root / full_path).resolve()
            if candidate.is_relative_to(root) and candidate.is_file():
                headers = {}
                if full_path in ("sw.js", "service-worker.js") or full_path.endswith(".webmanifest"):
                    headers["Cache-Control"] = "no-cache"
                return FileResponse(candidate, headers=headers)
        if index.is_file():
            return FileResponse(index, headers={"Cache-Control": "no-cache"})
        return error_response(404, "NOT_FOUND", "Arayüz derlemesi bulunamadı.")


def _configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # httpx istek URL'lerini INFO seviyesinde loglar; gürültüyü kes.
    logging.getLogger("httpx").setLevel(logging.WARNING)


_configure_logging()


def get_app() -> FastAPI:
    """uvicorn için fabrika: `uvicorn app.main:get_app --factory`."""
    return create_app()
