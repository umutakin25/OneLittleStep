// Katalog tek kaynaktan okunur: backend/content/*.v1.json
import materialsJson from '@content/materials.v1.json';
import hazardsJson from '@content/hazards.v1.json';
import methodsJson from '@content/methods.v1.json';
import onboardingJson from '@content/onboarding.v1.json';
import type { Approach, Outcome, SupportLevel } from '../api/types';

export interface CatalogMaterial {
  id: string;
  label: string;
  tags: string[];
  phrase: string;
  phrase_acc: string;
}

export interface CatalogHazard {
  id: string;
  label: string;
  group: 'reject' | 'exclude';
}

export interface Slot {
  tags_all?: string[];
  tags_none?: string[];
  ids_any?: string[];
  ids_none?: string[];
}

export interface CatalogMethod {
  id: string;
  version: number;
  goal_id: string;
  title: string;
  duration_min: number;
  support_levels: SupportLevel[];
  allowed_actions: string[];
  material_rule: { count: number; slots: Slot[] };
  fallback_actions: { action_id: string; slot: number }[];
  /** v5: katalog güncellenince dolu gelir. */
  approach?: Approach;
}

export interface CatalogGoal {
  id: string;
  title: string;
  question_id: string;
}

export interface CatalogQuestion {
  id: string;
  area: string;
  text: string;
  type: 'single';
  options: { value: string; label: string }[];
  summary: Record<string, string>;
}

export const MATERIALS = materialsJson.materials as unknown as CatalogMaterial[];
export const HAZARDS = hazardsJson.hazards as unknown as CatalogHazard[];
export const GOALS = methodsJson.goals as unknown as CatalogGoal[];
export const METHODS = methodsJson.methods as unknown as CatalogMethod[];
export const ACTIONS = methodsJson.actions as Record<string, { text: string; requires_support: string | null }>;
export const REASON_TEXTS = methodsJson.reason_texts as Record<string, string>;
export const GOAL_REASON_TEXTS = methodsJson.goal_reason_texts as Record<string, string>;
export const OUTCOME_LABELS = methodsJson.outcome_labels as Record<Outcome, string>;
export const OBSERVATION_CODES = methodsJson.observation_codes as Record<string, string>;
export const QUESTIONS = onboardingJson.questions as unknown as CatalogQuestion[];
export const CONSENT_TEXT = onboardingJson.consent_text as string;

export const materialById = (id: string) => MATERIALS.find((m) => m.id === id);
export const hazardById = (id: string) => HAZARDS.find((h) => h.id === id);

/** Katalogda olmayan, fotoğraftan tanınan nesne (sözleşme v3.1). ID'si `d_` ile başlar. */
export interface DynamicObject {
  name: string;
  phrase: string;
  phrase_acc: string;
  graspable: boolean;
  kind: 'none' | 'pair' | 'container';
}

/** Belirtme hâli şüpheliyse adımlarda "{phrase} nesnesini" kullanılır. */
export function safePhraseAcc(phrase: string, acc: string): string {
  const suspicious =
    !acc || acc.slice(0, 2).toLocaleLowerCase('tr') !== phrase.slice(0, 2).toLocaleLowerCase('tr') || acc.length > phrase.length + 4;
  return suspicious ? `${phrase} nesnesini` : acc;
}

export function dynamicMaterial(id: string, o: DynamicObject): CatalogMaterial {
  const tags: string[] = [];
  if (o.graspable) tags.push('graspable');
  if (o.kind !== 'none') tags.push(o.kind);
  return { id, label: o.name, tags, phrase: o.phrase, phrase_acc: safePhraseAcc(o.phrase, o.phrase_acc) };
}
export const goalById = (id: string) => GOALS.find((g) => g.id === id);

/**
 * v5: sözleşmedeki 10 hedefin katalog başlıkları (`goals.v2.json`, eski ikisi aynı ID ile).
 * Mock seçim kuralı yine eski iki hedefle çalışır; bu liste yalnız rapor ve `gen_` planı içindir.
 */
export const GOALS_V2: { id: string; title: string }[] = [
  { id: 'g_instruction', title: 'Tek adımlı yönergeye uyma' },
  { id: 'g_matching', title: 'Aynı nesneleri eşleştirme' },
  { id: 'g_imitation', title: 'Taklit etme' },
  { id: 'g_naming', title: 'Nesneyi gösterme ya da adını söyleme' },
  { id: 'g_turn_taking', title: 'Sıra bekleme' },
  { id: 'g_joint_attention', title: 'Ortak dikkat (bakışı ve ilgiyi paylaşma)' },
  { id: 'g_concepts', title: 'İç/dış, üst/alt kavramları' },
  { id: 'g_sorting', title: 'Gruplara ayırma' },
  { id: 'g_counting', title: 'Sayma (1–3)' },
  { id: 'g_attributes', title: 'Büyük/küçük, renk ayırt etme' },
];

/** Hedefin katalog başlığı: önce mevcut katalog, sonra v5 listesi. */
export const goalTitle = (id: string) => goalById(id)?.title ?? GOALS_V2.find((g) => g.id === id)?.title ?? id;

/** Kalıp yolundaki yaklaşım: katalogda `approach` varsa o, yoksa sözleşmedeki eşleme. */
const METHOD_APPROACH: Record<string, Approach> = {
  meth_instr_give: 'verbal',
  meth_instr_show: 'verbal',
  meth_instr_put_in: 'verbal',
  meth_match_same: 'choice',
  meth_match_distractor: 'choice',
};
export const methodApproach = (m: CatalogMethod): Approach => m.approach ?? METHOD_APPROACH[m.id] ?? 'verbal';
export const methodById = (id: string) => METHODS.find((m) => m.id === id);
