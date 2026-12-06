"""REST uç noktaları: /api/v1."""
from __future__ import annotations

import json
import sqlite3
from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from starlette.formparsers import MultiPartParser

from . import profile as prof
from .ai import generator as gen
from .ai.notes import UNCLEAR, analyze_note_live, analyze_note_mock
from .ai.rules import HistoryItem, NoEligibleMethod, choose_deterministic, eligible_pairs, render_steps
from .ai.vision import analyze_photo_live, analyze_photo_mock
from .catalog import Catalog
from .auth import student_public
from .consent import require_consent
from .db import connect, tx
from .deps import Session, catalog_of, get_db, require_parent, require_parent_any, require_teacher, rid, settings_of
from .errors import ApiError, not_found, validation
from .photo import MAX_BYTES, prepare_photo, too_large, unsupported
from .report import week_report
from .schemas import AttemptIn, NoteIn, OnboardingIn, PlanIn
from .security import new_id
from .timeutil import iso, now_iso, parse_iso, utcnow, week_start

# Yüklenen fotoğraf diske taşmasın: multipart parçaları bellekte kalır (sınır zaten 5 MiB).
MultiPartParser.spool_max_size = 8 * 1024 * 1024

ANALYSIS_TTL = timedelta(minutes=15)
FAULTS_PLAN = {"spark_timeout", "spark_invalid", "spark_unauthorized"}
FAULTS_NOTE = {"spark_timeout", "spark_invalid"}

router = APIRouter(prefix="/api/v1")

# Denemeler plan başlığıyla okunur (v5: gen_/tpl_ yöntemlerinin başlığı plandadır).
ATTEMPTS = "SELECT a.*, p.title AS plan_title FROM attempts a LEFT JOIN plans p ON p.id = a.plan_id"


def method_title(cat: Catalog, method_id: str, plan_title: str | None) -> str | None:
    """Katalog yöntemi → katalog başlığı; fallback kalıbı → kalıp başlığı; Spark etkinliği → plan başlığı."""
    m = cat.methods_by_id.get(method_id) or cat.templates_by_id.get(method_id)
    if m is not None:
        return m["title"]
    return plan_title


def _test_fault(request: Request, allowed: set[str]) -> str | None:
    if not settings_of(request).is_mock:
        return None  # canlı modda yok sayılır
    v = (request.headers.get("x-test-fault") or "").strip()
    return v if v in allowed else None


def _rid(request: Request) -> str:
    return rid(request)


def _profile_row(conn: sqlite3.Connection, parent_id: str, student_id: str):
    """Ön tanıma velinin şu anki öğrencisine aittir (yeniden bağlanan velide eski profil sayılmaz)."""
    return conn.execute(
        "SELECT answers, completed_at FROM profiles WHERE parent_id = ? AND student_id = ?", (parent_id, student_id)
    ).fetchone()


# --- Ön tanıma -------------------------------------------------------------

def _answers(conn, parent_id: str, student_id: str) -> tuple[dict | None, str | None]:
    row = _profile_row(conn, parent_id, student_id)
    if row is None:
        return None, None
    return json.loads(row["answers"]), row["completed_at"]


@router.get("/parent/onboarding")
def get_onboarding(request: Request, sess: Session = Depends(require_parent_any), conn=Depends(get_db)):
    cat = catalog_of(request)
    answers, _ = _answers(conn, sess.parent_id, sess.student_id)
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
            "ON CONFLICT(parent_id) DO UPDATE SET student_id = excluded.student_id, answers = excluded.answers, "
            "completed_at = excluded.completed_at",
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
        "SELECT u.name AS parent_name, s.id AS sid, s.label, t.name AS teacher_name, "
        "COALESCE(c.name, t.center_name) AS center_name FROM users u JOIN students s ON s.id = ? "
        "JOIN teachers t ON t.id = s.teacher_id LEFT JOIN centers c ON c.id = t.center_id WHERE u.id = ?",
        (sess.student_id, sess.parent_id),
    ).fetchone()
    answers, _ = _answers(conn, sess.parent_id, sess.student_id)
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
    g = cat.goals_by_id.get(r["goal_id"], {})
    plan_title = r["plan_title"] if "plan_title" in r.keys() else None
    return {
        "id": r["id"],
        "student_id": r["student_id"],
        "plan_id": r["plan_id"],
        "goal_id": r["goal_id"],
        "goal_title": g.get("title"),
        "method_id": r["method_id"],
        "method_title": method_title(cat, r["method_id"], plan_title),
        "input": r["input"],
        "outcome": r["outcome"],
        "note": r["note"],
        "observations": json.loads(r["observations"]),
        "summary": r["summary"],
        "analysis_source": r["analysis_source"],
        "created_at": r["created_at"],
    }


