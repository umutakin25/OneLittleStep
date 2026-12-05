"""REST uç noktaları: /api/v1."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from starlette.formparsers import MultiPartParser

from . import profile as prof
from .ai.notes import UNCLEAR, analyze_note_live, analyze_note_mock
from .ai.planner import choose_plan_live
from .ai.rules import HistoryItem, NoEligibleMethod, choose_deterministic, eligible_pairs, render_steps
from .ai.vision import analyze_photo_live, analyze_photo_mock
from .catalog import Catalog
from .config import Settings
from .db import connect, tx
from .errors import ApiError, forbidden, not_found, unauthenticated, validation
from .photo import MAX_BYTES, prepare_photo, too_large, unsupported
from .report import week_report
from .schemas import AttemptIn, NoteIn, OnboardingIn, PlanIn, RegisterIn, SessionIn
from .security import hmac_hash, new_access_code, new_id, new_token, same
from .timeutil import iso, now_iso, parse_iso, utcnow, week_start

# Yüklenen fotoğraf diske taşmasın: multipart parçaları bellekte kalır (sınır zaten 5 MiB).
MultiPartParser.spool_max_size = 8 * 1024 * 1024

COOKIE = "ols_session"
PARENT_TTL = timedelta(days=30)
TEACHER_TTL = timedelta(hours=12)
ANALYSIS_TTL = timedelta(minutes=15)
FAULTS_PLAN = {"spark_timeout", "spark_invalid", "spark_unauthorized"}
FAULTS_NOTE = {"spark_timeout", "spark_invalid"}

router = APIRouter(prefix="/api/v1")


# --- Bağımlılıklar --------------------------------------------------------

def settings_of(request: Request) -> Settings:
    return request.app.state.settings


def catalog_of(request: Request) -> Catalog:
    return request.app.state.catalog


def get_db(request: Request):
    conn = connect(request.app.state.settings.sqlite_path)
    try:
        yield conn
    finally:
        conn.close()


@dataclass
class Session:
    id: str
    role: str
    teacher_id: str | None
    parent_id: str | None
    student_id: str | None


def current_session(request: Request, conn: sqlite3.Connection = Depends(get_db)) -> Session | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    s = settings_of(request)
    row = conn.execute(
        "SELECT s.id, s.role, s.teacher_id, s.parent_id, s.expires_at, p.student_id "
        "FROM sessions s LEFT JOIN parents p ON p.id = s.parent_id WHERE s.token_hash = ?",
        (hmac_hash(s.session_secret, "session", token),),
    ).fetchone()
    if row is None or parse_iso(row["expires_at"]) <= utcnow():
        return None
    return Session(row["id"], row["role"], row["teacher_id"], row["parent_id"], row["student_id"])


def require_teacher(sess: Session | None = Depends(current_session)) -> Session:
    if sess is None:
        raise unauthenticated()
    if sess.role != "teacher":
        raise forbidden()
    return sess


def require_parent_any(sess: Session | None = Depends(current_session)) -> Session:
    if sess is None:
        raise unauthenticated()
    if sess.role != "parent":
        raise forbidden()
    return sess


def _profile_row(conn: sqlite3.Connection, parent_id: str):
    return conn.execute("SELECT answers, completed_at FROM profiles WHERE parent_id = ?", (parent_id,)).fetchone()


def require_parent(
    sess: Session = Depends(require_parent_any), conn: sqlite3.Connection = Depends(get_db)
) -> Session:
    """Ön tanıması tamamlanmış veli."""
    if _profile_row(conn, sess.parent_id) is None:
        raise ApiError(403, "ONBOARDING_REQUIRED", "Önce kısa ön tanıma formunu doldurun.")
    return sess


def _client_ip(request: Request) -> str:
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "unknown")


def rate_limit(request: Request, bucket: str) -> None:
    wait = request.app.state.rate_limiter.hit(bucket, _client_ip(request))
    if wait is not None:
        raise ApiError(
            429, "RATE_LIMITED", "Çok fazla deneme yapıldı. Lütfen biraz sonra tekrar deneyin.",
            headers={"Retry-After": str(int(wait))},
        )


def _test_fault(request: Request, allowed: set[str]) -> str | None:
    if not settings_of(request).is_mock:
        return None  # canlı modda yok sayılır
    v = (request.headers.get("x-test-fault") or "").strip()
    return v if v in allowed else None


def _rid(request: Request) -> str:
    return getattr(request.state, "request_id", "-")


# --- Oturum yardımcıları --------------------------------------------------

def _open_session(conn, settings: Settings, response: Response, role: str, teacher_id=None, parent_id=None) -> None:
    token = new_token()
    ttl = PARENT_TTL if role == "parent" else TEACHER_TTL
    now = utcnow()
    conn.execute(
        "INSERT INTO sessions (id, token_hash, role, teacher_id, parent_id, created_at, expires_at) VALUES (?,?,?,?,?,?,?)",
        (new_id("ses"), hmac_hash(settings.session_secret, "session", token), role, teacher_id, parent_id,
         iso(now), iso(now + ttl)),
    )
    conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (iso(now),))
    response.set_cookie(
        COOKIE, token, max_age=int(ttl.total_seconds()), httponly=True, samesite="lax",
        secure=settings.cookie_secure, path="/",
    )


def _end_current(conn, request: Request) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        conn.execute(
            "DELETE FROM sessions WHERE token_hash = ?",
            (hmac_hash(settings_of(request).session_secret, "session", token),),
        )


# --- Açık uç noktalar ------------------------------------------------------

@router.get("/health")
def health(request: Request):
    return {"status": "ok", "mode": settings_of(request).app_mode}


@router.post("/session")
def login(body: SessionIn, request: Request, response: Response, conn: sqlite3.Connection = Depends(get_db)):
    rate_limit(request, "login")
    s = settings_of(request)
    code = body.access_code.strip()
    bad = ApiError(401, "INVALID_ACCESS_CODE", "Giriş kodu hatalı.")
    with tx(conn):
        if body.role == "teacher":
            if not same(code, s.teacher_code):
                raise bad
            _end_current(conn, request)
            _open_session(conn, s, response, "teacher", teacher_id="t_demo")
        else:
            row = conn.execute(
                "SELECT id FROM parents WHERE code_hash = ?", (hmac_hash(s.session_secret, "parent_code", code),)
            ).fetchone()
            if row is None:
                raise bad
            _end_current(conn, request)
            _open_session(conn, s, response, "parent", parent_id=row["id"])
    return {"role": body.role}


@router.delete("/session", status_code=204)
def logout(request: Request, sess: Session | None = Depends(current_session), conn: sqlite3.Connection = Depends(get_db)):
    if sess is None:
        raise unauthenticated()
    with tx(conn):
        conn.execute("DELETE FROM sessions WHERE id = ?", (sess.id,))
    resp = Response(status_code=204)
    resp.delete_cookie(COOKIE, path="/", httponly=True, samesite="lax", secure=settings_of(request).cookie_secure)
    return resp


@router.post("/parent/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response, conn: sqlite3.Connection = Depends(get_db)):
    rate_limit(request, "register")
    s = settings_of(request)
    name = " ".join(body.parent_name.split())
    if not name:
        raise validation("Ad boş olamaz.")
    invite = body.invite_code.strip().upper()
    student = conn.execute(
        "SELECT id FROM students WHERE invite_code IS NOT NULL AND UPPER(invite_code) = ?", (invite,)
    ).fetchone()
    if student is None:
        raise ApiError(401, "INVALID_INVITE_CODE", "Davet kodu geçersiz.")
    pid = new_id("p")
    with tx(conn):
        for _ in range(50):
            code = new_access_code()
            if code in (s.parent_code, s.teacher_code):
                continue
            h = hmac_hash(s.session_secret, "parent_code", code)
            if conn.execute("SELECT 1 FROM parents WHERE code_hash = ?", (h,)).fetchone() is None:
                break
        else:
            raise ApiError(503, "MODEL_UNAVAILABLE", "Kod üretilemedi, lütfen tekrar deneyin.")
        conn.execute(
            "INSERT INTO parents (id, student_id, name, code_hash, created_at) VALUES (?,?,?,?,?)",
            (pid, student["id"], name, h, now_iso()),
        )
        _end_current(conn, request)
        _open_session(conn, s, response, "parent", parent_id=pid)
    return {"role": "parent", "access_code": code}


# --- Ön tanıma -------------------------------------------------------------

def _answers(conn, parent_id: str) -> tuple[dict | None, str | None]:
    row = _profile_row(conn, parent_id)
    if row is None:
        return None, None
    return json.loads(row["answers"]), row["completed_at"]


@router.get("/parent/onboarding")
def get_onboarding(request: Request, sess: Session = Depends(require_parent_any), conn=Depends(get_db)):
    cat = catalog_of(request)
    answers, _ = _answers(conn, sess.parent_id)
    return {
        "completed": answers is not None,
        "consent_text": cat.consent_text,
        "questions": [
            {k: q[k] for k in ("id", "area", "text", "type")} | {"options": q["options"]} for q in cat.questions
        ],
        "answers": answers or {},
    }


@router.post("/parent/onboarding")
def post_onboarding(body: OnboardingIn, request: Request, sess: Session = Depends(require_parent_any), conn=Depends(get_db)):
    cat = catalog_of(request)
    if body.consent is not True:
        raise validation("Devam etmek için onay vermelisiniz.")
    answers = prof.validate_answers(cat, [a.model_dump() for a in body.answers])
    completed_at = now_iso()
    with tx(conn):
        conn.execute(
            "INSERT INTO profiles (parent_id, student_id, answers, completed_at) VALUES (?,?,?,?) "
            "ON CONFLICT(parent_id) DO UPDATE SET answers = excluded.answers, completed_at = excluded.completed_at",
            (sess.parent_id, sess.student_id, json.dumps(answers), completed_at),
        )
    return {"profile": prof.build_profile(cat, answers, completed_at)}


# --- Veli ------------------------------------------------------------------

def _latest_note(conn, student_id: str) -> dict | None:
    r = conn.execute(
        "SELECT id, student_id, text, created_at FROM notes WHERE student_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (student_id,),
    ).fetchone()
    return dict(r) if r else None


@router.get("/parent/home")
def parent_home(request: Request, sess: Session = Depends(require_parent_any), conn=Depends(get_db)):
    cat = catalog_of(request)
    row = conn.execute(
        "SELECT p.name AS parent_name, s.id AS sid, s.label, t.name AS teacher_name, t.center_name "
        "FROM parents p JOIN students s ON s.id = p.student_id JOIN teachers t ON t.id = s.teacher_id WHERE p.id = ?",
        (sess.parent_id,),
    ).fetchone()
    answers, _ = _answers(conn, sess.parent_id)
    return {
        "parent_name": row["parent_name"],
        "student": {"id": row["sid"], "label": row["label"]},
        "teacher_name": row["teacher_name"],
        "center_name": row["center_name"],
        "onboarding_completed": answers is not None,
        "age_band": (answers or {}).get(prof.AGE_QUESTION),
        "goals": prof.goals_public(cat, answers),
        "teacher_note": _latest_note(conn, row["sid"]),
        "week_report": week_report(conn, cat, row["sid"]),
    }


def _attempt_public(cat: Catalog, r) -> dict:
    m = cat.methods_by_id.get(r["method_id"], {})
    g = cat.goals_by_id.get(r["goal_id"], {})
    return {
        "id": r["id"],
        "student_id": r["student_id"],
        "plan_id": r["plan_id"],
        "goal_id": r["goal_id"],
        "goal_title": g.get("title"),
        "method_id": r["method_id"],
        "method_title": m.get("title"),
        "input": r["input"],
        "outcome": r["outcome"],
        "note": r["note"],
        "observations": json.loads(r["observations"]),
        "summary": r["summary"],
        "analysis_source": r["analysis_source"],
        "created_at": r["created_at"],
    }


@router.get("/parent/attempts")
def parent_attempts(request: Request, sess: Session = Depends(require_parent), conn=Depends(get_db)):
    cat = catalog_of(request)
    rows = conn.execute(
        "SELECT * FROM attempts WHERE student_id = ? ORDER BY created_at DESC, rowid DESC", (sess.student_id,)
    ).fetchall()
    return {"attempts": [_attempt_public(cat, r) for r in rows]}


@router.get("/materials")
def materials(request: Request, sess: Session = Depends(require_parent)):
    cat = catalog_of(request)
    return {"materials": [cat.material_public(m) for m in cat.material_order]}


# --- Fotoğraf analizi -----------------------------------------------------

async def _read_limited_body(request: Request) -> bytes:
    limit = MAX_BYTES + 256 * 1024  # multipart zarfı için pay
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > limit:
        raise too_large()
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise too_large()
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/parent/analyses")
async def create_analysis(request: Request, sess: Session = Depends(require_parent)):
    settings, cat = settings_of(request), catalog_of(request)
    ctype = request.headers.get("content-type", "")
    if not ctype.startswith("multipart/form-data"):
        raise validation("Fotoğraf multipart 'photo' alanında gönderilmeli.")
    request._body = await _read_limited_body(request)  # form() bu baytları kullanır
    try:
        form = await request.form(max_files=1, max_fields=5, max_part_size=MAX_BYTES + 1)
    except Exception:
        raise validation("Form okunamadı.")
    photo = form.get("photo")
    if photo is None or isinstance(photo, str):
        raise validation("Fotoğraf multipart 'photo' alanında gönderilmeli.")
    data = await photo.read()
    filename = photo.filename
    await form.close()
    if len(data) > MAX_BYTES:
        raise too_large()
    if not data:
        raise unsupported()

    jpeg = await run_in_threadpool(prepare_photo, data)
    del data
    if settings.is_mock:
        result = analyze_photo_mock(cat, filename)
    else:
        result = await run_in_threadpool(analyze_photo_live, request.app.state.model_client, cat, jpeg, _rid(request))
    del jpeg

    aid = new_id("an")
    now = utcnow()

    def _store():
        conn = connect(settings.sqlite_path)
        try:
            with tx(conn):
                conn.execute(
                    "INSERT INTO analyses (id, session_id, parent_id, student_id, status, reason_code, candidate_ids, "
                    "excluded_ids, dynamic_materials, source, created_at, expires_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (aid, sess.id, sess.parent_id, sess.student_id, result.status, result.reason_code,
                     json.dumps(result.candidate_ids), json.dumps(result.excluded, ensure_ascii=False),
                     json.dumps(result.dynamic, ensure_ascii=False),
                     settings.app_mode, iso(now), iso(now + ANALYSIS_TTL)),
                )
        finally:
            conn.close()

    await run_in_threadpool(_store)
    ready = result.status == "ready"
    mats = cat.lookup(result.dynamic)
    return {
        "analysis_id": aid if ready else None,
        "status": result.status,
        "candidates": [cat.material_public(m, mats) for m in result.candidate_ids] if ready else [],
        "excluded": list(result.excluded) if ready else [],
        "reason_code": result.reason_code,
    }


# --- Plan -------------------------------------------------------------------

def _history(conn, student_id: str) -> list[HistoryItem]:
    rows = conn.execute(
        "SELECT goal_id, method_id, outcome, observations FROM attempts WHERE student_id = ? "
        "ORDER BY created_at DESC, rowid DESC",
        (student_id,),
    ).fetchall()
    return [HistoryItem(r["goal_id"], r["method_id"], r["outcome"], tuple(json.loads(r["observations"]))) for r in rows]


def _week_counts(conn, student_id: str) -> dict[str, int]:
    rows = conn.execute(
        "SELECT goal_id, COUNT(*) AS n FROM attempts WHERE student_id = ? AND created_at >= ? GROUP BY goal_id",
        (student_id, iso(week_start())),
    ).fetchall()
    return {r["goal_id"]: r["n"] for r in rows}


def _plan_public(cat: Catalog, r) -> dict:
    m = cat.methods_by_id[r["method_id"]]
    return {
        "id": r["id"],
        "goal_id": r["goal_id"],
        "goal_title": cat.goals_by_id[r["goal_id"]]["title"],
        "goal_reason": cat.goal_reason_texts[r["goal_reason_code"]],
        "method_id": r["method_id"],
        "method_title": m["title"],
        "method_version": r["method_version"],
        "duration_min": r["duration_min"],
        "support_level": r["support_level"],
        "reason": cat.reason_texts[r["reason_code"]],
        "materials": _plan_materials(cat, r),
        "steps": json.loads(r["steps"]),
        "source": r["source"],
        "created_at": r["created_at"],
    }


def _plan_materials(cat: Catalog, r) -> list[dict]:
    """Plan kaydındaki kopya (dinamik malzemeler analiz süresi dolsa da görünür); yoksa katalog."""
    snap = r["materials"] if "materials" in r.keys() else None
    if snap:
        return json.loads(snap)
    return [cat.material_public(x) for x in json.loads(r["material_ids"]) if x in cat.materials]


@router.post("/parent/plans", status_code=201)
def create_plan(body: PlanIn, request: Request, sess: Session = Depends(require_parent), conn=Depends(get_db)):
    settings, cat = settings_of(request), catalog_of(request)
    if body.confirmed is not True:
        raise validation("Malzemelerin uygun olduğunu ve çocuğun yanında olacağınızı onaylamalısınız.")
    mids = body.material_ids
    if len(set(mids)) != len(mids):
        raise validation("Malzemeler benzersiz olmalı.")
    if body.exclude_method_id is not None and body.exclude_method_id not in cat.methods_by_id:
        raise validation("Bilinmeyen yöntem.")

    if body.analysis_id is not None:
        an = conn.execute(
            "SELECT * FROM analyses WHERE id = ? AND parent_id = ? AND session_id = ?",
            (body.analysis_id, sess.parent_id, sess.id),
        ).fetchone()
        if an is None or an["status"] != "ready":
            raise not_found()
        if parse_iso(an["expires_at"]) <= utcnow():
            raise ApiError(409, "STALE_ANALYSIS", "Fotoğraf analizinin süresi doldu. Lütfen yeni fotoğraf çekin.")
        allowed = set(json.loads(an["candidate_ids"]))
        mats = cat.lookup(json.loads(an["dynamic_materials"] or "{}"))
    else:
        # Elle seçim yolu yalnız katalogdur; dinamik (d_) ID burada 422 olur.
        allowed = set(cat.materials)
        mats = cat.materials
    if any(m not in allowed for m in mids):
        raise validation("Seçilen malzeme bu analizde ya da katalogda yok.")

    answers, _ = _answers(conn, sess.parent_id)
    states = prof.goal_states(cat, answers)
    history = _history(conn, sess.student_id)
    week = _week_counts(conn, sess.student_id)
    pairs = eligible_pairs(cat, mids, states, body.exclude_method_id, mats)
    if not pairs:
        raise ApiError(409, "NO_ELIGIBLE_METHOD", "Bu malzemelerle uygun etkinlik bulamadık, başka malzeme seçin.")

    choice, source = None, None
    if settings.is_mock:
        source = "fallback" if _test_fault(request, FAULTS_PLAN) else "mock"
    else:
        choice = choose_plan_live(
            request.app.state.model_client, cat, pairs, states, week, history, mids,
            prof.coded_profile(answers), body.exclude_method_id, _rid(request), mats,
        )
        source = "spark" if choice is not None else "fallback"
    if choice is None:
        try:
            choice = choose_deterministic(cat, pairs, states, week, history, mids, body.exclude_method_id)
        except NoEligibleMethod:
            raise ApiError(503, "MODEL_UNAVAILABLE", "Şu anda plan üretilemiyor. Lütfen biraz sonra tekrar deneyin.")

    m = choice.pair.method
    pid = new_id("pl")
    row = {
        "id": pid,
        "goal_id": choice.pair.goal_id,
        "goal_reason_code": choice.goal_reason_code,
        "method_id": m["id"],
        "method_version": m["version"],
        "duration_min": m["duration_min"],
        "support_level": states[choice.pair.goal_id]["support_level"],
        "reason_code": choice.reason_code,
        "material_ids": json.dumps(choice.materials),
        "materials": json.dumps([cat.material_public(x, mats) for x in choice.materials], ensure_ascii=False),
        "steps": json.dumps(render_steps(cat, choice.actions, mats), ensure_ascii=False),
        "source": source,
        "created_at": now_iso(),
    }
    with tx(conn):
        conn.execute(
            "INSERT INTO plans (id, parent_id, student_id, analysis_id, goal_id, goal_reason_code, method_id, method_version, "
            "duration_min, support_level, reason_code, material_ids, materials, actions, steps, source, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, sess.parent_id, sess.student_id, body.analysis_id, row["goal_id"], row["goal_reason_code"],
             row["method_id"], row["method_version"], row["duration_min"], row["support_level"], row["reason_code"],
             row["material_ids"], row["materials"], json.dumps([{"action_id": a, "material_id": mm} for a, mm in choice.actions]),
             row["steps"], source, row["created_at"]),
        )
    return _plan_public(cat, row)


# --- Sonuç girişi -----------------------------------------------------------

def _same_content(existing, input_kind: str, outcome: str | None, note: str | None) -> bool:
    if existing["input"] != input_kind:
        return False
    if input_kind == "button":
        return existing["outcome"] == outcome
    return existing["note"] == note


@router.post("/parent/attempts", status_code=201)
def create_attempt(body: AttemptIn, request: Request, sess: Session = Depends(require_parent), conn=Depends(get_db)):
    settings, cat = settings_of(request), catalog_of(request)
    if (body.outcome is None) == (body.note is None):
        raise validation("Ya bir sonuç düğmesi ya da bir not gönderin (ikisi birden değil).")
    note = None
    if body.note is not None:
        note = body.note.strip()
        if not 1 <= len(note) <= 1000:
            raise validation("Not 1–1000 karakter olmalı.")
    input_kind = "button" if body.outcome is not None else "note"

    plan = conn.execute(
        "SELECT * FROM plans WHERE id = ? AND student_id = ?", (body.plan_id, sess.student_id)
    ).fetchone()
    if plan is None:
        raise not_found()

    def existing_response():
        ex = conn.execute("SELECT * FROM attempts WHERE plan_id = ?", (plan["id"],)).fetchone()
        if ex is None:
            return None
        if _same_content(ex, input_kind, body.outcome, note):
            return JSONResponse(status_code=200, content=_attempt_public(cat, ex))
        raise ApiError(409, "ATTEMPT_ALREADY_RECORDED", "Bu etkinlik için sonuç zaten kaydedildi.")

    early = existing_response()
    if early is not None:
        return early

    # Model çağrısı işlem dışında yapılır; yazma kilidi tutulmaz.
    if input_kind == "button":
        outcome, observations, summary, source = body.outcome, [], None, "parent"
    else:
        if settings.is_mock:
            res = UNCLEAR if _test_fault(request, FAULTS_NOTE) else analyze_note_mock(note)
        else:
            res = _analyze_note(conn, request, cat, plan, sess, note)
        outcome, observations, summary, source = res.outcome, res.observations, res.summary, res.analysis_source

    aid = new_id("at")
    try:
        with tx(conn):
            again = existing_response()
            if again is not None:
                return again
            conn.execute(
                "INSERT INTO attempts (id, plan_id, parent_id, student_id, goal_id, method_id, input, outcome, note, "
                "observations, summary, analysis_source, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (aid, plan["id"], sess.parent_id, sess.student_id, plan["goal_id"], plan["method_id"], input_kind,
                 outcome, note, json.dumps(observations), summary, source, now_iso()),
            )
    except sqlite3.IntegrityError:
        again = existing_response()
        if again is not None:
            return again
        raise
    r = conn.execute("SELECT * FROM attempts WHERE id = ?", (aid,)).fetchone()
    return _attempt_public(cat, r)


def _analyze_note(conn, request: Request, cat: Catalog, plan, sess: Session, note: str):
    answers, _ = _answers(conn, sess.parent_id)
    label = conn.execute("SELECT label FROM students WHERE id = ?", (sess.student_id,)).fetchone()["label"]
    recent = conn.execute(
        "SELECT outcome, observations FROM attempts WHERE student_id = ? AND goal_id = ? "
        "ORDER BY created_at DESC, rowid DESC LIMIT 3",
        (sess.student_id, plan["goal_id"]),
    ).fetchall()
    m = cat.methods_by_id[plan["method_id"]]
    context = {
        "goal": cat.goals_by_id[plan["goal_id"]]["title"],
        "method": m["title"],
        "steps": json.loads(plan["steps"]),
        "support_level": plan["support_level"],
        "profile": prof.coded_profile(answers),
        "recent_attempts": [{"outcome": r["outcome"], "observations": json.loads(r["observations"])} for r in recent],
    }
    return analyze_note_live(
        request.app.state.model_client, cat, note=note, child_names=[label], context=context, request_id=_rid(request)
    )


# --- Öğretmen ---------------------------------------------------------------

@router.get("/teacher/dashboard")
def dashboard(request: Request, sess: Session = Depends(require_teacher), conn=Depends(get_db)):
    cat = catalog_of(request)
    t = conn.execute("SELECT name, center_name FROM teachers WHERE id = ?", (sess.teacher_id,)).fetchone()
    studs = conn.execute(
        "SELECT id, label, invite_code FROM students WHERE teacher_id = ? ORDER BY id", (sess.teacher_id,)
    ).fetchall()
    students = []
    for s in studs:
        p = conn.execute(
            "SELECT answers, completed_at FROM profiles WHERE student_id = ? ORDER BY completed_at DESC, rowid DESC LIMIT 1",
            (s["id"],),
        ).fetchone()
        students.append({
            "id": s["id"],
            "label": s["label"],
            "invite_code": s["invite_code"],
            "profile": prof.build_profile(cat, json.loads(p["answers"]), p["completed_at"]) if p else None,
            "week_report": week_report(conn, cat, s["id"]),
        })
    ids = [s["id"] for s in studs]
    marks = ",".join("?" * len(ids)) or "NULL"
    attempts = conn.execute(
        f"SELECT * FROM attempts WHERE student_id IN ({marks}) ORDER BY created_at DESC, rowid DESC LIMIT 200", ids
    ).fetchall()
    notes = conn.execute(
        f"SELECT id, student_id, text, created_at FROM notes WHERE student_id IN ({marks}) "
        "ORDER BY created_at DESC, rowid DESC LIMIT 100",
        ids,
    ).fetchall()
    return {
        "teacher_name": t["name"],
        "center_name": t["center_name"],
        "students": students,
        "attempts": [_attempt_public(cat, r) for r in attempts],
        "notes": [dict(n) for n in notes],
    }


@router.post("/teacher/notes", status_code=201)
def create_note(body: NoteIn, sess: Session = Depends(require_teacher), conn=Depends(get_db)):
    text = body.text.strip()
    if not 1 <= len(text) <= 500:
        raise validation("Not 1–500 karakter olmalı.")
    st = conn.execute(
        "SELECT id FROM students WHERE id = ? AND teacher_id = ?", (body.student_id, sess.teacher_id)
    ).fetchone()
    if st is None:
        raise not_found()
    note = {"id": new_id("n"), "student_id": st["id"], "text": text, "created_at": now_iso()}
    with tx(conn):
        conn.execute(
            "INSERT INTO notes (id, teacher_id, student_id, text, created_at) VALUES (?,?,?,?,?)",
            (note["id"], sess.teacher_id, note["student_id"], note["text"], note["created_at"]),
        )
    return note
