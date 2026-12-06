// Sözleşme v4'ü tarayıcıda taklit eden mock sunucu.
// Durum kodları, hata gövdesi, dosya adı önekleri, mock not analizi ve
// deterministik seçim kuralı sözleşmeyle birebir uygulanır.
// v4: e-postalı kodla giriş, işletme/öğretmen/veli davetleri, demo girişi, test outbox.
import type { TransportRequest, TransportResponse } from '../api/client';
import type {
  Approach,
  Attempt,
  ButtonOutcome,
  Goal,
  Invite,
  InviteKind,
  InviteStatus,
  Note,
  OutboxMail,
  ParentHome,
  Plan,
  Profile,
  Role,
  Student,
  Teacher,
  WeekReport,
} from '../api/types';
import {
  ACTIONS,
  CONSENT_TEXT,
  dynamicMaterial,
  GOAL_REASON_TEXTS,
  GOALS,
  goalTitle,
  hazardById,
  materialById,
  MATERIALS,
  methodApproach,
  METHODS,
  QUESTIONS,
  REASON_TEXTS,
  type CatalogMaterial,
} from './catalog';
import kvkkJson from '@content/kvkk.v1.json';
import { buildWeekReport, mockAnalyzeNote, weekStartIso } from './rules';
import { eligiblePairs, renderSteps, selectPair, type GoalState } from './selection';

// `open_` öneki: yarı açık tanımanın sabit örneği (sözleşme v3.1).
const OPEN_DYNAMIC = [
  dynamicMaterial('d_mock_1', { name: 'Oyuncak dinozor', phrase: 'dinozor', phrase_acc: 'dinozoru', graspable: true, kind: 'none' }),
  dynamicMaterial('d_mock_2', { name: 'Tahta kaşık', phrase: 'kaşık', phrase_acc: 'kaşığı', graspable: true, kind: 'none' }),
];

// `gen_` öneki: v5'te Spark'ın yazdığı etkinliğin sabit örneği ve alternatifi (sözleşme v5).
const GEN_GOAL_ID = 'g_concepts';
const GEN_PLANS: { method_id: string; approach: Approach; title: string; steps: string[] }[] = [
  {
    method_id: 'gen_play',
    approach: 'play',
    title: 'İçine, dışına',
    steps: [
      'Kaseyi masaya koyun, yanına bardağı bırakın.',
      '"Bardağı kasenin içine koy" deyin, sonra "Şimdi dışına çıkar" deyin.',
      'Her doğru hamlede birlikte alkışlayın.',
    ],
  },
  {
    method_id: 'gen_imitation',
    approach: 'imitation',
    title: 'Benim yaptığımı yap',
    steps: ['Bardağı kasenin içine koyun ve çocuğunuza gösterin.', '"Sen de yap" deyip bardağı ona uzatın.'],
  },
];
const GEN_METHOD_IDS = GEN_PLANS.map((g) => g.method_id);

/** Analizin adayını çözer: önce o analizin dinamik malzemeleri, sonra katalog. */
const analysisMaterial = (an: MockAnalysis, id: string) => an.dynamic?.find((m) => m.id === id) ?? materialById(id);

const env = (import.meta as unknown as { env?: Record<string, string | undefined> }).env ?? {};

/** Mock'ta kayıtlı adreslere gelen kod her zaman budur. */
export const MOCK_LOGIN_CODE = '000000';
/** Mock'ta demo girişi açık mı (`VITE_MOCK_DEMO_MODE=false` ile kapatılır). */
export const MOCK_DEMO_MODE = env.VITE_MOCK_DEMO_MODE !== 'false';

export const SEED_EMAILS = {
  admin: 'yonetici@demo.test',
  teacher: 'elif@demo.test',
  parent: 'ayse@demo.test',
} as const;

const PARENT_SESSION_MS = 30 * 24 * 60 * 60 * 1000;
const STAFF_SESSION_MS = 7 * 24 * 60 * 60 * 1000;
const CODE_TTL_MS = 10 * 60 * 1000;
const CODE_MAX_FAILURES = 5;
const RATE_WINDOW_MS = 15 * 60 * 1000;
const RATE_MAX_CODES = 3;
const INVITE_TTL_MS = 7 * 24 * 60 * 60 * 1000;
const ANALYSIS_TTL_MS = 15 * 60 * 1000;
const MAX_PHOTO = 5 * 1024 * 1024;
const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const OUTBOX_LIMIT = 20;

// ---------------------------------------------------------------- durum

interface MockCenter {
  id: string;
  name: string;
}
interface MockUser {
  id: string;
  role: Role;
  name: string;
  email: string;
  center_id: string;
  active: boolean;
  last_login_at: string | null;
  /** Yalnız velide: v4'te bir velinin tek öğrencisi vardır. */
  student_id: string | null;
  /** Yalnız velide: ön tanıma. */
  profile: Profile | null;
}
interface MockStudent {
  id: string;
  label: string;
  teacher_id: string;
  center_id: string;
}
interface MockInvite {
  id: string;
  token: string;
  kind: InviteKind;
  email: string;
  center_id: string;
  inviter_id: string | null;
  student_id: string | null;
  status: InviteStatus;
  created_at: string;
  expires_at: string;
}
interface MockCode {
  email: string;
  code: string;
  expires_at: number;
  failures: number;
  used: boolean;
}
interface MockAnalysis {
  id: string;
  parent_id: string;
  candidate_ids: string[];
  /** Bu analize özgü dinamik malzemeler (`d_` ID'li); yalnız bu analizde geçerlidir. */
  dynamic?: CatalogMaterial[];
  /** v5 `gen_` öneki: bu analizle istenen plan sözleşmedeki sabit etkinliktir. */
  gen?: boolean;
  created_at: string;
}
interface MockPlan extends Plan {
  student_id: string;
}
type MockAttempt = Attempt;
interface MockConsent {
  user_id: string;
  role: Role;
  version: string;
  acik_riza: boolean;
  taahhut: boolean;
  accepted_at: string;
}
interface MockDb {
  v: 4;
  seq: number;
  session: { user_id: string; role: Role; expires_at: number } | null;
  centers: MockCenter[];
  users: MockUser[];
  students: MockStudent[];
  invites: MockInvite[];
  codes: MockCode[];
  /** Adres başına kod isteği zamanları (hız sınırı). */
  code_requests: Record<string, number[]>;
  outbox: OutboxMail[];
  analyses: MockAnalysis[];
  plans: MockPlan[];
  attempts: MockAttempt[];
  notes: Note[];
  /** KVKK onay kayıtları; seed'de boştur, demo girişi de onay ekranına düşer. */
  consents: MockConsent[];
}