@router.get("/parent/attempts", dependencies=[Depends(require_consent)])
def parent_attempts(request: Request, sess: Session = Depends(require_parent), conn=Depends(get_db)):
    cat = catalog_of(request)
    rows = conn.execute(
        f"{ATTEMPTS} WHERE a.student_id = ? ORDER BY a.created_at DESC, a.rowid DESC", (sess.student_id,)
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


@router.post("/parent/analyses", dependencies=[Depends(require_consent)])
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
                    "excluded_ids, dynamic_materials, candidate_colors, candidate_sizes, variant, source, created_at, "
                    "expires_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (aid, sess.id, sess.parent_id, sess.student_id, result.status, result.reason_code,
                     json.dumps(result.candidate_ids), json.dumps(result.excluded, ensure_ascii=False),
                     json.dumps(result.dynamic, ensure_ascii=False), json.dumps(result.colors, ensure_ascii=False),
                     json.dumps(result.sizes), "gen" if result.gen else None, settings.app_mode, iso(now), iso(now + ANALYSIS_TTL)),
                )
        finally:
            conn.close()

    await run_in_threadpool(_store)
    ready = result.status == "ready"
    mats = cat.lookup(result.dynamic, result.colors, result.sizes)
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
    keys = r.keys()
    title = (r["title"] if "title" in keys else None) or method_title(cat, r["method_id"], None)
    approach = (r["approach"] if "approach" in keys else None) or cat.approach_of(r["method_id"])
    return {
        "id": r["id"],
        "goal_id": r["goal_id"],
        "goal_title": cat.goals_by_id[r["goal_id"]]["title"],
        "goal_reason": cat.goal_reason_texts[r["goal_reason_code"]],
        "method_id": r["method_id"],
        "method_title": method_title(cat, r["method_id"], title),
        "method_version": r["method_version"],
        "title": title,
        "approach": approach,
        "duration_min": r["duration_min"],
        "support_level": r["support_level"],
        "reason": cat.reason_texts[r["reason_code"]],
        "materials": _plan_materials(cat, r),
        "steps": json.loads(r["steps"]),
        "source": r["source"],
        "based_on_note": bool(r["based_on_note"]) if "based_on_note" in keys else False,
        "created_at": r["created_at"],
    }


def _plan_materials(cat: Catalog, r) -> list[dict]:
    """Plan kaydındaki kopya (dinamik malzemeler analiz süresi dolsa da görünür); yoksa katalog."""
    snap = r["materials"] if "materials" in r.keys() else None
    if snap:
        return [{"id": m["id"], "label": m["label"], "color": m.get("color")} for m in json.loads(snap)]
    return [cat.material_public(x) for x in json.loads(r["material_ids"]) if x in cat.materials]


