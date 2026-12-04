// Ortak API sözleşmesi v3 tipleri. Alan adları sözleşmeyle birebir aynıdır (snake_case).

export type Role = 'teacher' | 'parent';
export type Outcome = 'independent' | 'assisted' | 'not_done' | 'unclear';
export type ButtonOutcome = Exclude<Outcome, 'unclear'>;
export type SupportLevel = 'verbal' | 'modeling_allowed';
export type PlanSource = 'spark' | 'fallback' | 'mock';
export type AnalysisSource = 'parent' | 'spark' | 'mock' | 'none';
export type AnalysisStatus = 'ready' | 'manual_required' | 'rejected';
export type ReasonCode =
  | null
  | 'UNSAFE_OBJECT'
  | 'UNKNOWN_OBJECT'
  | 'INVALID_MODEL_OUTPUT'
  | 'MODEL_UNAVAILABLE';

export interface Material {
  id: string;
  label: string;
}
export type Hazard = Material;

export interface Goal {
  id: string;
  title: string;
  suggested: boolean;
  support_level: SupportLevel;
}

export interface Note {
  id: string;
  student_id: string;
  text: string;
  created_at: string;
}

export interface QuestionOption {
  value: string;
  label: string;
}

export interface Question {
  id: string;
  area: string;
  text: string;
  type: 'single';
  options: QuestionOption[];
}

export interface Profile {
  age_band: string | null;
  answers: Record<string, string>;
  summary: string[];
  completed_at: string;
}

export interface OutcomeCounts {
  independent: number;
  assisted: number;
  not_done: number;
  unclear: number;
}

export interface WeekReportGoal extends OutcomeCounts {
  goal_id: string;
  goal_title: string;
  total: number;
}

export interface Observation {
  code: string;
  label: string;
  count: number;
}

export interface WeekReport {
  week_start: string;
  total: number;
  outcomes: OutcomeCounts;
  by_goal: WeekReportGoal[];
  top_observations: Observation[];
  last_activity_at: string | null;
}

export interface ParentHome {
  parent_name: string;
  student: { id: string; label: string };
  teacher_name: string;
  center_name: string;
  onboarding_completed: boolean;
  age_band: string | null;
  goals: Goal[];
  teacher_note: Note | null;
  week_report: WeekReport;
}

export interface Plan {
  id: string;
  goal_id: string;
  goal_title: string;
  goal_reason: string;
  method_id: string;
  method_title: string;
  method_version: number;
  duration_min: number;
  support_level: SupportLevel;
  reason: string;
  materials: Material[];
  steps: string[];
  source: PlanSource;
  created_at: string;
}

export interface Attempt {
  id: string;
  plan_id: string;
  goal_id: string;
  goal_title: string;
  method_id: string;
  method_title: string;
  input: 'button' | 'note';
  outcome: Outcome;
  note: string | null;
  observations: string[];
  summary: string | null;
  analysis_source: AnalysisSource;
  created_at: string;
  /** Sözleşmede yok; sunucu eklerse öğretmen panelinde öğrenciye göre gruplamak için kullanılır. */
  student_id?: string;
}

export interface Student {
  id: string;
  label: string;
  invite_code: string;
  profile: Profile | null;
  week_report: WeekReport;
}

export interface TeacherDashboard {
  teacher_name: string;
  center_name: string;
  students: Student[];
  attempts: Attempt[];
  notes: Note[];
}

export type OnboardingAnswers =
  | Record<string, string>
  | { question_id: string; value: string }[]
  | null;

export interface OnboardingState {
  completed: boolean;
  consent_text: string;
  questions: Question[];
  answers: OnboardingAnswers;
}

export interface AnalysisResult {
  analysis_id: string | null;
  status: AnalysisStatus;
  candidates: Material[];
  excluded: Hazard[];
  reason_code: ReasonCode;
}

export interface Health {
  status: string;
  mode: 'mock' | 'live';
}

export interface ApiErrorBody {
  error: { code: string; message: string };
}
