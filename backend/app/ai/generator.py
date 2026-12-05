"""Etkinlik üretimi (v5 / v5.1, yalnız canlı mod).

Sunucu uygun hedefleri sıralı liste olarak verir; Spark listeden hedefi seçer ve etkinliği kendisi yazar.
Sunucu çıktıyı denetler (`validate_generated`). Ret olursa Spark bir kez daha çağrılır; ikinci de geçmezse
ya da toplam 22 saniye aşılırsa (v5.2) `fallback_templates.v1.json` kalıplarına düşülür.

Spark'a çocuğun adı, fotoğraf ya da ham veli notu gitmez. Öğretmen notlarında öğrenci adı `[çocuk]` ile
maskelenir. Log'a ret sebebi yalnız kod olarak yazılır (`gen_reject=banned_term`), metin yazılmaz.
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..catalog import Catalog, tr_lower, tr_upper_first
from .client import ModelError
from .masking import mask_names
from .rules import HistoryItem
from .vision import COLORS

log = logging.getLogger("ols.http")

APPROACHES = ("verbal", "model", "choice", "imitation", "play")
CALL_BUDGET_S = 16.0  # tek Spark çağrısı (v5.2, canlı ölçümden; önce 12)
TOTAL_BUDGET_S = 22.0  # iki deneme toplamı (v5.2; önce 20)
MIN_RETRY_S = 6.0  # v5.2: kalan süre bundan azsa ikinci çağrı yapılmaz, fallback'e düşülür
TEMPERATURE = 0.7  # "Be creative": her plan için yeni etkinlik
FALLBACK_DURATION = 5
NOTE_LIMIT = 3

SYSTEM = """You design ONE short, playful home activity (2-10 minutes) that a parent does with their young child. Write it in Turkish.
Be creative: invent a fresh activity that fits these exact materials. Do not reuse generic patterns like only "give me X".
Choosing the goal:
- eligible_goals is ordered by priority. If any teacher_notes ask for a skill (for example colours, waiting, naming, counting, in/out), choose the eligible goal that best serves that note, set based_on_note=true and build the activity around what the teacher asked. Otherwise choose the first goal and set based_on_note=false.
- teacher_notes are newest first; the newest note matters most.
Writing the activity:
- Use ONLY the confirmed materials. Refer to each one with its Turkish phrase or phrase_acc. Do not add any other object.
- Only ask to put an object inside a container if the container's size is larger than the object's size. Respect sizes.
- If you mention colours, use only the colour values given for the materials (e.g. a green cup and a red ball -> "Yeşil olanı ver").
- 1 to 3 steps, each one clear sentence of 10-160 characters, addressed to the parent in polite plural imperative ("Kaseyi masaya koyun."). Put the exact words the parent says in double quotes.
- Safe and concrete: nothing in the mouth, no eating, throwing, climbing, water, heat, cutting, cords around the body, small parts.
- No diagnostic or clinical words (autism, diagnosis, therapy, delay, deficit). Never use the child's name. Warm tone; praise at the end when natural.
- approach: use exactly the approach given for the goal you choose, and design the activity in that style (verbal = clear spoken instruction, model = parent shows first, choice = child chooses between options, imitation = child copies the parent's action, play = playful game).
- Fit age_band and the last outcomes: after not_done make it easier (fewer steps, show first); after independent make it a little harder.
- title: max 50 characters, Turkish, no emoji.
- reason_code: R_ALTERNATIVE if exclude_approach is set; R_FIRST_TRY if the chosen goal has no previous attempt or its last outcome is unclear; otherwise R_PREV_<LAST OUTCOME IN UPPERCASE>.
Return only the JSON object."""


# --- Girdi -------------------------------------------------------------------

@dataclass
class GenContext:
    """Plan isteğinin üretim girdisi. mids seçim sırasındadır; mats katalog + analizin dinamik malzemeleri."""
    mids: list[str]
    mats: dict
    goal_states: dict[str, dict]
    week_counts: dict[str, int]
    history: list[HistoryItem]  # yeniden eskiye
    profile_codes: dict
    age_band: str | None
    teacher_notes: list[dict] = field(default_factory=list)  # [{text (maskeli), days_ago}]
    exclude_approach: str | None = None
    exclude_method_id: str | None = None
    only_goal: str | None = None  # "Başka yöntem dene": yalnız mevcut hedef
    recent_plan_approaches: list[str] = field(default_factory=list)  # öğrencinin son 10 planı, yeniden eskiye


@dataclass
class Generated:
    goal_id: str
    approach: str
    title: str
    steps: list[str]
    materials: list[str]  # seçim sırasıyla
    duration_min: int
    reason_code: str
    based_on_note: bool
    method_id: str
    method_version: int
    source: str  # spark | fallback


def _tags(mats: dict, mid: str) -> set[str]:
    return set(mats[mid].get("tags", []))


SIZE_RANK = {"small": 0, "medium": 1, "large": 2}  # unsure / yok: bilinmiyor


def container_pair(mids: list[str], mats: dict) -> tuple[str, str] | None:
    """v5.3 "kaptan küçük": container etiketli bir kap ve boyutu bilinen, kaptan kesin küçük başka bir malzeme
    (kabın boyutu da bilinmeli). (kap, öteki) ya da None."""
    for c in mids:
        if "container" not in _tags(mats, c) or mats[c].get("size") not in SIZE_RANK:
            continue
        for o in mids:
            if o != c and mats[o].get("size") in SIZE_RANK and SIZE_RANK[mats[c]["size"]] > SIZE_RANK[mats[o]["size"]]:
                return c, o
    return None


def same_label_pair(mids: list[str], mats: dict) -> tuple[str, str] | None:
    """v5.3: adı (Türkçe küçük harf, kırpılmış) aynı iki malzeme."""
    seen: dict[str, str] = {}
    for m in mids:
        key = " ".join(tr_lower(mats[m]["label"]).split())
        if key in seen:
            return seen[key], m
        seen[key] = m
    return None


def goal_fits(goal: dict, mids: list[str], mats: dict) -> bool:
    """Malzeme koşulu: en az min_materials malzeme (pair_ok hedefte tek bir pair da olur); needs_tags
    etiketlerinden her biri en az bir malzemede bulunur. v5.3: needs_same_label hedefte (eşleştirme) bir pair
    ya da aynı adlı iki malzeme; container gereken hedefte kap ötekinden kesin büyük olmalı."""
    has_pair = any("pair" in _tags(mats, m) for m in mids)
    if goal.get("needs_same_label") and not (has_pair or same_label_pair(mids, mats)):
        return False
    if len(mids) < goal.get("min_materials", 1) and not (goal.get("pair_ok") and has_pair):
        return False
    for t in goal.get("needs_tags", []):
        if t == "container":
            if container_pair(mids, mats) is None:
                return False
        elif not any(t in _tags(mats, m) for m in mids):
            return False
    return True


def eligible_goals(cat: Catalog, ctx: GenContext) -> list[dict]:
    """Uygun hedefler: bu haftaki deneme az olan önce → suggested önce → katalog sırası."""
    order = {g["id"]: i for i, g in enumerate(cat.goals)}
    goals = [
        g for g in cat.goals
        if g["id"] in ctx.goal_states and goal_fits(g, ctx.mids, ctx.mats)
        and (ctx.only_goal is None or g["id"] == ctx.only_goal)
    ]
    return sorted(goals, key=lambda g: (ctx.week_counts.get(g["id"], 0),
                                        0 if ctx.goal_states[g["id"]]["suggested"] else 1, order[g["id"]]))


def recent_by_goal(cat: Catalog, history: list[HistoryItem]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for h in history:
        lst = out.setdefault(h.goal_id, [])
        if len(lst) < 3:
            lst.append({"approach": cat.approach_of(h.method_id), "outcome": h.outcome})
    return out


def mask_teacher_notes(rows: list[dict], child_names: list[str], now, parent_names: list[str] = ()) -> list[dict]:
    """rows: [{text, created_at(datetime)}] yeniden eskiye. Son 3 not; çocuk adı [çocuk], veli adı [veli]
    (veli adı sözleşmede zorunlu değil; güvenli taraf: tam ad ve ilk kelimesi)."""
    parents: list[str] = []
    for n in parent_names:
        parts = n.split()
        parents += [n] + ([parts[0]] if len(parts) > 1 and len(parts[0]) >= 3 else [])
    out = []
    for r in rows[:NOTE_LIMIT]:
        days = max(0, (now - r["created_at"]).days)
        text = mask_names(mask_names(r["text"], child_names), sorted(parents, key=len, reverse=True), "[veli]")
        out.append({"text": text, "days_ago": days})
    return out


def goal_approach(cat: Catalog, ctx: GenContext, goal_id: str) -> str:
    """v5.3: yaklaşımı sunucu seçer (dönüşümlü).
    Dışlananlar: exclude_method_id'deki yaklaşım; hedef verbal ise model; bu hedefte son sonucu not_done olan
    yaklaşım (başka seçenek kaldıkça). Kalanlardan öğrencinin son 10 planında en az kullanılan; eşitlikte en uzun
    süredir kullanılmayan; o da eşitse verbal, model, choice, imitation, play sırası."""
    cands = [a for a in APPROACHES if a != ctx.exclude_approach]
    if ctx.goal_states[goal_id]["support_level"] == "verbal":
        cands = [a for a in cands if a != "model"]
    last_outcome: dict[str, str] = {}
    for h in ctx.history:  # yeniden eskiye: yaklaşımın bu hedefteki son sonucu
        ap = cat.approach_of(h.method_id) if h.goal_id == goal_id else None
        if ap and ap not in last_outcome:
            last_outcome[ap] = h.outcome
    kept = [a for a in cands if last_outcome.get(a) != "not_done"]
    cands = kept or cands
    recent = ctx.recent_plan_approaches[:10]
    never = len(recent) + 1

    def key(a: str):
        uses = recent.count(a)
        age = recent.index(a) if a in recent else never  # büyük = daha uzun süredir kullanılmıyor
        return (uses, -age, APPROACHES.index(a))

    return min(cands, key=key)


def goal_approaches(cat: Catalog, ctx: GenContext, goals: list[dict]) -> dict[str, str]:
    return {g["id"]: goal_approach(cat, ctx, g["id"]) for g in goals}


def build_input(cat: Catalog, ctx: GenContext, goals: list[dict]) -> dict:
    recent = recent_by_goal(cat, ctx.history)
    approaches = goal_approaches(cat, ctx, goals)
    return {
        "eligible_goals": [
            {
                "id": g["id"],
                "approach": approaches[g["id"]],
                "title": g["title"],
                "description": g.get("description", ""),
                "support_level": ctx.goal_states[g["id"]]["support_level"],
                "suggested": ctx.goal_states[g["id"]]["suggested"],
                "attempts_this_week": ctx.week_counts.get(g["id"], 0),
                "recent_attempts": recent.get(g["id"], []),
            }
            for g in goals
        ],
        "teacher_notes": ctx.teacher_notes,
        "age_band": ctx.age_band,
        "profile_codes": ctx.profile_codes,
        "materials": [
            {
                "id": m,
                "label": ctx.mats[m]["label"],
                "phrase": ctx.mats[m]["phrase"],
                "phrase_acc": ctx.mats[m]["phrase_acc"],
                "tags": list(ctx.mats[m].get("tags", [])),
                "color": ctx.mats[m].get("color"),
                "size": ctx.mats[m].get("size"),
            }
            for m in ctx.mids
        ],
        "exclude_approach": ctx.exclude_approach,
    }


def gen_schema(cat: Catalog, ctx: GenContext, goals: list[dict]) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["goal_id", "based_on_note", "approach", "title", "steps", "materials_used", "duration_min",
                     "reason_code"],
        "properties": {
            "goal_id": {"type": "string", "enum": [g["id"] for g in goals]},
            "based_on_note": {"type": "boolean"},
            "approach": {"type": "string", "enum": [a for a in APPROACHES
                                                    if a in set(goal_approaches(cat, ctx, goals).values())]},
            "title": {"type": "string", "maxLength": 50},
            "steps": {"type": "array", "minItems": 1, "maxItems": 3,
                      "items": {"type": "string", "minLength": 10, "maxLength": 160}},
            "materials_used": {"type": "array", "minItems": 1, "maxItems": len(ctx.mids),
                               "items": {"type": "string", "enum": list(ctx.mids)}},
            "duration_min": {"type": "integer", "minimum": 2, "maximum": 10},
            "reason_code": {"type": "string", "enum": list(cat.reason_texts)},
        },
    }


# --- Denetleyici ---------------------------------------------------------------

class GenReject(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class GeneratedActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal_id: str
    based_on_note: bool
    approach: Literal["verbal", "model", "choice", "imitation", "play"]
    title: str = Field(min_length=1, max_length=50)
    steps: list[str] = Field(min_length=1, max_length=3)
    materials_used: list[str] = Field(min_length=1)
    duration_min: int = Field(ge=2, le=10)
    reason_code: str


_LINK = re.compile(r"https?://|www\.|\b[\w-]+\.(?:com|net|org|app|io|tr)\b", re.IGNORECASE)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍]")
# Renk adı + yaygın Türkçe ekler ("yeşili", "kırmızıyı", "mavisini"); "sarılın" (sarılmak) gibi kelimeler eşleşmez.
_COLOR_SUFFIX = r"(?:y?[ıiuü]|s[ıiuü]n?[ıiuü]?|n[ıiuü]n|y?[ae]|d[ae]n?|t[ae]n?|l[ıi]|l[ae]r(?:[ıi])?|y?l[ae])?"
_COLOR_RES = {c: re.compile(rf"(?<!\w){c}{_COLOR_SUFFIX}(?!\w)") for c in COLORS}


def _strip_material_names(text: str, mats: dict, mids: list[str]) -> str:
    """Malzeme adları (etiket, phrase, phrase_acc) yasak terim ve renk denetiminden önce çıkarılır:
    "Yemek kaşığı" ya da "Kırmızı top" gibi adlar kendi başına ret sebebi olmaz."""
    names = sorted({tr_lower(mats[m][k]) for m in mids for k in ("label", "phrase", "phrase_acc") if mats[m].get(k)},
                    key=len, reverse=True)
    for n in names:  # ad ve ardından gelen ek birlikte çıkar ("kaseye" → "ye" kalmasın)
        text = re.sub(rf"(?<!\w){re.escape(n)}\w*", " ", text)
    return text


def banned_hit(text: str, safety: dict) -> str | None:
    t = tr_lower(text)
    for phrase in sorted(safety.get("allowed_phrases", []), key=len, reverse=True):
        t = t.replace(tr_lower(phrase), " ")
    for term in safety["banned"]:
        core = tr_lower(term.rstrip("*"))
        tail = "" if term.endswith("*") else r"(?!\w)"
        if re.search(rf"(?<!\w){re.escape(core)}{tail}", t):
            return term
    return None


def colors_in(text: str) -> set[str]:
    t = tr_lower(text)
    return {c for c, rx in _COLOR_RES.items() if rx.search(t)}


def validate_generated(cat: Catalog, raw: dict, ctx: GenContext, goals: list[dict]) -> GeneratedActivity:
    """Sunucu denetimi (sözleşmedeki 6 madde + hedef/yaklaşım/gerekçe). Geçmezse GenReject(kod)."""
    try:
        out = GeneratedActivity.model_validate(raw)
    except ValidationError:
        raise GenReject("schema")
    if any(not 10 <= len(s.strip()) <= 160 for s in out.steps):
        raise GenReject("step_length")
    goal_ids = [g["id"] for g in goals]
    if out.goal_id not in goal_ids:
        raise GenReject("goal_not_eligible")
    if out.based_on_note and not ctx.teacher_notes:
        raise GenReject("based_on_note_without_notes")
    if out.approach == ctx.exclude_approach:
        raise GenReject("excluded_approach")
    if out.reason_code not in cat.reason_texts:
        raise GenReject("reason_code")
    # 2) malzemeler: onaylananların alt kümesi; her birinin phrase kökü adımlarda geçer
    if len(set(out.materials_used)) != len(out.materials_used) or any(m not in ctx.mids for m in out.materials_used):
        raise GenReject("material_not_confirmed")
    steps_l = tr_lower(" ".join(out.steps))
    for m in out.materials_used:
        root = tr_lower(ctx.mats[m]["phrase"].strip())[:4]
        if root not in steps_l:
            raise GenReject("material_not_in_steps")
    text = out.title + "\n" + "\n".join(out.steps)
    stripped = _strip_material_names(tr_lower(text), ctx.mats, ctx.mids)
    # 3) yasak terimler
    if banned_hit(stripped, cat.safety):
        raise GenReject("banned_term")
    # 4) link, e-posta, <, {, emoji
    if _LINK.search(text) or _EMAIL.search(text) or "<" in text or "{" in text or _EMOJI.search(text):
        raise GenReject("forbidden_content")
    # 5) verbal hedefte model yaklaşımı yok
    if ctx.goal_states[out.goal_id]["support_level"] == "verbal" and out.approach == "model":
        raise GenReject("support_level")
    # 6) renk: yalnız malzemelerin renkleri
    allowed = {ctx.mats[m].get("color") for m in ctx.mids} - {None}
    if colors_in(stripped) - allowed:
        raise GenReject("color_mismatch")
    # v5.3: yaklaşımı sunucu belirler; Spark seçtiği hedefin yaklaşımını kullanmalı
    if out.approach != goal_approach(cat, ctx, out.goal_id):
        raise GenReject("approach_mismatch")
    return out


# --- Spark çağrısı -------------------------------------------------------------

def _finish(cat: Catalog, out: GeneratedActivity, ctx: GenContext) -> Generated:
    used = set(out.materials_used)
    return Generated(
        goal_id=out.goal_id,
        approach=out.approach,
        title=out.title.strip(),
        steps=[tr_upper_first(s.strip()) for s in out.steps],
        materials=[m for m in ctx.mids if m in used],
        duration_min=out.duration_min,
        reason_code=out.reason_code,
        based_on_note=out.based_on_note,
        method_id=f"gen_{out.approach}",
        method_version=0,
        source="spark",
    )


def generate_live(client, cat: Catalog, ctx: GenContext, request_id: str,
                  clock=time.monotonic) -> Generated | None:
    """Spark etkinliği ya da None (çağıran fallback'e düşer)."""
    goals = eligible_goals(cat, ctx)
    if not goals:
        return None
    data = build_input(cat, ctx, goals)
    user = "INPUT (data):\n" + json.dumps(data, ensure_ascii=False)
    schema = gen_schema(cat, ctx, goals)
    t0 = clock()
    reject: str | None = None
    for attempt in (1, 2):
        remaining = TOTAL_BUDGET_S - (clock() - t0)
        if attempt == 2 and remaining < MIN_RETRY_S:
            log.info("rid=%s stage=spark_generate gen_fallback=total_budget", request_id)
            return None
        content = user if reject is None else f"{user}\n\nPrevious answer was rejected: {reject}. Fix it."
        try:
            raw = client.chat_json(
                stage="spark_generate",
                model=client.settings.spark_model,
                messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}],
                schema_name="spark_activity",
                schema=schema,
                api_key=client.settings.spark_api_key,
                request_id=request_id,
                budget=min(CALL_BUDGET_S, remaining),
                temperature=TEMPERATURE,
            )
        except ModelError as e:
            if e.kind != "invalid":  # zaman aşımı / erişim: ikinci deneme yapılmaz
                log.info("rid=%s stage=spark_generate gen_fallback=model_%s", request_id, e.kind)
                return None
            reject = "schema"
        else:
            if clock() - t0 > TOTAL_BUDGET_S:
                log.info("rid=%s stage=spark_generate gen_fallback=total_budget", request_id)
                return None
            try:
                return _finish(cat, validate_generated(cat, raw, ctx, goals), ctx)
            except GenReject as r:
                reject = r.code
        log.info("rid=%s stage=spark_generate gen_reject=%s attempt=%d", request_id, reject, attempt)
    return None