def _exclude_info(conn, cat: Catalog, student_id: str, method_id: str | None) -> tuple[str | None, str | None]:
    """"Başka yöntem dene": (mevcut hedef, dışarıda kalan yaklaşım). Bilinmeyen yöntem 422.
    Katalog yöntemi (meth_) ve fallback kalıbı (tpl_) hedefini katalogdan, Spark etkinliği (gen_X) bu öğrencinin
    o yöntemle kurulan son planından alır."""
    if method_id is None:
        return None, None
    if method_id in cat.methods_by_id:
        m = cat.methods_by_id[method_id]
        return m["goal_id"], m.get("approach")
    if method_id in cat.templates_by_id:
        t = cat.templates_by_id[method_id]
        return t["goal_id"], t["approach"]
    if method_id.startswith("gen_") and cat.approach_of(method_id):
        row = conn.execute(
            "SELECT goal_id FROM plans WHERE student_id = ? AND method_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (student_id, method_id),
        ).fetchone()
        if row is not None:
            return row["goal_id"], cat.approach_of(method_id)
    raise validation("Bilinmeyen yöntem.")


def _teacher_notes(conn, student_id: str) -> list[dict]:
    """Öğrencinin son 3 öğretmen notu (tarih sınırı yok), yeniden eskiye; ad [çocuk] ile maskeli (v5.1)."""
    rows = conn.execute(
        "SELECT text, created_at FROM notes WHERE student_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
        (student_id, gen.NOTE_LIMIT),
    ).fetchall()
    label = conn.execute("SELECT label FROM students WHERE id = ?", (student_id,)).fetchone()["label"]
    parents = [r["name"] for r in conn.execute(
        "SELECT u.name FROM parent_students ps JOIN users u ON u.id = ps.parent_id WHERE ps.student_id = ?",
        (student_id,),
    )]
    return gen.mask_teacher_notes(
        [{"text": r["text"], "created_at": parse_iso(r["created_at"])} for r in rows], [label], utcnow(), parents
    )


def _recent_plan_approaches(conn, cat: Catalog, student_id: str) -> list[str]:
    """Öğrencinin son 10 planının yaklaşımları, yeniden eskiye (v5.3 dönüşümlü yaklaşım seçimi)."""
    rows = conn.execute(
        "SELECT method_id, approach FROM plans WHERE student_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 10",
        (student_id,),
    ).fetchall()
    return [a for a in ((r["approach"] or cat.approach_of(r["method_id"])) for r in rows) if a]


def _no_eligible() -> ApiError:
    return ApiError(409, "NO_ELIGIBLE_METHOD", "Bu malzemelerle uygun etkinlik bulamadık, başka malzeme seçin.")


@router.post("/parent/plans", status_code=201, dependencies=[Depends(require_consent)])
def create_plan(body: PlanIn, request: Request, sess: Session = Depends(require_parent), conn=Depends(get_db)):
    settings, cat = settings_of(request), catalog_of(request)
    if body.confirmed is not True:
        raise validation("Malzemelerin uygun olduğunu ve çocuğun yanında olacağınızı onaylamalısınız.")
    mids = body.material_ids
    if len(set(mids)) != len(mids):
        raise validation("Malzemeler benzersiz olmalı.")
    only_goal, exclude_approach = _exclude_info(conn, cat, sess.student_id, body.exclude_method_id)

    variant = None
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
        mats = cat.lookup(json.loads(an["dynamic_materials"] or "{}"), json.loads(an["candidate_colors"] or "{}"),
                          json.loads(an["candidate_sizes"] or "{}"))
        variant = an["variant"]
    else:
        # Elle seçim yolu yalnız katalogdur; dinamik (d_) ID burada 422 olur.
        allowed = set(cat.materials)
        mats = cat.materials
    if any(m not in allowed for m in mids):
        raise validation("Seçilen malzeme bu analizde ya da katalogda yok.")

    answers, _ = _answers(conn, sess.parent_id, sess.student_id)
    states = prof.goal_states(cat, answers)
    history = _history(conn, sess.student_id)
    week = _week_counts(conn, sess.student_id)

    if settings.is_mock and variant == "gen":
        row = _mock_gen_row(cat, mids, states, history, body.exclude_method_id)
    elif settings.is_mock:
        row = _template_row(cat, mids, mats, states, week, history, body.exclude_method_id,
                            "fallback" if _test_fault(request, FAULTS_PLAN) else "mock")
        if row is None:
            raise _no_eligible()
    else:
        row = _live_row(request, conn, cat, sess, answers, mids, mats, states, week, history, only_goal,
                        exclude_approach, body.exclude_method_id)

    pid = new_id("pl")
    row.update(id=pid, created_at=now_iso(),
               materials=json.dumps([cat.material_public(x, mats) for x in json.loads(row["material_ids"])],
                                    ensure_ascii=False))
    with tx(conn):
        conn.execute(
            "INSERT INTO plans (id, parent_id, student_id, analysis_id, goal_id, goal_reason_code, method_id, method_version, "
            "duration_min, support_level, reason_code, material_ids, materials, actions, steps, source, title, approach, "
            "based_on_note, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, sess.parent_id, sess.student_id, body.analysis_id, row["goal_id"], row["goal_reason_code"],
             row["method_id"], row["method_version"], row["duration_min"], row["support_level"], row["reason_code"],
             row["material_ids"], row["materials"], row["actions"], row["steps"], row["source"], row["title"],
             row["approach"], 1 if row["based_on_note"] else 0, row["created_at"]),
        )
    return _plan_public(cat, row)


