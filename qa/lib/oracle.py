"""Sözleşme v3'ten türetilmiş bağımsız kâhin (oracle).

Uygulama kodunu kullanmaz. Yalnız `backend/content/*.json` kataloğunu ve
görev dosyasındaki kuralları okur: uygunluk, deterministik seçim kuralı,
gerekçe kodları, fallback adım metinleri, Türkçe küçük harf ve mock not kuralları.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTENT_DIR = REPO_ROOT / "backend" / "content"

OUTCOMES = ("independent", "assisted", "not_done", "unclear")
BUTTON_OUTCOMES = ("independent", "assisted", "not_done")
FORBIDDEN_WORDS = ("eksik", "gecikme", "iyileştirme")


@lru_cache(maxsize=None)
def load(name: str) -> dict:
    return json.loads((CONTENT_DIR / name).read_text(encoding="utf-8"))


def materials() -> Dict[str, dict]:
    return {m["id"]: m for m in load("materials.v1.json")["materials"]}


def hazards() -> Dict[str, dict]:
    return {h["id"]: h for h in load("hazards.v1.json")["hazards"]}


def methods_catalog() -> dict:
    return load("methods.v1.json")


def methods() -> Dict[str, dict]:
    return {m["id"]: m for m in methods_catalog()["methods"]}


def goals() -> List[dict]:
    return list(methods_catalog()["goals"])


def goal_by_id(goal_id: str) -> dict:
    return next(g for g in goals() if g["id"] == goal_id)


def onboarding() -> dict:
    return load("onboarding.v1.json")


def tr_lower(text: str) -> str:
    """Sözleşme: önce İ→i, I→ı, sonra küçült."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def tr_capitalize_first(text: str) -> str:
    """Sözleşme v3.1: cümledeki ilk harf büyütülür, baştaki tırnak gibi işaretler atlanır ('"bardağı…"' → '"Bardağı…"')."""
    idx = next((i for i, ch in enumerate(text) if ch.isalpha()), None)
    if idx is None:
        return text
    first = text[idx]
    up = {"i": "İ", "ı": "I"}.get(first, first.upper())
    return text[:idx] + up + text[idx + 1:]


# --------------------------------------------------------------------------- not
MOCK_NOTE_RULES = [
    (("yapamadı", "istemedi", "yapmadı", "denemedik"), "not_done", ["refused"]),
    (("gösterdim", "yardım", "ipucu"), "assisted", ["needed_modeling"]),
    (("kendi", "tek başına", "bağımsız"), "independent", ["enjoyed"]),
]
MOCK_SUMMARY = "Mock özet: veli notu kaydedildi."


def mock_note_expect(note: str):
    low = tr_lower(note)
    for words, outcome, obs in MOCK_NOTE_RULES:
        if any(w in low for w in words):
            return outcome, obs
    return "unclear", []


# --------------------------------------------------------------------------- profil
def answer_for_goal(answers: Dict[str, str], goal: dict) -> Optional[str]:
    return answers.get(goal["question_id"])


def expected_goal_flags(answers: Dict[str, str]) -> Dict[str, dict]:
    out = {}
    for g in goals():
        a = answer_for_goal(answers, g)
        out[g["id"]] = {
            "suggested": a in ("sometimes", "not_yet"),
            "support_level": "verbal" if a == "yes" else "modeling_allowed",
        }
    return out


def expected_summary(answers: Dict[str, str]) -> List[str]:
    lines = []
    for q in onboarding()["questions"]:
        v = answers.get(q["id"])
        if v is None or v == "unknown":
            continue
        tmpl = q.get("summary", {}).get(v)
        if tmpl:
            lines.append(tmpl)
    return lines


def all_summary_templates() -> set:
    s = set()
    for q in onboarding()["questions"]:
        s.update(q.get("summary", {}).values())
    return s


# --------------------------------------------------------------------------- uygunluk
def _slot_ok(slot: dict, mat: dict) -> bool:
    tags = set(mat.get("tags", []))
    if "ids_any" in slot and mat["id"] not in slot["ids_any"]:
        return False
    if "ids_none" in slot and mat["id"] in slot["ids_none"]:
        return False
    if "tags_all" in slot and not set(slot["tags_all"]) <= tags:
        return False
    if "tags_none" in slot and tags & set(slot["tags_none"]):
        return False
    return True


def fill_slots(method: dict, material_ids: Sequence[str]) -> Optional[List[str]]:
    """Slotları farklı malzemelerle doldur (geri izlemeli). Doldurulamazsa None."""
    mats = materials()
    slots = method["material_rule"]["slots"]
    chosen: List[str] = []

    def bt(i: int) -> bool:
        if i == len(slots):
            return True
        for mid in material_ids:
            if mid in chosen or mid not in mats:
                continue
            if _slot_ok(slots[i], mats[mid]):
                chosen.append(mid)
                if bt(i + 1):
                    return True
                chosen.pop()
        return False

    return list(chosen) if bt(0) else None


@dataclass
class Attempt:
    goal_id: str
    method_id: str
    outcome: str


