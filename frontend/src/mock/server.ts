// Sözleşme v3.1'i tarayıcıda taklit eden mock sunucu.
// Durum kodları, hata gövdesi, dosya adı önekleri, mock not analizi ve
// deterministik seçim kuralı sözleşmeyle birebir uygulanır.
import type { TransportRequest, TransportResponse } from '../api/client';
import type {
  Attempt,
  ButtonOutcome,
  Goal,
  Note,
  ParentHome,
  Plan,
  Profile,
  Role,
  Student,
  WeekReport,
} from '../api/types';
import {
  ACTIONS,
  CONSENT_TEXT,
  dynamicMaterial,
  GOAL_REASON_TEXTS,
  GOALS,
  hazardById,
  materialById,
  MATERIALS,
  METHODS,
  QUESTIONS,
  REASON_TEXTS,
  type CatalogMaterial,
} from './catalog';

// `open_` öneki: yarı açık tanımanın sabit örneği (sözleşme v3.1).
const OPEN_DYNAMIC = [
  dynamicMaterial('d_mock_1', { name: 'Oyuncak dinozor', phrase: 'dinozor', phrase_acc: 'dinozoru', graspable: true, kind: 'none' }),
  dynamicMaterial('d_mock_2', { name: 'Tahta kaşık', phrase: 'kaşık', phrase_acc: 'kaşığı', graspable: true, kind: 'none' }),
];

/** Analizin adayını çözer: önce o analizin dinamik malzemeleri, sonra katalog. */
const analysisMaterial = (an: MockAnalysis, id: string) => an.dynamic?.find((m) => m.id === id) ?? materialById(id);
import { buildWeekReport, mockAnalyzeNote, weekStartIso } from './rules';
import { eligiblePairs, renderSteps, selectPair, type GoalState } from './selection';

const env = (import.meta as unknown as { env?: Record<string, string | undefined> }).env ?? {};
export const MOCK_CODES = {
  // backend/.env.example ile aynı varsayılanlar
  teacher: env.VITE_MOCK_TEACHER_CODE || '246810',
  parent: env.VITE_MOCK_PARENT_CODE || '135790',
  invite: env.VITE_MOCK_INVITE_CODE || 'DENIZ2026',
  invite2: env.VITE_MOCK_INVITE_CODE_2 || 'ELA2026',
};

const PARENT_SESSION_MS = 30 * 24 * 60 * 60 * 1000;
const TEACHER_SESSION_MS = 12 * 60 * 60 * 1000;
const ANALYSIS_TTL_MS = 15 * 60 * 1000;
const MAX_PHOTO = 5 * 1024 * 1024;
const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp'];

// ---------------------------------------------------------------- durum

interface MockParent {
  id: string;
  name: string;
  student_id: string;
  access_code: string;
  profile: Profile | null;
}
interface MockStudent {
  id: string;
  label: string;
  invite_code: string;
  visible: boolean;
}
interface MockAnalysis {
  id: string;
  parent_id: string;
  candidate_ids: string[];
  /** Bu analize özgü dinamik malzemeler (`d_` ID'li); yalnız bu analizde geçerlidir. */
  dynamic?: CatalogMaterial[];
  created_at: string;
}
interface MockPlan extends Plan {
  student_id: string;
}
type MockAttempt = Attempt;
interface MockDb {
  v: 2;
  seq: number;
  session: { role: Role; parent_id: string | null; expires_at: number } | null;
  students: MockStudent[];
  parents: MockParent[];
  analyses: MockAnalysis[];
  plans: MockPlan[];
  attempts: MockAttempt[];
  notes: Note[];
}

// v2: ikinci öğrenci (Ela) ve Attempt.student_id. Eski v1 kayıtları yeniden kurulur.
const STORAGE_KEY = 'ols_mock_db_v2';

function buildProfile(answers: Record<string, string>, completedAt: string): Profile {
  const summary: string[] = [];
  for (const q of QUESTIONS) {
    const v = answers[q.id];
    if (v && v !== 'unknown' && q.summary[v]) summary.push(q.summary[v]);
  }
  return { age_band: answers.q_age_band ?? null, answers: { ...answers }, summary, completed_at: completedAt };
}

