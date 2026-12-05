import type { Outcome, WeekReport } from '../api/types';
import { GOALS, GOALS_V2, OBSERVATION_CODES } from './catalog';

/** Türkçeye uygun küçültme: önce İ→i, I→ı, sonra küçült. */
export function lowerTr(s: string): string {
  return s.replace(/İ/g, 'i').replace(/I/g, 'ı').toLocaleLowerCase('tr-TR');
}

const NOTE_RULES: { words: string[]; outcome: Outcome; observation: string }[] = [
  { words: ['yapamadı', 'istemedi', 'yapmadı', 'denemedik'], outcome: 'not_done', observation: 'refused' },
  { words: ['gösterdim', 'yardım', 'ipucu'], outcome: 'assisted', observation: 'needed_modeling' },
  { words: ['kendi', 'tek başına', 'bağımsız'], outcome: 'independent', observation: 'enjoyed' },
];

export function mockAnalyzeNote(note: string): { outcome: Outcome; observations: string[] } {
  const text = lowerTr(note);
  for (const rule of NOTE_RULES) {
    if (rule.words.some((w) => text.includes(w))) {
      return { outcome: rule.outcome, observations: [rule.observation] };
    }
  }
  return { outcome: 'unclear', observations: [] };
}

// Europe/Istanbul 2016'dan beri sabit UTC+3, yaz saati uygulaması yok.
const ISTANBUL_OFFSET_MS = 3 * 60 * 60 * 1000;

/** Bu haftanın başlangıcı: Pazartesi 00:00 Europe/Istanbul, UTC ISO olarak. */
export function weekStartIso(now: Date = new Date()): string {
  const local = new Date(now.getTime() + ISTANBUL_OFFSET_MS);
  const dow = (local.getUTCDay() + 6) % 7; // Pazartesi = 0
  const mondayLocal = Date.UTC(local.getUTCFullYear(), local.getUTCMonth(), local.getUTCDate() - dow);
  return new Date(mondayLocal - ISTANBUL_OFFSET_MS).toISOString();
}

interface ReportAttempt {
  goal_id: string;
  outcome: Outcome;
  observations: string[];
  created_at: string;
}

export function buildWeekReport(attempts: ReportAttempt[], now: Date = new Date()): WeekReport {
  const week_start = weekStartIso(now);
  const start = Date.parse(week_start);
  const week = attempts.filter((a) => Date.parse(a.created_at) >= start);
  const outcomes = { independent: 0, assisted: 0, not_done: 0, unclear: 0 };
  week.forEach((a) => (outcomes[a.outcome] += 1));

  const row = (g: { id: string; title: string }) => {
    const r = { goal_id: g.id, goal_title: g.title, total: 0, independent: 0, assisted: 0, not_done: 0, unclear: 0 };
    week.filter((a) => a.goal_id === g.id).forEach((a) => {
      r.total += 1;
      r[a.outcome] += 1;
    });
    return r;
  };
  // Mock'ta eski iki hedef her zaman satırdır; v5 hedefleri (ör. `gen_` planındaki g_concepts)
  // yalnız bu hafta denemesi varsa katalog başlığıyla eklenir.
  const base = new Set(GOALS.map((g) => g.id));
  const by_goal = [
    ...GOALS.map(row),
    ...GOALS_V2.filter((g) => !base.has(g.id))
      .map(row)
      .filter((r) => r.total > 0),
  ];

  const codes = Object.keys(OBSERVATION_CODES);
  const counts = new Map<string, number>();
  week.forEach((a) => a.observations.forEach((c) => counts.set(c, (counts.get(c) ?? 0) + 1)));
  const top_observations = [...counts.entries()]
    .sort((a, b) => b[1] - a[1] || codes.indexOf(a[0]) - codes.indexOf(b[0]))
    .slice(0, 3)
    .map(([code, count]) => ({ code, label: OBSERVATION_CODES[code] ?? code, count }));

  const last = attempts.reduce<string | null>(
    (acc, a) => (acc === null || Date.parse(a.created_at) > Date.parse(acc) ? a.created_at : acc),
    null,
  );

  return { week_start, total: week.length, outcomes, by_goal, top_observations, last_activity_at: last };
}