// v4: KVKK onayları. Eski kayıtlar yeniden kurulur.
const STORAGE_KEY = 'ols_mock_db_v4';

/** KVKK metni: backend/content/kvkk.v1.json (salt okunur). */
export const KVKK = kvkkJson as {
  version: string;
  contact_email: string;
  aydinlatma_md: string;
  aydinlatma_checkbox: string;
  parent_consent_text: string;
  staff_pledge_text: string;
  photo_warning: string;
};

/**
 * Backend'deki KVKK_ENFORCE karşılığı. Mock'ta varsayılan açıktır ki onay akışı görünsün;
 * yalnız onay dışı davranışı sınayan eski testler kapatır.
 */
let kvkkEnforce = true;
export function setMockKvkkEnforce(on: boolean) {
  kvkkEnforce = on;
}

function buildProfile(answers: Record<string, string>, completedAt: string): Profile {
  const summary: string[] = [];
  for (const q of QUESTIONS) {
    const v = answers[q.id];
    if (v && v !== 'unknown' && q.summary[v]) summary.push(q.summary[v]);
  }
  return { age_band: answers.q_age_band ?? null, answers: { ...answers }, summary, completed_at: completedAt };
}

const user = (u: Partial<MockUser> & Pick<MockUser, 'id' | 'role' | 'name' | 'email' | 'center_id'>): MockUser => ({
  active: true,
  last_login_at: null,
  student_id: null,
  profile: null,
  ...u,
});

function seed(): MockDb {
  const now = new Date().toISOString();
  const otherPlan: MockPlan = {
    id: 'pl_other',
    student_id: 's_other',
    goal_id: 'g_instruction',
    goal_title: 'Tek adımlı yönerge',
    goal_reason: 'Bu malzemelerle yapılabilecek alan bu.',
    method_id: 'meth_instr_give',
    method_title: 'Ver yönergesi',
    method_version: 1,
    duration_min: 5,
    support_level: 'modeling_allowed',
    reason: '',
    materials: [{ id: 'm_ball', label: 'Top' }],
    steps: ['Test adımı.'],
    source: 'mock',
    created_at: now,
  };
  return {
    v: 4,
    seq: 1,
    session: null,
    centers: [
      { id: 'c_demo', name: 'Demo Rehabilitasyon Merkezi' },
      { id: 'c_other', name: 'Diğer Merkez' },
    ],
    users: [
      user({ id: 'u_admin', role: 'admin', name: 'Merkez Yöneticisi', email: SEED_EMAILS.admin, center_id: 'c_demo' }),
      user({ id: 't_demo', role: 'teacher', name: 'Elif Hanım', email: SEED_EMAILS.teacher, center_id: 'c_demo' }),
      user({
        id: 'p_demo',
        role: 'parent',
        name: 'Ayşe Hanım',
        email: SEED_EMAILS.parent,
        center_id: 'c_demo',
        student_id: 's_demo',
        // Her iki hedef de önerilir (sometimes / not_yet), destek modeling_allowed.
        profile: buildProfile(
          {
            q_age_band: '3_4',
            q_communication: 'single_words',
            q_one_step: 'sometimes',
            q_matching: 'not_yet',
            q_counting: 'not_yet',
            q_colors: 'unknown',
            q_attention: '3_5',
          },
          now,
        ),
      }),
      // Test seed'i: demo hesaplarından erişilemez.
      user({ id: 'u_admin_other', role: 'admin', name: 'Diğer Yönetici', email: 'diger-yonetici@demo.test', center_id: 'c_other' }),
      user({ id: 't_other', role: 'teacher', name: 'Ece Hanım', email: 'diger@demo.test', center_id: 'c_other' }),
    ],
    students: [
      { id: 's_demo', label: 'Deniz', teacher_id: 't_demo', center_id: 'c_demo' },
      // Velisi yok; demoda canlı veli daveti bu öğrenciyle gösterilir.
      { id: 's_demo2', label: 'Ela', teacher_id: 't_demo', center_id: 'c_demo' },
      { id: 's_other', label: 'Test', teacher_id: 't_other', center_id: 'c_other' },
    ],
    invites: [],
    codes: [],
    code_requests: {},
    outbox: [],
    analyses: [],
    plans: [otherPlan],
    attempts: [
      {
        id: 'at_other',
        student_id: 's_other',
        plan_id: 'pl_other',
        goal_id: otherPlan.goal_id,
        goal_title: otherPlan.goal_title,
        method_id: otherPlan.method_id,
        method_title: otherPlan.method_title,
        input: 'button',
        outcome: 'assisted',
        note: null,
        observations: [],
        summary: null,
        analysis_source: 'parent',
        created_at: now,
      },
    ],
    notes: [],
    consents: [],
  };
}

let memoryDb: MockDb | null = null;

function storage(): Storage | null {
  try {
    return typeof localStorage === 'undefined' ? null : localStorage;
  } catch {
    return null;
  }
}

function load(): MockDb {
  const s = storage();
  if (!s) return (memoryDb ??= seed());
  const raw = s.getItem(STORAGE_KEY);
  if (raw) {
    try {
      const db = JSON.parse(raw) as MockDb;
      if (db.v === 4) return db;
    } catch {
      /* bozuksa yeniden kur */
    }
  }
  const db = seed();
  s.setItem(STORAGE_KEY, JSON.stringify(db));
  return db;
}

function save(db: MockDb) {
  const s = storage();
  if (s) s.setItem(STORAGE_KEY, JSON.stringify(db));
  else memoryDb = db;
}

export function resetMockDb() {
  const s = storage();
  if (s) {
    s.removeItem(STORAGE_KEY);
    s.removeItem('ols_mock_db_v3');
    s.removeItem('ols_mock_db_v2');
  }
  memoryDb = null;
}