function seed(): MockDb {
  const now = new Date().toISOString();
  return {
    v: 2,
    seq: 1,
    session: null,
    students: [
      { id: 's_demo', label: 'Deniz', invite_code: MOCK_CODES.invite, visible: true },
      // Hazır velisi ve denemesi yok; demoda QR ile canlı kayıt bu öğrenciyle gösterilir.
      { id: 's_demo2', label: 'Ela', invite_code: MOCK_CODES.invite2, visible: true },
      { id: 's_other', label: 'Test', invite_code: '__no_invite__', visible: false },
    ],
    parents: [
      {
        id: 'p_demo',
        name: 'Ayşe Hanım',
        student_id: 's_demo',
        access_code: MOCK_CODES.parent,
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
      },
      { id: 'p_other', name: 'Test', student_id: 's_other', access_code: '__no_code__', profile: null },
    ],
    analyses: [],
    plans: [],
    attempts: [],
    notes: [],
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
      if (db.v === 2) return db;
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
  if (s) s.removeItem(STORAGE_KEY);
  memoryDb = null;
}

const nextId = (db: MockDb, prefix: string) => `${prefix}_${(db.seq++).toString(36)}${Math.random().toString(36).slice(2, 6)}`;

// ---------------------------------------------------------------- yardımcılar

class HttpError {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly message: string,
  ) {}
}
const fail = (status: number, code: string, message: string): never => {
  throw new HttpError(status, code, message);
};
const ok = (status: number, body: unknown): TransportResponse => ({ status, body });
// Gerçekçi bekleme: istek sürerken kilitlenen düğmeler görünür olsun. Testte bekleme yok.
const DELAY = env.MODE === 'test' ? 0 : 1;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms * DELAY));
const isStr = (v: unknown): v is string => typeof v === 'string';
const obj = (v: unknown): Record<string, unknown> =>
  typeof v === 'object' && v !== null && !Array.isArray(v) ? (v as Record<string, unknown>) : fail(422, 'VALIDATION_ERROR', 'İstek gövdesi geçersiz.');

function requireSession(db: MockDb): NonNullable<MockDb['session']> {
  const s = db.session;
  if (!s || s.expires_at < Date.now()) {
    if (s) {
      db.session = null;
      save(db);
    }
    return fail(401, 'UNAUTHENTICATED', 'Oturum süresi doldu, lütfen yeniden giriş yapın.');
  }
  return s;
}

function requireParent(db: MockDb, allowIncomplete = false): MockParent {
  const s = requireSession(db);
  if (s.role !== 'parent') fail(403, 'FORBIDDEN', 'Bu işlem için yetkiniz yok.');
  const p = db.parents.find((x) => x.id === s.parent_id);
  if (!p) return fail(401, 'UNAUTHENTICATED', 'Oturum bulunamadı.');
  if (!allowIncomplete && !p.profile) fail(403, 'ONBOARDING_REQUIRED', 'Önce kısa tanışma formunu doldurun.');
  return p;
}

function requireTeacher(db: MockDb) {
  const s = requireSession(db);
  if (s.role !== 'teacher') fail(403, 'FORBIDDEN', 'Bu işlem için yetkiniz yok.');
}

