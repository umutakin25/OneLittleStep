"""Ön tanıma: doğrulama, şablon özetleri ve hedef türetme. Model kullanılmaz."""
from __future__ import annotations

from .catalog import Catalog
from .errors import validation

AGE_QUESTION = "q_age_band"


def validate_answers(cat: Catalog, answers: list[dict]) -> dict[str, str]:
    result: dict[str, str] = {}
    for a in answers:
        qid, value = a["question_id"], a["value"]
        q = cat.questions_by_id.get(qid)
        if q is None:
            raise validation(f"Bilinmeyen soru: {qid}")
        if qid in result:
            raise validation(f"Soru birden fazla kez cevaplandı: {qid}")
        if value not in {o["value"] for o in q["options"]}:
            raise validation(f"Geçersiz cevap: {qid}")
        result[qid] = value
    unanswered = [q["id"] for q in cat.questions if q["id"] not in result]
    if unanswered:
        raise validation("Tüm sorular cevaplanmalı. Cevaplanmayan: " + ", ".join(unanswered))
    return result


def summary_lines(cat: Catalog, answers: dict[str, str]) -> list[str]:
    lines = []
    for q in cat.questions:
        value = answers.get(q["id"])
        if not value or value == "unknown":
            continue
        line = q.get("summary", {}).get(value)
        if line:
            lines.append(line)
    return lines


def build_profile(cat: Catalog, answers: dict[str, str] | None, completed_at: str | None) -> dict | None:
    if answers is None:
        return None
    return {
        "age_band": answers.get(AGE_QUESTION),
        "answers": dict(answers),
        "summary": summary_lines(cat, answers),
        "completed_at": completed_at,
    }


def goal_states(cat: Catalog, answers: dict[str, str] | None) -> dict[str, dict]:
    """Her hedef için {suggested, support_level}. Katalogdaki goals[].question_id eşleşmesiyle."""
    answers = answers or {}
    out = {}
    for g in cat.goals:
        # v5: question_id'si olmayan hedefler: suggested false, modeling_allowed
        a = answers.get(g["question_id"]) if g.get("question_id") else None
        out[g["id"]] = {
            "suggested": a in ("sometimes", "not_yet"),
            "support_level": "verbal" if a == "yes" else "modeling_allowed",
        }
    return out


def goals_public(cat: Catalog, answers: dict[str, str] | None) -> list[dict]:
    states = goal_states(cat, answers)
    # Ana sayfada yalnız ön tanımaya bağlı hedefler (bilgi amaçlı); v5'teki diğer 8 hedef burada listelenmez.
    goals = [
        {"id": g["id"], "title": g["title"], **states[g["id"]]}
        for g in cat.goals if g.get("question_id")
    ]
    # Önerilenler önce, sonra katalog sırası (sort kararlıdır).
    return sorted(goals, key=lambda g: not g["suggested"])


def coded_profile(answers: dict[str, str] | None) -> dict[str, str]:
    """Modele giden profil: yalnız kodlanmış cevaplar. İsim/kimlik yok."""
    return dict(answers or {})