/** Yalnız testler için: mock veritabanını doğrudan okur/değiştirir (ör. iki cihazlı oturumu taklit etmek). */
export function withMockDb<T>(fn: (db: MockDb) => T): T {
  const db = load();
  const r = fn(db);
  save(db);
  return r;
}
export type { MockDb };

const nextId = (db: MockDb, prefix: string) => `${prefix}_${(db.seq++).toString(36)}${Math.random().toString(36).slice(2, 6)}`;

function randomToken(): string {
  const bytes = new Uint8Array(32);
  if (typeof crypto !== 'undefined' && crypto.getRandomValues) crypto.getRandomValues(bytes);
  else for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

function publicOrigin(): string {
  try {
    if (typeof window !== 'undefined' && window.location?.origin && window.location.origin !== 'null') return window.location.origin;
  } catch {
    /* yok say */
  }
  return 'http://localhost:5173';
}

// ---------------------------------------------------------------- yardımcılar

class HttpError {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly message: string,
    readonly retryAfter?: number,
  ) {}
}
const fail = (status: number, code: string, message: string, retryAfter?: number): never => {
  throw new HttpError(status, code, message, retryAfter);
};
const ok = (status: number, body: unknown): TransportResponse => ({ status, body });
// Gerçekçi bekleme: istek sürerken kilitlenen düğmeler görünür olsun. Testte bekleme yok.
const DELAY = env.MODE === 'test' ? 0 : 1;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms * DELAY));
const isStr = (v: unknown): v is string => typeof v === 'string';
const obj = (v: unknown): Record<string, unknown> =>
  typeof v === 'object' && v !== null && !Array.isArray(v) ? (v as Record<string, unknown>) : fail(422, 'VALIDATION_ERROR', 'İstek gövdesi geçersiz.');

/** E-posta küçük harfe çevrilip boşlukları kırpılarak saklanır ve eşlenir. */
export const normalizeEmail = (v: string) => v.trim().toLowerCase();
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function emailField(b: Record<string, unknown>): string {
  const email = isStr(b.email) ? normalizeEmail(b.email) : '';
  if (!email || email.length > 254 || !EMAIL_RE.test(email)) fail(422, 'VALIDATION_ERROR', 'Geçerli bir e-posta adresi girin.');
  return email;
}

const unauthenticated = (): never => fail(401, 'UNAUTHENTICATED', 'Oturum süresi doldu, lütfen yeniden giriş yapın.');

function requireUser(db: MockDb): MockUser {
  const s = db.session;
  if (!s || s.expires_at < Date.now()) {
    if (s) {
      db.session = null;
      save(db);
    }
    return unauthenticated();
  }
  const u = db.users.find((x) => x.id === s.user_id);
  // Pasif öğretmen ya da çıkarılan velinin oturumu anında geçersizdir.
  if (!u || !u.active || (u.role === 'parent' && !u.student_id)) {
    db.session = null;
    save(db);
    return unauthenticated();
  }
  return u;
}

const hasConsent = (db: MockDb, userId: string) =>
  db.consents.some((c) => c.user_id === userId && c.version === KVKK.version);

function requireRole(db: MockDb, role: Role): MockUser {
  const u = requireUser(db);
  if (u.role !== role) fail(403, 'FORBIDDEN', 'Bu işlem için yetkiniz yok.');
  if (kvkkEnforce && !hasConsent(db, u.id)) fail(403, 'consent_required', 'Devam etmek için KVKK onayını vermelisiniz.');
  return u;
}

function requireParent(db: MockDb, allowIncomplete = false): MockUser & { student_id: string } {
  const p = requireRole(db, 'parent') as MockUser & { student_id: string };
  if (!allowIncomplete && !p.profile) fail(403, 'ONBOARDING_REQUIRED', 'Önce kısa tanışma formunu doldurun.');
  return p;
}

function startSession(db: MockDb, u: MockUser) {
  u.last_login_at = new Date().toISOString();
  db.session = {
    user_id: u.id,
    role: u.role,
    expires_at: Date.now() + (u.role === 'parent' ? PARENT_SESSION_MS : STAFF_SESSION_MS),
  };
}

const centerName = (db: MockDb, id: string) => db.centers.find((c) => c.id === id)?.name ?? '';

/** Adres aktif bir hesaba ya da (çıkarılmamış) veliye ait mi? */
const accountByEmail = (db: MockDb, email: string) => db.users.find((u) => u.email === email);

function sendMail(db: MockDb, mail: Omit<OutboxMail, 'created_at'>) {
  db.outbox.push({ ...mail, created_at: new Date().toISOString() });
  if (db.outbox.length > OUTBOX_LIMIT) db.outbox.splice(0, db.outbox.length - OUTBOX_LIMIT);
}

function expireInvites(db: MockDb) {
  const now = Date.now();
  for (const i of db.invites) if (i.status === 'pending' && Date.parse(i.expires_at) < now) i.status = 'expired';
}

const inviteLink = (token: string) => `${publicOrigin()}/davet/${token}`;

function publicInvite(i: MockInvite, withLink = false): Invite {
  return {
    id: i.id,
    kind: i.kind,
    email: i.email,
    student_id: i.student_id,
    status: i.status,
    created_at: i.created_at,
    expires_at: i.expires_at,
    link: withLink ? inviteLink(i.token) : null,
  };
}

/** Yeni davet: adres başka hesaptaysa 409; aynı adrese bekleyen davet iptal edilir. */
function createInvite(
  db: MockDb,
  inviter: MockUser,
  kind: InviteKind,
  email: string,
  student: MockStudent | null,
): MockInvite {
  if (accountByEmail(db, email)) fail(409, 'EMAIL_IN_USE', 'Bu adres başka bir hesapta kullanılıyor.');
  expireInvites(db);
  for (const i of db.invites) if (i.status === 'pending' && i.email === email) i.status = 'revoked';
  const now = Date.now();
  const inv: MockInvite = {
    id: nextId(db, 'inv'),
    token: randomToken(),
    kind,
    email,
    center_id: inviter.center_id,
    inviter_id: inviter.id,
    student_id: student?.id ?? null,
    status: 'pending',
    created_at: new Date(now).toISOString(),
    expires_at: new Date(now + INVITE_TTL_MS).toISOString(),
  };
  db.invites.push(inv);
  const subject =
    kind === 'parent'
      ? `${inviter.name} sizi ${student?.label ?? ''} için OneLittleStep'e davet etti`
      : kind === 'teacher'
        ? `${centerName(db, inviter.center_id)} sizi OneLittleStep'e öğretmen olarak davet etti`
        : `${centerName(db, inviter.center_id)} yönetimine davet edildiniz`;
  sendMail(db, { to: email, subject, kind: `${kind}_invite`, code: null, link: inviteLink(inv.token) });
  return inv;
}