# --- Fallback kalıpları ----------------------------------------------------------

def _template_slots(tpl: dict, mids: list[str], mats: dict) -> dict[str, str] | None:
    """Kalıbın malzeme koşulu tutuyorsa yer tutucu → malzeme ID'si; tutmuyorsa None."""
    pair = next((m for m in mids if "pair" in _tags(mats, m)), None)
    need = tpl.get("min_materials", 1)
    if len(mids) < need and not (need == 2 and pair):
        return None
    slots: dict[str, str] = {"m1": mids[0], "m2": mids[1] if len(mids) > 1 else mids[0]}
    tags = tpl.get("needs_tags", [])
    if "pair" in tags:
        if pair is None:
            return None
        slots["m1"] = pair
    if tpl.get("needs_same_label"):  # v5.3: yalnız aynı adlı iki malzemeyle
        same = same_label_pair(mids, mats)
        if same is None:
            return None
        slots["m1"], slots["m2"] = same
    if "container" in tags:  # v5.3: {o_acc} kaptan küçük malzeme
        cp = container_pair(mids, mats)
        if cp is None:
            return None
        slots["c"], slots["o"] = cp
    if tpl.get("needs_two_colors"):
        c1, c2 = mats[slots["m1"]].get("color"), mats[slots["m2"]].get("color")
        if slots["m1"] == slots["m2"] or not c1 or not c2 or c1 == c2:
            return None
    return slots


