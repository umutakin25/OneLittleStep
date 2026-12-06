// Ortak API sözleşmesi v4 tipleri. Alan adları sözleşmeyle birebir aynıdır (snake_case).

export type Role = 'admin' | 'teacher' | 'parent';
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

/** v5: etkinliğin yaklaşımı. */
export type Approach = 'verbal' | 'model' | 'choice' | 'imitation' | 'play';

export interface Material {
  id: string;
  label: string;
  /** v5.1: yalnız fotoğraf adaylarında dolu olabilir, aksi halde null. */
  color?: string | null;
}
export interface Hazard {
  id: string;
  label: string;
}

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
  /** v5: etkinliğin kısa adı. Eski kayıtlarda yoksa `method_title` gösterilir. */
  title?: string;
  /** v5: etkinliğin yaklaşımı. */
  approach?: Approach;
  /** v5.1: etkinlik öğretmen notuna göre kurulduysa true. */
  based_on_note?: boolean;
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
  /** Denemenin ait olduğu öğrenci; öğretmen paneli "Son denemeler"i buna göre ayırır. */
  student_id: string;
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
}

export type InviteKind = 'admin' | 'teacher' | 'parent';
export type InviteStatus = 'pending' | 'accepted' | 'revoked' | 'expired';

export interface Invite {
  id: string;
  kind: InviteKind;
  email: string;
  student_id: string | null;
  status: InviteStatus;
  created_at: string;
  expires_at: string;
  /** Yalnız oluşturma yanıtında dolu; listelerde null. */
  link: string | null;
}

/** GET /invites/{token} yanıtı. */
export interface InviteInfo {
  kind: InviteKind;
  inviter_name: string;
  center_name: string;
  student_label: string | null;
  email: string;
}

export interface StudentParent {
  id: string;
  name: string;
  email: string;
}

export interface Student {
  id: string;
  label: string;
  parents: StudentParent[];
  /** Yalnız bekleyen veli davetleri. */
  invites: Invite[];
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

/** Yalnız yönetici yanıtında. */
export interface Teacher {
  id: string;
  name: string;
  email: string;
  student_count: number;
  last_login_at: string | null;
}

export interface AdminTeachers {
  center_name: string;
  teachers: Teacher[];
  /** Yalnız bekleyen öğretmen davetleri. */
  invites: Invite[];
}

export interface SessionInfo {
  role: Role;
  name: string;
  email: string;
}

export interface AuthResult {
  role: Role;
  name: string;
}

export type DemoAccount = Role;

/** GET /kvkk: backend/content/kvkk.v1.json olduğu gibi. */
export interface KvkkText {
  version: string;
  contact_email: string;
  aydinlatma_md: string;
  aydinlatma_checkbox: string;
  parent_consent_text: string;
  staff_pledge_text: string;
  photo_warning: string;
}

/** GET /consent */
export interface ConsentState {
  required: boolean;
  version: string;
  role: Role;
}

/** POST /consent gövdesi */
export interface ConsentBody {
  version: string;
  aydinlatma: boolean;
  acik_riza: boolean;
  taahhut: boolean;
}

export interface OutboxMail {
  to: string;
  subject: string;
  kind: string;
  code: string | null;
  link: string | null;
  created_at: string;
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
  demo_mode: boolean;
}

export interface ApiErrorBody {
  error: { code: string; message: string };
}