function findPendingInvite(db: MockDb, token: string): MockInvite {
  expireInvites(db);
  const inv = db.invites.find((i) => i.token === token && i.status === 'pending');
  return inv ?? fail(404, 'INVITE_INVALID', 'Bu davet geçersiz ya da süresi dolmuş.');
}

/** Öğrencinin profili: o öğrenciye bağlı velilerin en son doldurduğu ön tanıma. */
function studentProfile(db: MockDb, studentId: string): Profile | null {
  const profiles = db.users
    .filter((p) => p.role === 'parent' && p.student_id === studentId && p.profile)
    .map((p) => p.profile as Profile)
    .sort((a, b) => Date.parse(b.completed_at) - Date.parse(a.completed_at));
  return profiles[0] ?? null;
}

function goalsFor(profile: Profile | null): Goal[] {
  return GOALS.map((g) => {
    const ans = profile?.answers[g.question_id];
    return {
      id: g.id,
      title: g.title,
      suggested: ans === 'sometimes' || ans === 'not_yet',
      support_level: ans === 'yes' ? 'verbal' : 'modeling_allowed',
    } satisfies Goal;
  });
}

const studentAttempts = (db: MockDb, studentId: string) =>
  db.attempts
    .filter((a) => a.student_id === studentId)
    .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));

const weekReport = (db: MockDb, studentId: string): WeekReport => buildWeekReport(studentAttempts(db, studentId));

const publicPlan = ({ student_id: _s, ...p }: MockPlan): Plan => p;

function teacherStudent(db: MockDb, s: MockStudent): Student {
  expireInvites(db);
  return {
    id: s.id,
    label: s.label,
    parents: db.users
      .filter((u) => u.role === 'parent' && u.student_id === s.id && u.active)
      .map((u) => ({ id: u.id, name: u.name, email: u.email })),
    invites: db.invites
      .filter((i) => i.kind === 'parent' && i.student_id === s.id && i.status === 'pending')
      .map((i) => publicInvite(i)),
    profile: studentProfile(db, s.id),
    week_report: weekReport(db, s.id),
  };
}

/** Öğretmenin kendi öğrencisi; başkasınınki 404 ile gizlenir. */
function ownStudent(db: MockDb, teacher: MockUser, id: string): MockStudent {
  const s = db.students.find((x) => x.id === id && x.teacher_id === teacher.id);
  return s ?? fail(404, 'NOT_FOUND', 'Öğrenci bulunamadı.');
}

function fileName(f: File | string | null): string {
  if (f && typeof f !== 'string') return f.name || '';
  return '';
}

// ---------------------------------------------------------------- uç noktalar

type Params = Record<string, string>;
type Handler = (db: MockDb, req: TransportRequest, params: Params) => Promise<TransportResponse> | TransportResponse;