/** Öğrencinin profili: o öğrenciye bağlı velilerin en son doldurduğu ön tanıma. */
function studentProfile(db: MockDb, studentId: string): Profile | null {
  const profiles = db.parents
    .filter((p) => p.student_id === studentId && p.profile)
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

function fileName(f: File | string | null): string {
  if (f && typeof f !== 'string') return f.name || '';
  return '';
}

// ---------------------------------------------------------------- uç noktalar

type Handler = (db: MockDb, req: TransportRequest) => Promise<TransportResponse> | TransportResponse;

const routes: Record<string, Handler> = {
  'GET /health': () => ok(200, { status: 'ok', mode: 'mock' }),

  'POST /session': async (db, req) => {
    await sleep(350);
    const b = obj(req.json);
    const role = b.role;
    const code = isStr(b.access_code) ? b.access_code.trim() : '';
    if (role !== 'teacher' && role !== 'parent') fail(422, 'VALIDATION_ERROR', 'Rol geçersiz.');
    if (!code) fail(422, 'VALIDATION_ERROR', 'Erişim kodu gerekli.');
    if (role === 'teacher') {
      if (code !== MOCK_CODES.teacher) fail(401, 'INVALID_ACCESS_CODE', 'Erişim kodu hatalı.');
      db.session = { role: 'teacher', parent_id: null, expires_at: Date.now() + TEACHER_SESSION_MS };
    } else {
      const p = db.parents.find((x) => x.access_code === code);
      if (!p) return fail(401, 'INVALID_ACCESS_CODE', 'Giriş kodu hatalı.');
      db.session = { role: 'parent', parent_id: p.id, expires_at: Date.now() + PARENT_SESSION_MS };
    }
    save(db);
    return ok(200, { role });
  },

  'DELETE /session': (db) => {
    requireSession(db);
    db.session = null;
    save(db);
    return ok(204, null);
  },

  'POST /parent/register': async (db, req) => {
    await sleep(400);
    const b = obj(req.json);
    const invite = isStr(b.invite_code) ? b.invite_code.trim() : '';
    const name = isStr(b.parent_name) ? b.parent_name.trim() : '';
    if (!invite) fail(422, 'VALIDATION_ERROR', 'Davet kodu gerekli.');
    if (!name || name.length > 80) fail(422, 'VALIDATION_ERROR', 'Adınızı girin (en fazla 80 karakter).');
    const student = db.students.find((s) => s.visible && s.invite_code.toLowerCase() === invite.toLowerCase());
    if (!student) return fail(401, 'INVALID_INVITE_CODE', 'Davet kodu geçersiz.');
    let code: string;
    do code = String(Math.floor(100000 + Math.random() * 900000));
    while (db.parents.some((p) => p.access_code === code));
    const parent: MockParent = { id: nextId(db, 'p'), name, student_id: student.id, access_code: code, profile: null };
    db.parents.push(parent);
    db.session = { role: 'parent', parent_id: parent.id, expires_at: Date.now() + PARENT_SESSION_MS };
    save(db);
    return ok(201, { role: 'parent', access_code: code });
  },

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
    const profile = studentProfile(db, student.id);
    const goals = goalsFor(profile).sort((a, b) => Number(b.suggested) - Number(a.suggested));
    const notes = db.notes
      .filter((n) => n.student_id === student.id)
      .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
    const home: ParentHome = {
      parent_name: p.name,
      student: { id: student.id, label: student.label },
      teacher_name: 'Elif Hanım',
      center_name: 'Demo Rehabilitasyon Merkezi',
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
    if (excludeId !== null && !METHODS.some((m) => m.id === excludeId)) fail(422, 'VALIDATION_ERROR', 'Yöntem bulunamadı.');

    let materials: CatalogMaterial[];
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

  'GET /teacher/dashboard': (db) => {
    requireTeacher(db);
    const students: Student[] = db.students
      .filter((s) => s.visible)
      .map((s) => ({
        id: s.id,
        label: s.label,
        invite_code: s.invite_code,
        profile: studentProfile(db, s.id),
        week_report: weekReport(db, s.id),
      }));
    const ids = new Set(students.map((s) => s.id));
    return ok(200, {
      teacher_name: 'Elif Hanım',
      center_name: 'Demo Rehabilitasyon Merkezi',
      students,
      attempts: db.attempts
        .filter((a) => ids.has(a.student_id))
        .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)),
      notes: db.notes
        .filter((n) => ids.has(n.student_id))
        .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)),
    });
  },

  'POST /teacher/notes': async (db, req) => {
    requireTeacher(db);
    await sleep(350);
    const b = obj(req.json);
    const text = isStr(b.text) ? b.text.trim() : '';
    if (!isStr(b.student_id)) fail(422, 'VALIDATION_ERROR', 'student_id gerekli.');
    if (!text || text.length > 500) fail(422, 'VALIDATION_ERROR', 'Not 1–500 karakter olmalı.');
    const student = db.students.find((s) => s.id === b.student_id && s.visible);
    if (!student) return fail(404, 'NOT_FOUND', 'Öğrenci bulunamadı.');
    const note: Note = { id: nextId(db, 'n'), student_id: student.id, text, created_at: new Date().toISOString() };
    db.notes.push(note);
    save(db);
    return ok(201, note);
  },
};

export async function handle(req: TransportRequest): Promise<TransportResponse> {
  await sleep(120);
  const handler = routes[`${req.method} ${req.path}`];
  if (!handler) return ok(404, { error: { code: 'NOT_FOUND', message: 'Bulunamadı.' } });
  try {
    return await handler(load(), req);
  } catch (e) {
    if (e instanceof HttpError) return ok(e.status, { error: { code: e.code, message: e.message } });
    throw e;
  }
}