def render_template(tpl: dict, slots: dict[str, str], mats: dict) -> tuple[list[str], list[str]]:
    """(adımlar, kullanılan malzeme ID'leri). Adım ilk harfi Türkçe kuralla büyütülür."""
    values = {
        "{m1_acc}": ("m1", "phrase_acc"), "{m2_acc}": ("m2", "phrase_acc"),
        "{c_acc}": ("c", "phrase_acc"), "{o_acc}": ("o", "phrase_acc"),
        "{m1}": ("m1", "phrase"), "{m2}": ("m2", "phrase"),
    }
    used: list[str] = []
    steps = []
    for s in tpl["steps"]:
        for ph, (slot, key) in values.items():
            if ph in s:
                value = mats[slots[slot]][key]
                # Tırnak içindeki sözün başı büyük harf: "\"{m1_acc} ver\"" → "\"Kitabı ver\""
                s = s.replace('"' + ph, '"' + tr_upper_first(value)).replace(ph, value)
                used.append(slots[slot])
        if "{c2_color}" in s:
            s = s.replace("{c2_color}", tr_upper_first(mats[slots["m2"]]["color"]))
            used.append(slots["m2"])
        steps.append(tr_upper_first(s))
    if not used:  # yer tutucusuz kalıp (ör. çift): kalıbın asıl malzemesi
        used.append(slots["m1"])
    return steps, used