const routes: Record<string, Handler> = {
  'GET /health': () => ok(200, { status: 'ok', mode: 'mock', demo_mode: MOCK_DEMO_MODE }),

  // ---- giriş, davet ve oturum

  'POST /auth/request-code': async (db, req) => {
    await sleep(350);
    const email = emailField(obj(req.json));
    const now = Date.now();
    const recent = (db.code_requests[email] ?? []).filter((t) => now - t < RATE_WINDOW_MS);
    if (recent.length >= RATE_MAX_CODES) {
      const retry = Math.max(1, Math.ceil((recent[0] + RATE_WINDOW_MS - now) / 1000));
      fail(429, 'RATE_LIMITED', 'Çok fazla deneme, biraz sonra tekrar deneyin.', retry);
    }
    recent.push(now);
    db.code_requests[email] = recent;
    const u = accountByEmail(db, email);
    // Kayıtlı olmayan adres belli edilmez: yanıt her durumda 202.
    if (u && u.active) {
      db.codes = db.codes.filter((c) => c.email !== email); // yeni kod eskisini geçersiz kılar
      db.codes.push({ email, code: MOCK_LOGIN_CODE, expires_at: now + CODE_TTL_MS, failures: 0, used: false });
      sendMail(db, {
        to: email,
        subject: 'OneLittleStep giriş kodunuz',
        kind: 'login_code',
        code: MOCK_LOGIN_CODE,
        link: null,
      });
    }
    save(db);
    return ok(202, { ok: true });
  },

  'POST /auth/verify-code': async (db, req) => {
    await sleep(350);
    const b = obj(req.json);
    const email = emailField(b);
    const code = isStr(b.code) ? b.code.trim() : '';
    if (!/^\d{6}$/.test(code)) fail(422, 'VALIDATION_ERROR', 'Kod 6 haneli olmalı.');
    const invalid = () => fail(401, 'INVALID_CODE', 'Kod hatalı ya da süresi dolmuş.');
    const entry = db.codes.find((c) => c.email === email);
    if (!entry || entry.used || entry.expires_at < Date.now() || entry.failures >= CODE_MAX_FAILURES) return invalid();
    if (entry.code !== code) {
      entry.failures++;
      save(db);
      return invalid();
    }
    const u = accountByEmail(db, email);
    if (!u || !u.active) return invalid();
    entry.used = true;
    startSession(db, u);
    save(db);
    return ok(200, { role: u.role, name: u.name });
  },

  'POST /auth/demo': async (db, req) => {
    if (!MOCK_DEMO_MODE) fail(404, 'NOT_FOUND', 'Bulunamadı.');
    await sleep(250);
    const account = obj(req.json).account;
    if (account !== 'admin' && account !== 'teacher' && account !== 'parent') return fail(422, 'VALIDATION_ERROR', 'Hesap geçersiz.');
    const u = accountByEmail(db, SEED_EMAILS[account]);
    if (!u || !u.active) return fail(404, 'NOT_FOUND', 'Demo hesabı bulunamadı.');
    startSession(db, u);
    save(db);
    return ok(200, { role: u.role, name: u.name });
  },

  'GET /session': (db) => {
    const u = requireUser(db);
    return ok(200, { role: u.role, name: u.name, email: u.email });
  },

  'DELETE /session': (db) => {
    requireUser(db);
    db.session = null;
    save(db);
    return ok(204, null);
  },

  'GET /invites/:token': (db, _req, { token }) => {
    const inv = findPendingInvite(db, token);
    save(db);
    const inviter = db.users.find((u) => u.id === inv.inviter_id);
    const student = inv.student_id ? db.students.find((s) => s.id === inv.student_id) : null;
    return ok(200, {
      kind: inv.kind,
      inviter_name: inviter?.name ?? centerName(db, inv.center_id),
      center_name: centerName(db, inv.center_id),
      student_label: inv.kind === 'parent' ? (student?.label ?? null) : null,
      email: inv.email,
    });
  },

  'POST /invites/:token/accept': async (db, req, { token }) => {
    await sleep(400);
    const inv = findPendingInvite(db, token);
    const raw = obj(req.json).name;
    const name = isStr(raw) ? raw.trim() : '';
    if (!name || name.length > 80) fail(422, 'VALIDATION_ERROR', 'Adınızı girin (en fazla 80 karakter).');
    if (accountByEmail(db, inv.email)) fail(409, 'EMAIL_IN_USE', 'Bu adres başka bir hesapta kullanılıyor.');
    const u = user({
      id: nextId(db, inv.kind === 'parent' ? 'p' : inv.kind === 'teacher' ? 't' : 'u'),
      role: inv.kind,
      name,
      email: inv.email,
      center_id: inv.center_id,
      student_id: inv.kind === 'parent' ? inv.student_id : null,
    });
    db.users.push(u);
    inv.status = 'accepted';
    startSession(db, u);
    save(db);
    return ok(201, { role: u.role, name: u.name });
  },

  // ---- KVKK (backend/app/consent.py)

  'GET /kvkk': () => ok(200, KVKK),

  'GET /consent': (db) => {
    const u = requireUser(db);
    return ok(200, { required: !hasConsent(db, u.id), version: KVKK.version, role: u.role });
  },

  'POST /consent': async (db, req) => {
    const u = requireUser(db);
    await sleep(300);
    const b = obj(req.json);
    if (b.aydinlatma !== true) fail(422, 'VALIDATION_ERROR', 'Aydınlatma metnini okuduğunuzu onaylamalısınız.');
    if (u.role === 'parent' && b.acik_riza !== true) fail(422, 'VALIDATION_ERROR', 'Devam etmek için açık rıza vermelisiniz.');
    if (u.role !== 'parent' && b.taahhut !== true) fail(422, 'VALIDATION_ERROR', 'Devam etmek için taahhüdü kabul etmelisiniz.');
    if (b.version !== KVKK.version)
      fail(409, 'CONSENT_VERSION_MISMATCH', 'Metin güncellendi. Lütfen sayfayı yenileyip yeniden onaylayın.');
    db.consents.push({
      user_id: u.id,
      role: u.role,
      version: KVKK.version,
      acik_riza: b.acik_riza === true,
      taahhut: b.taahhut === true,
      accepted_at: new Date().toISOString(),
    });
    save(db);
    return ok(200, { required: false });
  },

  'GET /test/outbox': (db) => ok(200, { mails: db.outbox.slice(-OUTBOX_LIMIT) }),

  // ---- yönetici

  'GET /admin/teachers': (db) => {
    const admin = requireRole(db, 'admin');
    expireInvites(db);
    const teachers: Teacher[] = db.users
      .filter((u) => u.role === 'teacher' && u.center_id === admin.center_id && u.active)
      .map((u) => ({
        id: u.id,
        name: u.name,
        email: u.email,
        student_count: db.students.filter((s) => s.teacher_id === u.id).length,
        last_login_at: u.last_login_at,
      }));
    const invites = db.invites
      .filter((i) => i.kind === 'teacher' && i.center_id === admin.center_id && i.status === 'pending')
      .map((i) => publicInvite(i));
    save(db);
    return ok(200, { center_name: centerName(db, admin.center_id), teachers, invites });
  },

  'POST /admin/invites': async (db, req) => {
    const admin = requireRole(db, 'admin');
    await sleep(400);
    const email = emailField(obj(req.json));
    const inv = createInvite(db, admin, 'teacher', email, null);
    save(db);
    return ok(201, publicInvite(inv, true));
  },

  'DELETE /admin/invites/:id': (db, _req, { id }) => {
    const admin = requireRole(db, 'admin');
    const inv = db.invites.find((i) => i.id === id && i.kind === 'teacher' && i.center_id === admin.center_id && i.status === 'pending');
    if (!inv) return fail(404, 'NOT_FOUND', 'Davet bulunamadı.');
    inv.status = 'revoked';
    save(db);
    return ok(204, null);
  },

  'DELETE /admin/teachers/:id': (db, _req, { id }) => {
    const admin = requireRole(db, 'admin');
    const t = db.users.find((u) => u.id === id && u.role === 'teacher' && u.center_id === admin.center_id && u.active);
    if (!t) return fail(404, 'NOT_FOUND', 'Öğretmen bulunamadı.');
    t.active = false; // öğrencileri işletmede kalır
    save(db);
    return ok(204, null);
  },

  // ---- veli

  'GET /parent/onboarding': (db) => {
    const p = requireParent(db, true);
    return ok(200, {
      completed: !!p.profile,
      consent_text: CONSENT_TEXT,
      questions: QUESTIONS.map(({ id, area, text, type, options }) => ({ id, area, text, type, options })),
      answers: p.profile ? { ...p.profile.answers } : null,
    });
  },

  'POST /parent/onboarding': async (db, req) => {
    await sleep(700);
    const p = requireParent(db, true);
    const b = obj(req.json);
    if (b.consent !== true) fail(422, 'VALIDATION_ERROR', 'Devam etmek için onay gerekli.');
    if (!Array.isArray(b.answers)) fail(422, 'VALIDATION_ERROR', 'Cevaplar eksik.');
    const answers: Record<string, string> = {};
    for (const item of b.answers as unknown[]) {
      const a = obj(item);
      if (!isStr(a.question_id) || !isStr(a.value)) fail(422, 'VALIDATION_ERROR', 'Cevap biçimi geçersiz.');
      answers[a.question_id as string] = a.value as string;
    }
    for (const q of QUESTIONS) {
      const v = answers[q.id];
      if (!v || !q.options.some((o) => o.value === v)) fail(422, 'VALIDATION_ERROR', 'Her soru cevaplanmalı.');
    }
    p.profile = buildProfile(answers, new Date().toISOString());
    save(db);
    return ok(200, { profile: p.profile });
  },

  'GET /parent/home': (db) => {
    const p = requireParent(db, true);
    const student = db.students.find((s) => s.id === p.student_id)!;
    const teacher = db.users.find((u) => u.id === student.teacher_id);
    const profile = studentProfile(db, student.id);
    const goals = goalsFor(profile).sort((a, b) => Number(b.suggested) - Number(a.suggested));
    const notes = db.notes
      .filter((n) => n.student_id === student.id)
      .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
    const home: ParentHome = {
      parent_name: p.name,
      student: { id: student.id, label: student.label },
      teacher_name: teacher?.name ?? '',
      center_name: centerName(db, student.center_id),
      onboarding_completed: !!p.profile,
      age_band: profile?.age_band ?? null,
      goals,
      teacher_note: notes[0] ?? null,
      week_report: weekReport(db, student.id),
    };
    return ok(200, home);
  },

  'GET /parent/attempts': (db) => {
    const p = requireParent(db);
    return ok(200, { attempts: studentAttempts(db, p.student_id) });
  },

  'GET /materials': (db) => {
    requireParent(db);
    return ok(200, { materials: MATERIALS.map(({ id, label }) => ({ id, label })) });
  },

  'POST /parent/analyses': async (db, req) => {
    const p = requireParent(db);
    const photo = req.form?.get('photo') ?? null;
    if (!photo || typeof photo === 'string') return fail(422, 'VALIDATION_ERROR', 'Fotoğraf gerekli.');
    if (!PHOTO_TYPES.includes(photo.type)) fail(415, 'PHOTO_TYPE_UNSUPPORTED', 'Yalnız JPEG, PNG veya WebP fotoğraf yükleyebilirsiniz.');
    if (photo.size > MAX_PHOTO) fail(413, 'PHOTO_TOO_LARGE', 'Fotoğraf 5 MB sınırını aşıyor.');
    await sleep(900);

    const name = fileName(photo).toLowerCase();
    const notReady = (reason_code: string, status: 'rejected' | 'manual_required') =>
      ok(200, { analysis_id: null, status, candidates: [], excluded: [], reason_code });
    if (name.startsWith('unsafe_')) return notReady('UNSAFE_OBJECT', 'rejected');
    if (name.startsWith('unknown_')) return notReady('UNKNOWN_OBJECT', 'manual_required');
    if (name.startsWith('invalid_')) return notReady('INVALID_MODEL_OUTPUT', 'manual_required');
    if (name.startsWith('timeout_')) return notReady('MODEL_UNAVAILABLE', 'manual_required');

    const open = name.startsWith('open_');
    // `gen_` adayları `safe_` ile aynıdır; fark plan isteğinde (GEN_PLANS).
    const gen = name.startsWith('gen_');
    const candidate_ids = open
      ? OPEN_DYNAMIC.map((m) => m.id)
      : name.startsWith('pair_')
        ? ['m_cup_pair']
        : ['m_cup_pair', 'm_book', 'm_bowl'];
    const excluded = open
      ? [{ id: 'size_small', label: 'Kalem' }]
      : name.startsWith('scissors_')
        ? [hazardById('h_scissors')!]
        : [];
    const analysis: MockAnalysis = {
      id: nextId(db, 'an'),
      parent_id: p.id,
      candidate_ids,
      ...(open && { dynamic: OPEN_DYNAMIC }),
      ...(gen && { gen: true }),
      created_at: new Date().toISOString(),
    };
    db.analyses.push(analysis);
    save(db);
    return ok(200, {
      analysis_id: analysis.id,
      status: 'ready',
      candidates: candidate_ids.map((id) => {
        const m = analysisMaterial(analysis, id)!;
        return { id: m.id, label: m.label };
      }),
      excluded: excluded.map(({ id, label }) => ({ id, label })),
      reason_code: null,
    });
  },

  'POST /parent/plans': async (db, req) => {
    const p = requireParent(db);
    const b = obj(req.json);
    const analysisId = b.analysis_id ?? null;
    const excludeId = b.exclude_method_id ?? null;
    const ids = b.material_ids;
    if (analysisId !== null && !isStr(analysisId)) fail(422, 'VALIDATION_ERROR', 'analysis_id geçersiz.');
    if (excludeId !== null && !isStr(excludeId)) fail(422, 'VALIDATION_ERROR', 'exclude_method_id geçersiz.');
    if (b.confirmed !== true) fail(422, 'VALIDATION_ERROR', 'Malzemeleri onaylamanız gerekiyor.');
    if (!Array.isArray(ids) || ids.length < 1 || ids.length > 3 || !ids.every(isStr) || new Set(ids).size !== ids.length)
      fail(422, 'VALIDATION_ERROR', '1–3 farklı malzeme seçin.');
    const materialIds = ids as string[];

    let materials: CatalogMaterial[];
    let gen = false;
    if (analysisId !== null) {
      const an = db.analyses.find((a) => a.id === analysisId && a.parent_id === p.id);
      gen = an?.gen === true;
    }
    // `gen_X` yalnız `gen_` analiziyle geçerli bir yöntem ID'sidir.
    const knownMethod = METHODS.some((m) => m.id === excludeId) || (gen && GEN_METHOD_IDS.includes(excludeId as string));
    if (excludeId !== null && !knownMethod) fail(422, 'VALIDATION_ERROR', 'Yöntem bulunamadı.');

    if (analysisId !== null) {
      const an = db.analyses.find((a) => a.id === analysisId && a.parent_id === p.id);
      if (!an) fail(404, 'NOT_FOUND', 'Analiz bulunamadı.');
      if (Date.now() - Date.parse(an!.created_at) > ANALYSIS_TTL_MS)
        fail(409, 'STALE_ANALYSIS', 'Fotoğraf analizinin süresi doldu.');
      if (!materialIds.every((id) => an!.candidate_ids.includes(id)))
        fail(422, 'VALIDATION_ERROR', 'Seçilen malzemeler analizde yok.');
      materials = materialIds.map((id) => analysisMaterial(an!, id)!);
    } else {
      // Elle seçim yalnız katalogdur; dinamik (`d_`) ID burada 422 döner.
      if (!materialIds.every((id) => materialById(id))) fail(422, 'VALIDATION_ERROR', 'Malzeme bulunamadı.');
      materials = materialIds.map((id) => materialById(id)!);
    }
    await sleep(800);

    if (gen) {
      // v5: Spark'ın yazdığı etkinliğin mock karşılığı; seçim kuralı çalışmaz.
      const g = excludeId === null ? GEN_PLANS[0] : excludeId === GEN_PLANS[0].method_id ? GEN_PLANS[1] : null;
      if (!g) return fail(409, 'NO_ELIGIBLE_METHOD', 'Bu malzemelerle başka uygun yöntem yok.');
      const genPlan: MockPlan = {
        id: nextId(db, 'pl'),
        student_id: p.student_id,
        goal_id: GEN_GOAL_ID,
        goal_title: goalTitle(GEN_GOAL_ID),
        goal_reason: GOAL_REASON_TEXTS.G_ONLY_ELIGIBLE,
        method_id: g.method_id,
        method_title: g.title,
        method_version: 0,
        title: g.title,
        approach: g.approach,
        based_on_note: false,
        duration_min: 5,
        support_level: 'modeling_allowed',
        reason: REASON_TEXTS[excludeId === null ? 'R_FIRST_TRY' : 'R_ALTERNATIVE'],
        materials: materials.map(({ id, label }) => ({ id, label })),
        steps: [...g.steps],
        source: 'mock',
        created_at: new Date().toISOString(),
      };
      db.plans.push(genPlan);
      save(db);
      return ok(201, publicPlan(genPlan));
    }

    const goals: GoalState[] = goalsFor(studentProfile(db, p.student_id));
    const history = studentAttempts(db, p.student_id);
    const pairs = eligiblePairs(goals, METHODS, materials, excludeId as string | null);
    const sel = selectPair(pairs, history, weekStartIso(), excludeId as string | null);
    if (!sel) {
      return fail(409, 'NO_ELIGIBLE_METHOD', excludeId ? 'Bu malzemelerle başka uygun yöntem yok.' : 'Bu malzemelerle uygun etkinlik bulamadık.');
    }

    const fault = req.headers['X-Test-Fault'];
    const source: Plan['source'] =
      fault === 'spark_timeout' || fault === 'spark_invalid' || fault === 'spark_unauthorized' ? 'fallback' : 'mock';

    const plan: MockPlan = {
      id: nextId(db, 'pl'),
      student_id: p.student_id,
      goal_id: sel.goal.id,
      goal_title: sel.goal.title,
      goal_reason: GOAL_REASON_TEXTS[sel.goal_reason_code],
      method_id: sel.method.id,
      method_title: sel.method.title,
      method_version: sel.method.version,
      title: sel.method.title,
      approach: methodApproach(sel.method),
      based_on_note: false,
      duration_min: sel.method.duration_min,
      support_level: sel.goal.support_level,
      reason: REASON_TEXTS[sel.reason_code],
      materials: materials.map(({ id, label }) => ({ id, label })),
      steps: renderSteps(sel.method, sel.slotMaterials, ACTIONS),
      source,
      created_at: new Date().toISOString(),
    };
    db.plans.push(plan);
    save(db);
    return ok(201, publicPlan(plan));
  },

  'POST /parent/attempts': async (db, req) => {
    const p = requireParent(db);
    const b = obj(req.json);
    const hasOutcome = b.outcome !== undefined && b.outcome !== null;
    const hasNote = b.note !== undefined && b.note !== null;
    if (!isStr(b.plan_id)) fail(422, 'VALIDATION_ERROR', 'plan_id gerekli.');
    if (hasOutcome === hasNote) fail(422, 'VALIDATION_ERROR', 'Ya sonuç ya da not gönderin.');
    if (hasOutcome && !['independent', 'assisted', 'not_done'].includes(b.outcome as string))
      fail(422, 'VALIDATION_ERROR', 'Sonuç değeri geçersiz.');
    const note = hasNote ? (isStr(b.note) ? b.note.trim() : '') : null;
    if (hasNote && (!note || note.length > 1000)) fail(422, 'VALIDATION_ERROR', 'Not 1–1000 karakter olmalı.');

    const plan = db.plans.find((x) => x.id === b.plan_id && x.student_id === p.student_id);
    if (!plan) return fail(404, 'NOT_FOUND', 'Plan bulunamadı.');

    const existing = db.attempts.find((a) => a.plan_id === plan.id);
    if (existing) {
      const same = hasOutcome
        ? existing.input === 'button' && existing.outcome === b.outcome
        : existing.input === 'note' && existing.note === note;
      if (same) return ok(200, existing);
      fail(409, 'ATTEMPT_ALREADY_RECORDED', 'Bu etkinlik için sonuç zaten kaydedildi.');
    }

    let attempt: MockAttempt;
    const base = {
      id: nextId(db, 'at'),
      student_id: p.student_id,
      plan_id: plan.id,
      goal_id: plan.goal_id,
      goal_title: plan.goal_title,
      method_id: plan.method_id,
      method_title: plan.method_title,
      created_at: new Date().toISOString(),
    };
    if (hasOutcome) {
      await sleep(350);
      attempt = { ...base, input: 'button', outcome: b.outcome as ButtonOutcome, note: null, observations: [], summary: null, analysis_source: 'parent' };
    } else {
      await sleep(1100);
      const fault = req.headers['X-Test-Fault'];
      if (fault === 'spark_timeout' || fault === 'spark_invalid') {
        attempt = { ...base, input: 'note', outcome: 'unclear', note, observations: [], summary: null, analysis_source: 'none' };
      } else {
        const r = mockAnalyzeNote(note!);
        attempt = { ...base, input: 'note', outcome: r.outcome, note, observations: r.observations, summary: 'Mock özet: veli notu kaydedildi.', analysis_source: 'mock' };
      }
    }
    // Eşzamanlı gönderimde tek kayıt: bekleme sonrası tekrar bak.
    const fresh = load();
    const raced = fresh.attempts.find((a) => a.plan_id === plan.id);
    if (raced) {
      const same = hasOutcome ? raced.input === 'button' && raced.outcome === b.outcome : raced.input === 'note' && raced.note === note;
      if (same) return ok(200, raced);
      fail(409, 'ATTEMPT_ALREADY_RECORDED', 'Bu etkinlik için sonuç zaten kaydedildi.');
    }
    fresh.attempts.push(attempt);
    save(fresh);
    return ok(201, attempt);
  },

  // ---- öğretmen

  'GET /teacher/dashboard': (db) => {
    const t = requireRole(db, 'teacher');
    const own = db.students.filter((s) => s.teacher_id === t.id);
    const students: Student[] = own.map((s) => teacherStudent(db, s));
    const ids = new Set(students.map((s) => s.id));
    save(db);
    return ok(200, {
      teacher_name: t.name,
      center_name: centerName(db, t.center_id),
      students,
      attempts: db.attempts
        .filter((a) => ids.has(a.student_id))
        .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)),
      notes: db.notes
        .filter((n) => ids.has(n.student_id))
        .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)),
    });
  },

  'POST /teacher/students': async (db, req) => {
    const t = requireRole(db, 'teacher');
    await sleep(350);
    const b = obj(req.json);
    const label = isStr(b.label) ? b.label.trim() : '';
    if (!label || label.length > 40) fail(422, 'VALIDATION_ERROR', 'Öğrenci adı 1–40 karakter olmalı.');
    const s: MockStudent = { id: nextId(db, 's'), label, teacher_id: t.id, center_id: t.center_id };
    db.students.push(s);
    save(db);
    return ok(201, teacherStudent(db, s));
  },

  'POST /teacher/students/:id/invites': async (db, req, { id }) => {
    const t = requireRole(db, 'teacher');
    const s = ownStudent(db, t, id);
    await sleep(400);
    const email = emailField(obj(req.json));
    const inv = createInvite(db, t, 'parent', email, s);
    save(db);
    return ok(201, publicInvite(inv, true));
  },

  'DELETE /teacher/invites/:id': (db, _req, { id }) => {
    const t = requireRole(db, 'teacher');
    const own = new Set(db.students.filter((s) => s.teacher_id === t.id).map((s) => s.id));
    const inv = db.invites.find((i) => i.id === id && i.kind === 'parent' && i.status === 'pending' && i.student_id && own.has(i.student_id));
    if (!inv) return fail(404, 'NOT_FOUND', 'Davet bulunamadı.');
    inv.status = 'revoked';
    save(db);
    return ok(204, null);
  },

  'DELETE /teacher/students/:id/parents/:parent_id': (db, _req, { id, parent_id }) => {
    const t = requireRole(db, 'teacher');
    const s = ownStudent(db, t, id);
    const idx = db.users.findIndex((u) => u.id === parent_id && u.role === 'parent' && u.student_id === s.id);
    if (idx < 0) return fail(404, 'NOT_FOUND', 'Veli bulunamadı.');
    // Velinin erişimi ve oturumları anında kapanır; adres yeniden davet edilebilir.
    db.users.splice(idx, 1);
    if (db.session?.user_id === parent_id) db.session = null;
    save(db);
    return ok(204, null);
  },

  'POST /teacher/notes': async (db, req) => {
    const t = requireRole(db, 'teacher');
    await sleep(350);
    const b = obj(req.json);
    const text = isStr(b.text) ? b.text.trim() : '';
    if (!isStr(b.student_id)) fail(422, 'VALIDATION_ERROR', 'student_id gerekli.');
    if (!text || text.length > 500) fail(422, 'VALIDATION_ERROR', 'Not 1–500 karakter olmalı.');
    const student = ownStudent(db, t, b.student_id as string);
    const note: Note = { id: nextId(db, 'n'), student_id: student.id, text, created_at: new Date().toISOString() };
    db.notes.push(note);
    save(db);
    return ok(201, note);
  },
};

