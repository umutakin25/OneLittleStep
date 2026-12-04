// Sözleşmedeki uygunluk ve deterministik seçim kuralı (mock ve yedek plan için).
import type { Outcome, SupportLevel } from '../api/types';
import type { CatalogMaterial, CatalogMethod, Slot } from './catalog';

export interface GoalState {
  id: string;
  title: string;
  suggested: boolean;
  support_level: SupportLevel;
}

export interface HistoryAttempt {
  goal_id: string;
  method_id: string;
  outcome: Outcome;
  created_at: string;
}

export interface Pair {
  goal: GoalState;
  goalIndex: number;
  method: CatalogMethod;
  slotMaterials: CatalogMaterial[];
}

export function slotAccepts(slot: Slot, m: CatalogMaterial): boolean {
  if (slot.tags_all && !slot.tags_all.every((t) => m.tags.includes(t))) return false;
  if (slot.tags_none && slot.tags_none.some((t) => m.tags.includes(t))) return false;
  if (slot.ids_any && !slot.ids_any.includes(m.id)) return false;
  if (slot.ids_none && slot.ids_none.includes(m.id)) return false;
  return true;
}

/** Slotlar sırayla doldurulur; her slota seçim sırasındaki ilk uygun ve kullanılmamış malzeme. */
export function fillSlots(method: CatalogMethod, materials: CatalogMaterial[]): CatalogMaterial[] | null {
  const used = new Set<string>();
  const out: CatalogMaterial[] = [];
  for (const slot of method.material_rule.slots) {
    const m = materials.find((x) => !used.has(x.id) && slotAccepts(slot, x));
    if (!m) return null;
    used.add(m.id);
    out.push(m);
  }
  return out;
}

export function eligiblePairs(
  goals: GoalState[],
  methods: CatalogMethod[],
  materials: CatalogMaterial[],
  excludeMethodId: string | null,
): Pair[] {
  let goalFilter: string | null = null;
  if (excludeMethodId) {
    const excluded = methods.find((m) => m.id === excludeMethodId);
    goalFilter = excluded ? excluded.goal_id : '__none__';
  }
  const pairs: Pair[] = [];
  for (const method of methods) {
    if (excludeMethodId && method.id === excludeMethodId) continue;
    if (goalFilter && method.goal_id !== goalFilter) continue;
    const goalIndex = goals.findIndex((g) => g.id === method.goal_id);
    if (goalIndex < 0) continue;
    const goal = goals[goalIndex];
    if (!method.support_levels.includes(goal.support_level)) continue;
    const slotMaterials = fillSlots(method, materials);
    if (!slotMaterials) continue;
    pairs.push({ goal, goalIndex, method, slotMaterials });
  }
  return pairs;
}

export interface Selection extends Pair {
  goal_reason_code: string;
  reason_code: string;
}

/**
 * @param history öğrencinin tüm denemeleri
 * @param weekStartIso bu haftanın başlangıcı (UTC ISO)
 */
export function selectPair(
  pairs: Pair[],
  history: HistoryAttempt[],
  weekStartIso: string,
  excludeMethodId: string | null,
): Selection | null {
  if (pairs.length === 0) return null;
  const weekStart = Date.parse(weekStartIso);
  const byNewest = [...history].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));

  const weekCount = (goalId: string) =>
    history.filter((a) => a.goal_id === goalId && Date.parse(a.created_at) >= weekStart).length;
  const lastThree = (goalId: string) => byNewest.filter((a) => a.goal_id === goalId).slice(0, 3);
  const usesInLastThree = (p: Pair) => lastThree(p.goal.id).filter((a) => a.method_id === p.method.id).length;
  const lastWasNotDone = (p: Pair) => {
    const last = byNewest.find((a) => a.goal_id === p.goal.id && a.method_id === p.method.id);
    return last?.outcome === 'not_done' ? 1 : 0;
  };

  const sorted = [...pairs].sort(
    (a, b) =>
      Number(b.goal.suggested) - Number(a.goal.suggested) ||
      weekCount(a.goal.id) - weekCount(b.goal.id) ||
      a.goalIndex - b.goalIndex ||
      usesInLastThree(a) - usesInLastThree(b) ||
      lastWasNotDone(a) - lastWasNotDone(b) ||
      (a.method.id < b.method.id ? -1 : a.method.id > b.method.id ? 1 : 0),
  );
  const chosen = sorted[0];

  const goalIds = new Set(pairs.map((p) => p.goal.id));
  const goal_reason_code =
    goalIds.size === 1 ? 'G_ONLY_ELIGIBLE' : chosen.goal.suggested ? 'G_SUGGESTED_LEAST' : 'G_NOT_SUGGESTED';

  let reason_code: string;
  if (excludeMethodId) {
    reason_code = 'R_ALTERNATIVE';
  } else {
    const last = byNewest.find((a) => a.goal_id === chosen.goal.id);
    reason_code = !last || last.outcome === 'unclear' ? 'R_FIRST_TRY' : `R_PREV_${last.outcome.toUpperCase()}`;
  }
  return { ...chosen, goal_reason_code, reason_code };
}

/** Cümlenin ilk harfini Türkçeye uygun büyütür (i → İ). */
export function capitalizeTr(s: string): string {
  const idx = s.search(/\p{L}/u);
  if (idx < 0) return s;
  return s.slice(0, idx) + s[idx].toLocaleUpperCase('tr-TR') + s.slice(idx + 1);
}

export function renderSteps(
  method: CatalogMethod,
  slotMaterials: CatalogMaterial[],
  actions: Record<string, { text: string }>,
): string[] {
  return method.fallback_actions.map(({ action_id, slot }) => {
    const m = slotMaterials[slot];
    const text = actions[action_id].text
      .replace(/\{material_acc\}/g, m.phrase_acc)
      .replace(/\{material\}/g, m.phrase);
    return capitalizeTr(text);
  });
}
