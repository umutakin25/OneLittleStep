"""Sunucu kuralları: uygunluk, deterministik seçim, gerekçeler ve Spark plan doğrulaması.

Mock mod ve `fallback` üretimi aynı `choose_deterministic` fonksiyonunu kullanır.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..catalog import Catalog


@dataclass(frozen=True)
class HistoryItem:
    goal_id: str
    method_id: str
    outcome: str
    observations: tuple[str, ...]


@dataclass
class Pair:
    goal_id: str
    method: dict
    slot_materials: list[str]

    @property
    def method_id(self) -> str:
        return self.method["id"]


@dataclass
class Choice:
    pair: Pair
    actions: list[tuple[str, str]]  # (action_id, material_id)
    goal_reason_code: str
    reason_code: str
    materials: list[str] = field(default_factory=list)


class NoEligibleMethod(Exception):
    pass


class InvalidModelPlan(Exception):
    pass


# --- Uygunluk -------------------------------------------------------------

def _slot_ok(cat: Catalog, slot: dict, mid: str, mats: dict | None = None) -> bool:
    tags = set((mats or cat.materials)[mid]["tags"])
    if "tags_all" in slot and not set(slot["tags_all"]) <= tags:
        return False
    if "tags_none" in slot and set(slot["tags_none"]) & tags:
        return False
    if "ids_any" in slot and mid not in slot["ids_any"]:
        return False
    if "ids_none" in slot and mid in slot["ids_none"]:
        return False
    return True


def fill_slots(cat: Catalog, method: dict, material_ids: list[str], mats: dict | None = None) -> list[str] | None:
    """Slotlar sırayla; her slota material_ids sırasındaki ilk uygun ve kullanılmamış malzeme."""
    used: list[str] = []
    for slot in method["material_rule"]["slots"]:
        pick = next((m for m in material_ids if m not in used and _slot_ok(cat, slot, m, mats)), None)
        if pick is None:
            return None
        used.append(pick)
    return used


def eligible_pairs(
    cat: Catalog,
    material_ids: list[str],
    goal_states: dict[str, dict],
    exclude_method_id: str | None = None,
    mats: dict | None = None,
) -> list[Pair]:
    """mats: malzeme sözlüğü (katalog + analizin dinamik malzemeleri). Yoksa katalog."""
    only_goal = None
    if exclude_method_id:
        only_goal = cat.methods_by_id[exclude_method_id]["goal_id"]
    pairs = []
    for m in cat.methods:
        gid = m["goal_id"]
        if gid not in cat.goals_by_id or gid not in goal_states:
            continue
        if only_goal is not None and (gid != only_goal or m["id"] == exclude_method_id):
            continue
        if goal_states[gid]["support_level"] not in m["support_levels"]:
            continue
        slots = fill_slots(cat, m, material_ids, mats)
        if slots is None:
            continue
        pairs.append(Pair(goal_id=gid, method=m, slot_materials=slots))
    return pairs


# --- Deterministik seçim ---------------------------------------------------

def _goal_history(history: list[HistoryItem], goal_id: str) -> list[HistoryItem]:
    """history yeniden eskiye sıralıdır."""
    return [h for h in history if h.goal_id == goal_id]


def last3_by_goal(history: list[HistoryItem]) -> dict[str, list[HistoryItem]]:
    out: dict[str, list[HistoryItem]] = {}
    for h in history:
        lst = out.setdefault(h.goal_id, [])
        if len(lst) < 3:
            lst.append(h)
    return out


def sort_key(cat: Catalog, pair: Pair, goal_states: dict, week_counts: dict, history: list[HistoryItem]):
    gid = pair.goal_id
    goal_hist = _goal_history(history, gid)
    last3 = goal_hist[:3]
    uses = sum(1 for h in last3 if h.method_id == pair.method_id)
    last_of_method = next((h for h in goal_hist if h.method_id == pair.method_id), None)
    last_not_done = last_of_method is not None and last_of_method.outcome == "not_done"
    goal_order = [g["id"] for g in cat.goals].index(gid)
    return (
        0 if goal_states[gid]["suggested"] else 1,
        week_counts.get(gid, 0),
        goal_order,
        uses,
        1 if last_not_done else 0,
        pair.method_id,
    )


def goal_reason_code(pairs: list[Pair], chosen: Pair, goal_states: dict) -> str:
    if len({p.goal_id for p in pairs}) == 1:
        return "G_ONLY_ELIGIBLE"
    if goal_states[chosen.goal_id]["suggested"]:
        return "G_SUGGESTED_LEAST"
    return "G_NOT_SUGGESTED"


def method_reason_code(goal_id: str, history: list[HistoryItem], exclude_method_id: str | None) -> str:
    if exclude_method_id:
        return "R_ALTERNATIVE"
    goal_hist = _goal_history(history, goal_id)
    if not goal_hist or goal_hist[0].outcome == "unclear":
        return "R_FIRST_TRY"
    return "R_PREV_" + goal_hist[0].outcome.upper()


def fallback_actions(pair: Pair) -> list[tuple[str, str]]:
    return [(a["action_id"], pair.slot_materials[a["slot"]]) for a in pair.method["fallback_actions"]]


def plan_materials(actions: list[tuple[str, str]], material_ids: list[str]) -> list[str]:
    """Planın malzemeleri: adımlarda geçenler, velinin seçim sırasıyla."""
    used = {m for _, m in actions}
    return [m for m in material_ids if m in used]


def choose_deterministic(
    cat: Catalog,
    pairs: list[Pair],
    goal_states: dict,
    week_counts: dict,
    history: list[HistoryItem],
    material_ids: list[str],
    exclude_method_id: str | None = None,
) -> Choice:
    if not pairs:
        raise NoEligibleMethod()
    chosen = min(pairs, key=lambda p: sort_key(cat, p, goal_states, week_counts, history))
    actions = fallback_actions(chosen)
    return Choice(
        pair=chosen,
        actions=actions,
        goal_reason_code=goal_reason_code(pairs, chosen, goal_states),
        reason_code=method_reason_code(chosen.goal_id, history, exclude_method_id),
        materials=plan_materials(actions, material_ids),
    )


# --- Spark çıktısının doğrulanması -----------------------------------------

def validate_model_choice(
    cat: Catalog,
    out: dict,
    pairs: list[Pair],
    goal_states: dict,
    material_ids: list[str],
    mats: dict | None = None,
) -> Choice:
    """Spark çıktısını sunucu kurallarıyla doğrular. Uymazsa InvalidModelPlan."""
    pair = next((p for p in pairs if p.goal_id == out["goal_id"] and p.method_id == out["method_id"]), None)
    if pair is None:
        raise InvalidModelPlan("pair_not_eligible")
    if out["method_version"] != pair.method["version"]:
        raise InvalidModelPlan("version_mismatch")
    actions = out["actions"]
    if not 1 <= len(actions) <= 3:
        raise InvalidModelPlan("action_count")
    allowed = set(pair.method["allowed_actions"])
    support = goal_states[pair.goal_id]["support_level"]
    parsed: list[tuple[str, str]] = []
    for a in actions:
        aid, mid = a["action_id"], a["material_id"]
        if aid not in allowed or aid not in cat.actions:
            raise InvalidModelPlan("action_not_allowed")
        req = cat.actions[aid].get("requires_support")
        if req == "modeling_allowed" and support != "modeling_allowed":
            raise InvalidModelPlan("support_level")
        if mid not in material_ids:
            raise InvalidModelPlan("material_not_selected")
        parsed.append((aid, mid))
    used = plan_materials(parsed, material_ids)
    if fill_slots(cat, pair.method, used, mats) is None:
        raise InvalidModelPlan("materials_do_not_fill_slots")
    if out["goal_reason_code"] not in cat.goal_reason_texts:
        raise InvalidModelPlan("goal_reason_code")
    if out["reason_code"] not in cat.reason_texts:
        raise InvalidModelPlan("reason_code")
    return Choice(
        pair=pair,
        actions=parsed,
        goal_reason_code=out["goal_reason_code"],
        reason_code=out["reason_code"],
        materials=used,
    )


def render_steps(cat: Catalog, actions: list[tuple[str, str]], mats: dict | None = None) -> list[str]:
    return [cat.render_action(aid, mid, mats) for aid, mid in actions]
