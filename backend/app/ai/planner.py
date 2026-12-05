"""Spark (plan): uygun hedef–yöntem çiftlerinden birini seçer.

Spark'a görsel, isim, öğrenci kimliği ya da ham not gitmez. Çıktı Pydantic ve sunucu
kurallarıyla doğrulanır; tutmazsa çağıran taraf deterministik `fallback` üretir.
"""
from __future__ import annotations

import json

from pydantic import BaseModel, ConfigDict, ValidationError

from ..catalog import Catalog
from .client import ModelError, OpenRouterClient
from .rules import Choice, HistoryItem, InvalidModelPlan, Pair, last3_by_goal, validate_model_choice


class SparkAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action_id: str
    material_id: str


class SparkPlanOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal_id: str
    method_id: str
    method_version: int
    actions: list[SparkAction]
    goal_reason_code: str
    reason_code: str


def plan_schema(cat: Catalog, pairs: list[Pair], material_ids: list[str]) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["goal_id", "method_id", "method_version", "actions", "goal_reason_code", "reason_code"],
        "properties": {
            "goal_id": {"type": "string", "enum": sorted({p.goal_id for p in pairs})},
            "method_id": {"type": "string", "enum": [p.method_id for p in pairs]},
            "method_version": {"type": "integer"},
            "actions": {
                "type": "array",
                "minItems": 1,
                "maxItems": 3,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["action_id", "material_id"],
                    "properties": {
                        "action_id": {"type": "string", "enum": sorted({a for p in pairs for a in p.method["allowed_actions"]})},
                        "material_id": {"type": "string", "enum": list(material_ids)},
                    },
                },
            },
            "goal_reason_code": {"type": "string", "enum": list(cat.goal_reason_texts)},
            "reason_code": {"type": "string", "enum": list(cat.reason_texts)},
        },
    }


SYSTEM = (
    "You choose the next short home activity for a child, from a server-provided list of eligible "
    "goal-method pairs. You never invent goals, methods or actions.\n"
    "Selection guidance: prefer goals marked suggested; among them prefer the goal with fewer attempts "
    "this week; within a goal prefer a method not used in the recent attempts, and avoid a method whose "
    "last outcome was not_done.\n"
    "Build 1-3 actions using only that method's allowed_actions and only the confirmed material IDs. "
    "Actions marked requires_support=modeling_allowed may be used only if the goal's support_level is "
    "modeling_allowed. Use the method's slot_materials for its actions.\n"
    "goal_reason_code: G_ONLY_ELIGIBLE if only one goal is eligible, G_SUGGESTED_LEAST if the chosen goal "
    "is suggested, otherwise G_NOT_SUGGESTED.\n"
    "reason_code: R_ALTERNATIVE if exclude_method_id is set; R_FIRST_TRY if the goal has no previous "
    "attempt or the last outcome is unclear; otherwise R_PREV_<LAST OUTCOME IN UPPERCASE>.\n"
    "Return only the JSON object."
)


def build_input(
    cat: Catalog,
    pairs: list[Pair],
    goal_states: dict,
    week_counts: dict,
    history: list[HistoryItem],
    material_ids: list[str],
    profile_codes: dict,
    exclude_method_id: str | None,
    mats: dict | None = None,
) -> dict:
    last3 = last3_by_goal(history)
    mats = mats or cat.materials
    return {
        "eligible_pairs": [
            {
                "goal_id": p.goal_id,
                "suggested": goal_states[p.goal_id]["suggested"],
                "support_level": goal_states[p.goal_id]["support_level"],
                "goal_attempts_this_week": week_counts.get(p.goal_id, 0),
                "method_id": p.method_id,
                "method_version": p.method["version"],
                "slot_materials": p.slot_materials,
                "allowed_actions": [
                    {"action_id": a, "requires_support": cat.actions[a].get("requires_support")}
                    for a in p.method["allowed_actions"]
                ],
            }
            for p in pairs
        ],
        "confirmed_material_ids": material_ids,
        # Dinamik malzemeler için de yalnız ID, etiket ve etiketler gider.
        "materials": [{"id": m, "label": mats[m]["label"], "tags": mats[m]["tags"]} for m in material_ids],
        "profile": profile_codes,
        "exclude_method_id": exclude_method_id,
        "recent_attempts_by_goal": {
            gid: [
                {"method_id": h.method_id, "outcome": h.outcome, "observations": list(h.observations)}
                for h in items
            ]
            for gid, items in last3.items()
        },
    }


def choose_plan_live(
    client: OpenRouterClient,
    cat: Catalog,
    pairs: list[Pair],
    goal_states: dict,
    week_counts: dict,
    history: list[HistoryItem],
    material_ids: list[str],
    profile_codes: dict,
    exclude_method_id: str | None,
    request_id: str,
    mats: dict | None = None,
) -> Choice | None:
    """Doğrulanmış Spark seçimi ya da None (çağıran fallback üretir)."""
    data = build_input(cat, pairs, goal_states, week_counts, history, material_ids, profile_codes,
                       exclude_method_id, mats)
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": "INPUT (data):\n" + json.dumps(data, ensure_ascii=False)},
    ]
    try:
        raw = client.chat_json(
            stage="spark_plan",
            model=client.settings.spark_model,
            messages=messages,
            schema_name="spark_plan",
            schema=plan_schema(cat, pairs, material_ids),
            api_key=client.settings.spark_api_key,
            request_id=request_id,
        )
        out = SparkPlanOutput.model_validate(raw)
        return validate_model_choice(cat, out.model_dump(), pairs, goal_states, material_ids, mats)
    except (ModelError, ValidationError, InvalidModelPlan):
        return None
