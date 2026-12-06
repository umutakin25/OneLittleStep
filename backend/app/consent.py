"""KVKK: aydınlatma metni, onay durumu ve onay kaydı (content/kvkk.v1.json).

- GET  /kvkk     oturumsuz; dosya içeriği olduğu gibi.
- GET  /consent  {required, version, role}: kullanıcının güncel sürüm için kaydı yoksa required true.
- POST /consent  {version, aydinlatma, acik_riza, taahhut}: aydınlatma herkes için, açık rıza veli için,
                 taahhüt öğretmen ve yönetici için true olmalı (yoksa 422); sürüm güncel değilse 409.
- require_consent: KVKK_ENFORCE açıkken onayı olmayan kullanıcıya 403 consent_required (varsayılan kapalı).
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Request

from .db import tx
from .deps import Session, catalog_of, get_db, require_session, settings_of
from .errors import ApiError, validation
from .schemas import ConsentIn
from .security import new_id
from .timeutil import now_iso

router = APIRouter(prefix="/api/v1")

STAFF_ROLES = ("teacher", "admin")


def current_version(request: Request) -> str:
    return catalog_of(request).kvkk["version"]


def has_consent(conn: sqlite3.Connection, user_id: str, version: str) -> bool:
    return conn.execute("SELECT 1 FROM consents WHERE user_id = ? AND version = ? LIMIT 1",
                        (user_id, version)).fetchone() is not None


def consent_required() -> ApiError:
    return ApiError(403, "consent_required", "Devam etmek için KVKK onayını vermelisiniz.")


def require_consent(request: Request, sess: Session = Depends(require_session),
                    conn: sqlite3.Connection = Depends(get_db)) -> None:
    """KVKK_ENFORCE kapalıyken hiçbir şey yapmaz (mevcut davranış)."""
    if not settings_of(request).kvkk_enforce:
        return
    if not has_consent(conn, sess.user_id, current_version(request)):
        raise consent_required()


@router.get("/kvkk")
def get_kvkk(request: Request):
    return catalog_of(request).kvkk


@router.get("/consent")
def get_consent(request: Request, sess: Session = Depends(require_session), conn=Depends(get_db)):
    version = current_version(request)
    return {"required": not has_consent(conn, sess.user_id, version), "version": version, "role": sess.role}


@router.post("/consent")
def post_consent(body: ConsentIn, request: Request, sess: Session = Depends(require_session), conn=Depends(get_db)):
    if body.aydinlatma is not True:
        raise validation("Aydınlatma metnini okuduğunuzu onaylamalısınız.")
    if sess.role == "parent" and body.acik_riza is not True:
        raise validation("Devam etmek için açık rıza vermelisiniz.")
    if sess.role in STAFF_ROLES and body.taahhut is not True:
        raise validation("Devam etmek için taahhüdü kabul etmelisiniz.")
    version = current_version(request)
    if body.version != version:
        raise ApiError(409, "CONSENT_VERSION_MISMATCH", "Metin güncellendi. Lütfen sayfayı yenileyip yeniden onaylayın.")
    with tx(conn):
        conn.execute(
            "INSERT INTO consents (id, user_id, role, version, aydinlatma, acik_riza, taahhut, accepted_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (new_id("cns"), sess.user_id, sess.role, version, 1, int(body.acik_riza is True),
             int(body.taahhut is True), now_iso()),
        )
    return {"required": False}
