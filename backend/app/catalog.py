"""backend/content/ altındaki sürümlü katalog dosyalarını yükler."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .config import CONTENT_DIR


def tr_upper_first(text: str) -> str:
    """Cümlenin ilk harfini Türkçeye uygun büyütür (i → İ, ı → I)."""
    # Baştaki tırnak/işaretleri atla, ilk harfi büyüt: '"bardağı göster"' → '"Bardağı göster"'.
    idx = next((i for i, ch in enumerate(text) if ch.isalpha()), None)
    if idx is None:
        return text
    first = text[idx]
    if first == "i":
        up = "İ"
    elif first == "ı":
        up = "I"
    else:
        up = first.upper()
    return text[:idx] + up + text[idx + 1:]


def tr_lower(text: str) -> str:
    """Türkçeye uygun küçük harf: önce İ→i, I→ı, sonra lower()."""
    return text.replace("İ", "i").replace("I", "ı").lower()


@dataclass(frozen=True)
class Catalog:
    materials: dict[str, dict]
    material_order: list[str]
    hazards: dict[str, dict]
    goals: list[dict]
    goals_by_id: dict[str, dict]
    actions: dict[str, dict]
    reason_texts: dict[str, str]
    goal_reason_texts: dict[str, str]
    outcome_labels: dict[str, str]
    observation_codes: dict[str, str]
    methods: list[dict]
    methods_by_id: dict[str, dict]
    consent_text: str
    questions: list[dict]
    questions_by_id: dict[str, dict]
    # v5
    approach_labels: dict[str, str]
    templates: list[dict]
    templates_by_id: dict[str, dict]
    safety: dict
    kvkk: dict = field(default_factory=dict)  # content/kvkk.v1.json, olduğu gibi (GET /kvkk)

    def material_public(self, mid: str, mats: dict | None = None) -> dict:
        m = (mats or self.materials)[mid]
        return {"id": mid, "label": m["label"], "color": m.get("color")}

    def lookup(self, dynamic: dict | None = None, colors: dict | None = None, sizes: dict | None = None) -> dict:
        """Katalog + bir analizin dinamik (d_) malzemeleri; colors: aday rengi (Glimmer, v5.1);
        sizes: aday boyutu (Glimmer, v5.3; fotoğraftaki boyut katalogdakinin yerine geçer)."""
        if not dynamic and not colors and not sizes:
            return self.materials
        out = {**self.materials, **(dynamic or {})}
        for key, values in (("color", colors), ("size", sizes)):
            for mid, v in (values or {}).items():
                if mid in out and v:
                    out[mid] = {**out[mid], key: v}
        return out

    def goal_question_ids(self) -> list[str]:
        return [g["id"] for g in self.goals if g.get("question_id")]

    def approach_of(self, method_id: str) -> str | None:
        """Plan/deneme yönteminin yaklaşımı: gen_X → X, tpl_ → kalıp, meth_ → katalog."""
        if method_id.startswith("gen_"):
            ap = method_id[4:]
            return ap if ap in self.approach_labels else None
        src = self.templates_by_id.get(method_id) or self.methods_by_id.get(method_id)
        return src.get("approach") if src else None

    def hazard_public(self, hid: str) -> dict:
        return {"id": hid, "label": self.hazards[hid]["label"]}

    def render_action(self, action_id: str, material_id: str, mats: dict | None = None) -> str:
        m = (mats or self.materials)[material_id]
        text = self.actions[action_id]["text"]
        text = text.replace("{material_acc}", m["phrase_acc"]).replace("{material}", m["phrase"])
        return tr_upper_first(text)


def _read(name: str, base: Path) -> dict:
    with open(base / name, encoding="utf-8") as f:
        return json.load(f)


def load_catalog(base: Path = CONTENT_DIR) -> Catalog:
    mat = _read("materials.v1.json", base)
    haz = _read("hazards.v1.json", base)
    meth = _read("methods.v1.json", base)
    onb = _read("onboarding.v1.json", base)
    goals_v2 = _read("goals.v2.json", base)
    tpl = _read("fallback_templates.v1.json", base)
    safety = _read("safety_terms.v1.json", base)
    kvkk = _read("kvkk.v1.json", base)
    materials = {m["id"]: m for m in mat["materials"]}
    methods = meth["methods"]
    goals = goals_v2["goals"]  # v5: 10 hedef; eski ikisi aynı ID ve question_id ile
    templates = tpl["templates"]
    questions = onb["questions"]
    return Catalog(
        materials=materials,
        material_order=[m["id"] for m in mat["materials"]],
        hazards={h["id"]: h for h in haz["hazards"]},
        goals=goals,
        goals_by_id={g["id"]: g for g in goals},
        actions=meth["actions"],
        reason_texts=meth["reason_texts"],
        goal_reason_texts=meth["goal_reason_texts"],
        outcome_labels=meth["outcome_labels"],
        observation_codes=meth["observation_codes"],
        methods=methods,
        methods_by_id={m["id"]: m for m in methods},
        consent_text=onb["consent_text"],
        questions=questions,
        questions_by_id={q["id"]: q for q in questions},
        approach_labels=meth["approach_labels"],
        templates=templates,
        templates_by_id={t["id"]: t for t in templates},
        safety=safety,
        kvkk=kvkk,
    )


@lru_cache(maxsize=1)
def get_catalog() -> Catalog:
    return load_catalog()