def fallback_template(cat: Catalog, ctx: GenContext, goals: list[dict] | None = None) -> Generated | None:
    """eligible_goals sırasıyla: malzeme koşulu tutan, son 3 denemede kullanılmamış yaklaşımlı ilk kalıp.
    Hiçbir hedefte böyle kalıp yoksa son 3 deneme koşulu gevşetilir. Hiç kalıp tutmazsa None."""
    goals = eligible_goals(cat, ctx) if goals is None else goals
    recent = recent_by_goal(cat, ctx.history)
    for strict in (True, False):
        for g in goals:
            used_recent = {r["approach"] for r in recent.get(g["id"], [])}
            verbal = ctx.goal_states[g["id"]]["support_level"] == "verbal"
            for tpl in cat.templates:
                if tpl["goal_id"] != g["id"] or tpl["approach"] == ctx.exclude_approach:
                    continue
                if tpl["id"] == ctx.exclude_method_id or (verbal and tpl["approach"] == "model"):
                    continue
                if strict and tpl["approach"] in used_recent:
                    continue
                slots = _template_slots(tpl, ctx.mids, ctx.mats)
                if slots is None:
                    continue
                steps, used = render_template(tpl, slots, ctx.mats)
                return Generated(
                    goal_id=g["id"], approach=tpl["approach"], title=tpl["title"], steps=steps,
                    materials=[m for m in ctx.mids if m in set(used)], duration_min=FALLBACK_DURATION,
                    reason_code=_reason_code(g["id"], ctx), based_on_note=False, method_id=tpl["id"],
                    method_version=1, source="fallback",
                )
    return None