def _template_row(cat: Catalog, mids, mats, states, week, history, exclude_method_id, source) -> dict:
    """Eski kalıp yolu (v3): mock ve canlıdaki son çare. Deterministik seçim."""
    exclude = exclude_method_id if exclude_method_id in cat.methods_by_id else None
    if exclude_method_id is not None and exclude is None:
        return None  # gen_/tpl_ alternatifi eski kalıplarda aranmaz
    pairs = eligible_pairs(cat, mids, states, exclude, mats)
    if not pairs:
        raise _no_eligible()
    try:
        choice = choose_deterministic(cat, pairs, states, week, history, mids, exclude)
    except NoEligibleMethod:
        raise ApiError(503, "MODEL_UNAVAILABLE", "Şu anda plan üretilemiyor. Lütfen biraz sonra tekrar deneyin.")
    m = choice.pair.method
    return {
        "goal_id": choice.pair.goal_id,
        "goal_reason_code": choice.goal_reason_code,
        "method_id": m["id"],
        "method_version": m["version"],
        "title": m["title"],
        "approach": m.get("approach"),
        "duration_min": m["duration_min"],
        "support_level": states[choice.pair.goal_id]["support_level"],
        "reason_code": choice.reason_code,
        "material_ids": json.dumps(choice.materials),
        "actions": json.dumps([{"action_id": a, "material_id": mm} for a, mm in choice.actions]),
        "steps": json.dumps(render_steps(cat, choice.actions, mats), ensure_ascii=False),
        "source": source,
        "based_on_note": False,
    }


def _generated_row(g: gen.Generated, goal_reason_code: str, states) -> dict:
    return {
        "goal_id": g.goal_id,
        "goal_reason_code": goal_reason_code,
        "method_id": g.method_id,
        "method_version": g.method_version,
        "title": g.title,
        "approach": g.approach,
        "duration_min": g.duration_min,
        "support_level": states[g.goal_id]["support_level"],
        "reason_code": g.reason_code,
        "material_ids": json.dumps(g.materials),
        "actions": "[]",
        "steps": json.dumps(g.steps, ensure_ascii=False),
        "source": g.source,
        "based_on_note": g.based_on_note,
    }


def _mock_gen_row(cat: Catalog, mids, states, history, exclude_method_id) -> dict:
    """Mock `gen_` öneki: sözleşmedeki sabit v5 etkinliği ve "Başka yöntem dene" alternatifi."""
    picked = gen.mock_gen(exclude_method_id)
    if picked is None:
        raise _no_eligible()
    method_id, spec = picked
    goal = "g_concepts"
    hist = [h for h in history if h.goal_id == goal]
    if exclude_method_id:
        reason = "R_ALTERNATIVE"
    elif not hist or hist[0].outcome == "unclear":
        reason = "R_FIRST_TRY"
    else:
        reason = "R_PREV_" + hist[0].outcome.upper()
    materials = [m for m in mids if m in gen.GEN_MOCK_MATERIALS] or list(gen.GEN_MOCK_MATERIALS)
    g = gen.Generated(goal_id=goal, approach=spec["approach"], title=spec["title"], steps=list(spec["steps"]),
                      materials=materials, duration_min=5, reason_code=reason, based_on_note=False,
                      method_id=method_id, method_version=0, source="mock")
    return _generated_row(g, "G_NOT_SUGGESTED", states)


