import { ANALYZE_TIMEOUT_MS, request } from './client';
import type {
  AnalysisResult,
  Attempt,
  ButtonOutcome,
  Health,
  Material,
  Note,
  OnboardingState,
  ParentHome,
  Plan,
  Profile,
  Role,
  TeacherDashboard,
} from './types';

export const api = {
  health: () => request<Health>('GET', '/health').then((r) => r.data),

  login: (role: Role, access_code: string) =>
    request<{ role: Role }>('POST', '/session', { json: { role, access_code } }).then((r) => r.data),

  logout: () => request<null>('DELETE', '/session').then(() => undefined),

  register: (invite_code: string, parent_name: string) =>
    request<{ role: 'parent'; access_code: string }>('POST', '/parent/register', {
      json: { invite_code, parent_name },
    }).then((r) => r.data),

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