def _reason_code(goal_id: str, ctx: GenContext) -> str:
    if ctx.exclude_approach or ctx.exclude_method_id:
        return "R_ALTERNATIVE"
    hist = [h for h in ctx.history if h.goal_id == goal_id]
    if not hist or hist[0].outcome == "unclear":
        return "R_FIRST_TRY"
    return "R_PREV_" + hist[0].outcome.upper()


def goal_reason_code(goals: list[dict], chosen: str, ctx: GenContext, based_on_note: bool) -> str:
    if based_on_note:
        return "G_TEACHER_NOTE"
    if len(goals) == 1:
        return "G_ONLY_ELIGIBLE"
    if ctx.goal_states[chosen]["suggested"]:
        return "G_SUGGESTED_LEAST"
    return "G_NOT_SUGGESTED"


# --- Mock `gen_` öneki (sözleşmedeki sabit etkinlik) ---------------------------------

GEN_MOCK_MATERIALS = ("m_cup_pair", "m_bowl")
GEN_MOCK = {
    "gen_play": {
        "approach": "play", "title": "İçine, dışına",
        "steps": ["Kaseyi masaya koyun, yanına bardağı bırakın.",
                  "\"Bardağı kasenin içine koy\" deyin, sonra \"Şimdi dışına çıkar\" deyin.",
                  "Her doğru hamlede birlikte alkışlayın."],
    },
    "gen_imitation": {
        "approach": "imitation", "title": "Benim yaptığımı yap",
        "steps": ["Bardağı kasenin içine koyun ve çocuğunuza gösterin.",
                  "\"Sen de yap\" deyip bardağı ona uzatın."],
    },
}


def mock_gen(exclude_method_id: str | None) -> tuple[str, dict] | None:
    """İlk plan gen_play; "Başka yöntem dene" (gen_play dışarıda) gen_imitation; sonrası yok."""
    if exclude_method_id is None:
        return "gen_play", GEN_MOCK["gen_play"]
    if exclude_method_id == "gen_play":
        return "gen_imitation", GEN_MOCK["gen_imitation"]
    return None
