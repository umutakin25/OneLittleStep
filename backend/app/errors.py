"""Sözleşmedeki hata gövdesi: {"error": {"code": "...", "message": "..."}}."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, headers: dict | None = None):
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.headers = headers


def error_response(status: int, code: str, message: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message}},
        headers=headers,
    )


# Kısa yardımcılar
def unauthenticated() -> ApiError:
    return ApiError(401, "UNAUTHENTICATED", "Oturum bulunamadı. Lütfen giriş yapın.")


def forbidden(msg: str = "Bu işlem için yetkiniz yok.") -> ApiError:
    return ApiError(403, "FORBIDDEN", msg)


def not_found() -> ApiError:
    return ApiError(404, "NOT_FOUND", "Kayıt bulunamadı.")


def validation(msg: str) -> ApiError:
    return ApiError(422, "VALIDATION_ERROR", msg)


_HTTP_CODES = {
    401: ("UNAUTHENTICATED", "Oturum bulunamadı. Lütfen giriş yapın."),
    403: ("FORBIDDEN", "Bu işlem için yetkiniz yok."),
    404: ("NOT_FOUND", "Kayıt bulunamadı."),
    405: ("METHOD_NOT_ALLOWED", "Bu yöntem desteklenmiyor."),
    413: ("PHOTO_TOO_LARGE", "Fotoğraf en fazla 5 MiB olabilir."),
}


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError):
        return error_response(exc.status, exc.code, exc.message, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        # Ayrıntıyı yalnız alan adıyla ver; istek gövdesini geri yansıtma.
        fields = []
        for e in exc.errors():
            loc = [str(p) for p in e.get("loc", []) if p not in ("body", "query", "path")]
            if loc:
                fields.append(".".join(loc))
        msg = "İstek doğrulanamadı."
        if fields:
            msg += " Alan: " + ", ".join(sorted(set(fields)))
        return error_response(422, "VALIDATION_ERROR", msg)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        if exc.status_code == 400:
            # Bozuk JSON / gövde: sözleşmede 400 yok, doğrulama hatası olarak döner.
            return error_response(422, "VALIDATION_ERROR", "İstek gövdesi okunamadı.")
        code, msg = _HTTP_CODES.get(exc.status_code, ("ERROR", "İstek işlenemedi."))
        return error_response(exc.status_code, code, msg, getattr(exc, "headers", None))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        return error_response(500, "INTERNAL_ERROR", "Beklenmeyen bir hata oluştu.")