def _live_row(request, conn, cat: Catalog, sess, answers, mids, mats, states, week, history, only_goal,
              exclude_approach, exclude_method_id) -> dict:
    """v5: Spark etkinliği yazar → denetim → bir yeniden deneme → fallback kalıbı → eski kalıp yolu."""
    ctx = gen.GenContext(
        mids=list(mids), mats=mats, goal_states=states, week_counts=week, history=history,
        profile_codes=prof.coded_profile(answers), age_band=(answers or {}).get(prof.AGE_QUESTION),
        teacher_notes=_teacher_notes(conn, sess.student_id), exclude_approach=exclude_approach,
        exclude_method_id=exclude_method_id, only_goal=only_goal,
        recent_plan_approaches=_recent_plan_approaches(conn, cat, sess.student_id),
    )
    goals = gen.eligible_goals(cat, ctx)
    if not goals:
        raise _no_eligible()
    result = gen.generate_live(request.app.state.model_client, cat, ctx, _rid(request))
    if result is None:
        result = gen.fallback_template(cat, ctx, goals)
    if result is not None:
        return _generated_row(result, gen.goal_reason_code(goals, result.goal_id, ctx, result.based_on_note), states)
    row = _template_row(cat, mids, mats, states, week, history, exclude_method_id, "fallback")
    if row is None:
        raise _no_eligible()
    return row


# --- Sonuç girişi -----------------------------------------------------------

def _same_content(existing, input_kind: str, outcome: str | None, note: str | None) -> bool:
    if existing["input"] != input_kind:
        return False
    if input_kind == "button":
        return existing["outcome"] == outcome
    return existing["note"] == note


@router.post("/parent/attempts", status_code=201, dependencies=[Depends(require_consent)])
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
        ex = conn.execute(f"{ATTEMPTS} WHERE a.plan_id = ?", (plan["id"],)).fetchone()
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
    r = conn.execute(f"{ATTEMPTS} WHERE a.id = ?", (aid,)).fetchone()
    return _attempt_public(cat, r)


def _analyze_note(conn, request: Request, cat: Catalog, plan, sess: Session, note: str):
    answers, _ = _answers(conn, sess.parent_id, sess.student_id)
    label = conn.execute("SELECT label FROM students WHERE id = ?", (sess.student_id,)).fetchone()["label"]
    recent = conn.execute(
        "SELECT outcome, observations FROM attempts WHERE student_id = ? AND goal_id = ? "
        "ORDER BY created_at DESC, rowid DESC LIMIT 3",
        (sess.student_id, plan["goal_id"]),
    ).fetchall()
    context = {
        "goal": cat.goals_by_id[plan["goal_id"]]["title"],
        "method": method_title(cat, plan["method_id"], plan["title"]),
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
    t = conn.execute(
        "SELECT t.name, COALESCE(c.name, t.center_name) AS center_name FROM teachers t "
        "LEFT JOIN centers c ON c.id = t.center_id WHERE t.id = ?",
        (sess.teacher_id,),
    ).fetchone()
    studs = conn.execute("SELECT id FROM students WHERE teacher_id = ? ORDER BY id", (sess.teacher_id,)).fetchall()
    students = [student_public(conn, cat, s["id"]) for s in studs]
    ids = [s["id"] for s in studs]
    marks = ",".join("?" * len(ids)) or "NULL"
    attempts = conn.execute(
        f"{ATTEMPTS} WHERE a.student_id IN ({marks}) ORDER BY a.created_at DESC, a.rowid DESC LIMIT 200", ids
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


@router.post("/teacher/notes", status_code=201, dependencies=[Depends(require_consent)])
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
