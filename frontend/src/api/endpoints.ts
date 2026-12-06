import { ANALYZE_TIMEOUT_MS, request } from './client';
import type {
  AdminTeachers,
  AnalysisResult,
  Attempt,
  AuthResult,
  ButtonOutcome,
  ConsentBody,
  ConsentState,
  DemoAccount,
  Health,
  Invite,
  InviteInfo,
  KvkkText,
  Material,
  Note,
  OnboardingState,
  OutboxMail,
  ParentHome,
  Plan,
  Profile,
  SessionInfo,
  Student,
  TeacherDashboard,
} from './types';

export const api = {
  health: () => request<Health>('GET', '/health').then((r) => r.data),

  // ---- giriş, davet ve oturum (v4)
  requestCode: (email: string) =>
    request<{ ok: true }>('POST', '/auth/request-code', { json: { email } }).then((r) => r.data),

  verifyCode: (email: string, code: string) =>
    request<AuthResult>('POST', '/auth/verify-code', { json: { email, code } }).then((r) => r.data),

  demoLogin: (account: DemoAccount) =>
    request<AuthResult>('POST', '/auth/demo', { json: { account } }).then((r) => r.data),

  /** Açılışta rolü öğrenmek için; 401 olay yayınlamaz. */
  getSession: () => request<SessionInfo>('GET', '/session', { silent: true }).then((r) => r.data),

  logout: () => request<null>('DELETE', '/session', { silent: true }).then(() => undefined),

  getInvite: (token: string) =>
    request<InviteInfo>('GET', `/invites/${encodeURIComponent(token)}`, { silent: true }).then((r) => r.data),

  acceptInvite: (token: string, name: string) =>
    request<AuthResult>('POST', `/invites/${encodeURIComponent(token)}/accept`, {
      json: { name },
      silent: true,
    }).then((r) => r.data),

  // ---- KVKK onayı
  /** Oturumsuz; aydınlatma metni ve onay kutularının metinleri. */
  getKvkk: () => request<KvkkText>('GET', '/kvkk', { silent: true }).then((r) => r.data),

  /** Açılışta ve girişten sonra; 401 olay yayınlamaz, çağıran karar verir. */
  getConsent: () => request<ConsentState>('GET', '/consent', { silent: true }).then((r) => r.data),

  postConsent: (body: ConsentBody) =>
    request<{ required: false }>('POST', '/consent', { json: body }).then((r) => r.data),

  // ---- yönetici
  adminTeachers: () => request<AdminTeachers>('GET', '/admin/teachers').then((r) => r.data),

  adminInvite: (email: string) =>
    request<Invite>('POST', '/admin/invites', { json: { email } }).then((r) => r.data),

  adminRevokeInvite: (id: string) =>
    request<null>('DELETE', `/admin/invites/${encodeURIComponent(id)}`).then(() => undefined),

  adminDeactivateTeacher: (id: string) =>
    request<null>('DELETE', `/admin/teachers/${encodeURIComponent(id)}`).then(() => undefined),

  // ---- öğretmen: öğrenci ve veli yönetimi
  addStudent: (label: string) =>
    request<Student>('POST', '/teacher/students', { json: { label } }).then((r) => r.data),

  inviteParent: (student_id: string, email: string) =>
    request<Invite>('POST', `/teacher/students/${encodeURIComponent(student_id)}/invites`, {
      json: { email },
    }).then((r) => r.data),

  revokeParentInvite: (id: string) =>
    request<null>('DELETE', `/teacher/invites/${encodeURIComponent(id)}`).then(() => undefined),

  removeParent: (student_id: string, parent_id: string) =>
    request<null>(
      'DELETE',
      `/teacher/students/${encodeURIComponent(student_id)}/parents/${encodeURIComponent(parent_id)}`,
    ).then(() => undefined),

  /** Yalnız mock/console mail modunda; testler için. */
  outbox: () => request<{ mails: OutboxMail[] }>('GET', '/test/outbox').then((r) => r.data.mails),

  getOnboarding: () => request<OnboardingState>('GET', '/parent/onboarding').then((r) => r.data),

  postOnboarding: (answers: { question_id: string; value: string }[]) =>
    request<{ profile: Profile }>('POST', '/parent/onboarding', {
      json: { consent: true, answers },
    }).then((r) => r.data),

  parentHome: () => request<ParentHome>('GET', '/parent/home').then((r) => r.data),

  parentAttempts: () =>
    request<{ attempts: Attempt[] }>('GET', '/parent/attempts').then((r) => r.data.attempts),

  materials: () =>
    request<{ materials: Material[] }>('GET', '/materials').then((r) => r.data.materials),

  analyze: (photo: File) => {
    const form = new FormData();
    form.append('photo', photo, photo.name);
    return request<AnalysisResult>('POST', '/parent/analyses', { form, timeoutMs: ANALYZE_TIMEOUT_MS }).then(
      (r) => r.data,
    );
  },

  createPlan: (body: {
    analysis_id: string | null;
    material_ids: string[];
    confirmed: boolean;
    exclude_method_id: string | null;
  }) => request<Plan>('POST', '/parent/plans', { json: body, withFault: true }).then((r) => r.data),

  recordAttempt: (body: { plan_id: string; outcome: ButtonOutcome } | { plan_id: string; note: string }) =>
    request<Attempt>('POST', '/parent/attempts', { json: body, withFault: true }).then((r) => r.data),

  teacherDashboard: () => request<TeacherDashboard>('GET', '/teacher/dashboard').then((r) => r.data),

  postNote: (student_id: string, text: string) =>
    request<Note>('POST', '/teacher/notes', { json: { student_id, text } }).then((r) => r.data),
};