@dataclass
class History:
    """Öğrencinin denemeleri, eskiden yeniye. `this_week` = bu haftaki denemeler."""

    attempts: List[Attempt] = field(default_factory=list)

    def week_count(self, goal_id: str) -> int:
        return sum(1 for a in self.attempts if a.goal_id == goal_id)

    def last3(self, goal_id: str) -> List[Attempt]:
        return [a for a in self.attempts if a.goal_id == goal_id][-3:]

    def last(self, goal_id: str) -> Optional[Attempt]:
        xs = [a for a in self.attempts if a.goal_id == goal_id]
        return xs[-1] if xs else None


def eligible_pairs(
    material_ids: Sequence[str],
    goal_flags: Dict[str, dict],
    exclude_method_id: Optional[str] = None,
) -> List[dict]:
    goal_ids = [g["id"] for g in goals()]
    meths = methods()
    only_goal = meths[exclude_method_id]["goal_id"] if exclude_method_id else None
    out = []
    for m in methods_catalog()["methods"]:
        if m["goal_id"] not in goal_ids:
            continue
        if only_goal and m["goal_id"] != only_goal:
            continue
        if exclude_method_id and m["id"] == exclude_method_id:
            continue
        if goal_flags[m["goal_id"]]["support_level"] not in m["support_levels"]:
            continue
        if fill_slots(m, material_ids) is None:
            continue
        out.append(m)
    return out


def select(
    material_ids: Sequence[str],
    goal_flags: Dict[str, dict],
    history: History,
    exclude_method_id: Optional[str] = None,
) -> Optional[dict]:
    """Deterministik seçim. Uygun çift yoksa None (→ 409 NO_ELIGIBLE_METHOD)."""
    pairs = eligible_pairs(material_ids, goal_flags, exclude_method_id)
    if not pairs:
        return None
    order = {g["id"]: i for i, g in enumerate(goals())}

    def key(m):
        gid = m["goal_id"]
        last3 = history.last3(gid)
        used = sum(1 for a in last3 if a.method_id == m["id"])
        last_m = [a for a in history.attempts if a.method_id == m["id"]]
        last_not_done = bool(last_m) and last_m[-1].outcome == "not_done"
        return (
            0 if goal_flags[gid]["suggested"] else 1,
            history.week_count(gid),
            order[gid],
            used,
            1 if last_not_done else 0,
            m["id"],
        )

    pairs.sort(key=key)
    chosen = pairs[0]
    gid = chosen["goal_id"]
    eligible_goals = {p["goal_id"] for p in pairs}
    if len(eligible_goals) == 1 and not exclude_method_id:
        goal_reason = "G_ONLY_ELIGIBLE"
    elif goal_flags[gid]["suggested"]:
        goal_reason = "G_SUGGESTED_LEAST"
    else:
        goal_reason = "G_NOT_SUGGESTED"
    last = history.last(gid)
    if exclude_method_id:
        reason = "R_ALTERNATIVE"
    elif last is None or last.outcome == "unclear":
        reason = "R_FIRST_TRY"
    else:
        reason = "R_PREV_" + last.outcome.upper()
    slots = fill_slots(chosen, material_ids)
    return {
        "goal_id": gid,
        "method_id": chosen["id"],
        "goal_reason_code": goal_reason,
        "reason_code": reason,
        "slot_materials": slots,
        "steps": fallback_steps(chosen, slots),
    }


def fallback_steps(method: dict, slot_materials: Sequence[str]) -> List[str]:
    acts = methods_catalog()["actions"]
    mats = materials()
    steps = []
    for fa in method["fallback_actions"]:
        mat = mats[slot_materials[fa["slot"]]]
        text = acts[fa["action_id"]]["text"]
        text = text.replace("{material_acc}", mat["phrase_acc"]).replace("{material}", mat["phrase"])
        steps.append(tr_capitalize_first(text))
    return steps


def allowed_step_texts(method: dict, material_ids: Iterable[str]) -> set:
    """Bir yöntemin izinli eylemlerinden, verilen malzemelerle üretilebilecek bütün cümleler."""
    acts = methods_catalog()["actions"]
    mats = materials()
    out = set()
    for aid in method["allowed_actions"]:
        for mid in material_ids:
            mat = mats[mid]
            t = acts[aid]["text"].replace("{material_acc}", mat["phrase_acc"]).replace("{material}", mat["phrase"])
            out.add(tr_capitalize_first(t))
    return out


def goal_reason_text(code: str) -> str:
    return methods_catalog()["goal_reason_texts"][code]


def reason_text(code: str) -> str:
    return methods_catalog()["reason_texts"][code]


DEMO_FLAGS = {
    "g_instruction": {"suggested": True, "support_level": "modeling_allowed"},
    "g_matching": {"suggested": True, "support_level": "modeling_allowed"},
}

PREFIX_CANDIDATES = {
    "safe_": ["m_cup_pair", "m_book", "m_bowl"],
    "scissors_": ["m_cup_pair", "m_book", "m_bowl"],
    "pair_": ["m_cup_pair"],
}