/** "METHOD /a/:x/b" kalıplarını yolla eşler. */
function match(method: string, path: string): { handler: Handler; params: Params } | null {
  const exact = routes[`${method} ${path}`];
  if (exact) return { handler: exact, params: {} };
  const parts = path.split('/');
  for (const [key, handler] of Object.entries(routes)) {
    const [m, pattern] = key.split(' ');
    if (m !== method || !pattern.includes(':')) continue;
    const pp = pattern.split('/');
    if (pp.length !== parts.length) continue;
    const params: Params = {};
    let okMatch = true;
    for (let i = 0; i < pp.length; i++) {
      if (pp[i].startsWith(':')) {
        if (!parts[i]) {
          okMatch = false;
          break;
        }
        params[pp[i].slice(1)] = decodeURIComponent(parts[i]);
      } else if (pp[i] !== parts[i]) {
        okMatch = false;
        break;
      }
    }
    if (okMatch) return { handler, params };
  }
  return null;
}

export async function handle(req: TransportRequest): Promise<TransportResponse> {
  await sleep(120);
  const m = match(req.method, req.path);
  if (!m) return ok(404, { error: { code: 'NOT_FOUND', message: 'Bulunamadı.' } });
  try {
    return await m.handler(load(), req, m.params);
  } catch (e) {
    if (e instanceof HttpError)
      return { status: e.status, body: { error: { code: e.code, message: e.message } }, retryAfter: e.retryAfter };
    throw e;
  }
}
