import type { Plan } from '../api/types';
import type { FlowState } from '../state/flow';
import { APPROACH_LABEL } from './labels';

/** v5: plan kartının başlığı `plan.title`, yoksa `method_title`. */
export function planTitle(plan: Pick<Plan, 'title' | 'method_title'>): string {
  return plan.title?.trim() || plan.method_title;
}

/** v5: yaklaşımın Türkçe etiketi; yaklaşım yoksa ya da bilinmiyorsa null. */
export function approachLabel(plan: Pick<Plan, 'approach'>): string | null {
  return (plan.approach && APPROACH_LABEL[plan.approach]) || null;
}

/**
 * 08: "Yanlış mı tanındı? Listeden seç" bağlantısı yalnız fotoğraf yolunda ve plan
 * henüz gelmemişken görünür.
 */
export function canSwitchToCatalog(flow: Pick<FlowState, 'manual' | 'plan'>): boolean {
  return !flow.manual && flow.plan === null;
}

/**
 * Aynı ekranda elle seçime geçiş: analiz bırakılır (analysis_id = null), katalog listesi
 * yüklenir, seçili adaylar ve onay temizlenir.
 */
export function catalogSwitchPatch(): Pick<FlowState, 'manual' | 'analysis' | 'selected' | 'confirmed' | 'plan'> {
  return { manual: true, analysis: null, selected: [], confirmed: false, plan: null };
}

export interface PlanRequestBody {
  analysis_id: string | null;
  material_ids: string[];
  confirmed: boolean;
  exclude_method_id: string | null;
}

/** POST /parent/plans gövdesi: elle seçimde analysis_id her zaman null. */
export function planRequestBody(
  flow: Pick<FlowState, 'manual' | 'analysis' | 'selected' | 'confirmed'>,
  excludeMethodId: string | null = null,
): PlanRequestBody {
  return {
    analysis_id: flow.manual ? null : (flow.analysis?.analysis_id ?? null),
    material_ids: flow.selected,
    confirmed: excludeMethodId ? true : flow.confirmed,
    exclude_method_id: excludeMethodId,
  };
}
