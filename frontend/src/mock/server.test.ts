import { beforeEach, describe, expect, it } from 'vitest';
import type { TransportRequest } from '../api/client';
import type { Attempt } from '../api/types';
import { attemptsForStudent } from '../lib/teacher';
import {
  handle,
  MOCK_LOGIN_CODE,
  normalizeEmail,
  resetMockDb,
  SEED_EMAILS,
  setMockKvkkEnforce,
  withMockDb,
} from './server';
import { capitalizeTr } from './selection';
import { dynamicMaterial, GOALS_V2, safePhraseAcc } from './catalog';
import { buildWeekReport, lowerTr, mockAnalyzeNote, weekStartIso } from './rules';

type Body = Record<string, any>;

async function call(method: TransportRequest['method'], path: string, json?: unknown, headers: Record<string, string> = {}) {
  const res = await handle({ method, path, json, headers });
  return { status: res.status, body: res.body as Body };
}

async function analyze(name: string, type = 'image/jpeg', size = 10) {
  const form = new FormData();
  form.append('photo', new File([new Uint8Array(size)], name, { type }));
  const res = await handle({ method: 'POST', path: '/parent/analyses', form, headers: {} });
  return { status: res.status, body: res.body as Body };
}

async function login(email: string) {
  expect((await call('POST', '/auth/request-code', { email })).status).toBe(202);
  const r = await call('POST', '/auth/verify-code', { email, code: MOCK_LOGIN_CODE });
  expect(r.status).toBe(200);
  return r.body;
}

const loginParent = () => login(SEED_EMAILS.parent);
const loginTeacher = () => login(SEED_EMAILS.teacher);
const loginAdmin = () => login(SEED_EMAILS.admin);

async function lastMail() {
  const mails = (await call('GET', '/test/outbox')).body.mails as Body[];
  return mails[mails.length - 1];
}

const tokenOf = (link: string) => link.split('/davet/')[1];

async function completeOnboarding() {
  const onb = await call('GET', '/parent/onboarding');
  const answers = onb.body.questions.map((q: Body) => ({ question_id: q.id, value: q.options[0].value }));
  expect((await call('POST', '/parent/onboarding', { consent: true, answers })).status).toBe(200);
}

async function plan(analysis: Body, exclude: string | null = null, headers: Record<string, string> = {}) {
  return call(
    'POST',
    '/parent/plans',
    {
      analysis_id: analysis.analysis_id,
      material_ids: analysis.candidates.slice(0, 3).map((m: Body) => m.id),
      confirmed: true,
      exclude_method_id: exclude,
    },
    headers,
  );
}

// Bu dosya onay dışı davranışı sınar: backend'deki KVKK_ENFORCE=false karşılığı.
// Onay akışı kvkk.test.ts'te zorunlu kipte sınanır.
beforeEach(() => {
  resetMockDb();
  setMockKvkkEnforce(false);
});

describe('oturum ve kayıt', () => {
  it('anonim istek 401 UNAUTHENTICATED', async () => {
    const r = await call('GET', '/parent/home');
    expect(r.status).toBe(401);
    expect(r.body.error.code).toBe('UNAUTHENTICATED');
  });

  it('davetle kayıt → ön tanıma zorunlu → tamamlanınca hedefler önerilir', async () => {
    await loginTeacher();
    const inv = await call('POST', '/teacher/students/s_demo2/invites', { email: 'veli@ornek.test' });
    expect(inv.status).toBe(201);
    const acc = await call('POST', `/invites/${tokenOf(inv.body.link)}/accept`, { name: 'Veli' });
    expect(acc.status).toBe(201);
    expect(acc.body).toEqual({ role: 'parent', name: 'Veli' });

    const home = await call('GET', '/parent/home');
    expect(home.body.onboarding_completed).toBe(false);
    expect((await call('GET', '/materials')).body.error.code).toBe('ONBOARDING_REQUIRED');

    const onb = await call('GET', '/parent/onboarding');
    const answers = onb.body.questions.map((q: Body) => ({
      question_id: q.id,
      value: q.id === 'q_one_step' ? 'yes' : q.id === 'q_matching' ? 'sometimes' : q.options[q.options.length - 1].value,
    }));
    expect((await call('POST', '/parent/onboarding', { consent: false, answers })).status).toBe(422);
    expect((await call('POST', '/parent/onboarding', { consent: true, answers: answers.slice(1) })).status).toBe(422);
    const done = await call('POST', '/parent/onboarding', { consent: true, answers });
    expect(done.status).toBe(200);
    // unknown cevaplar için satır üretilmez
    expect(done.body.profile.summary).not.toContain(undefined);

    const goals = (await call('GET', '/parent/home')).body.goals as Body[];
    const instr = goals.find((g) => g.id === 'g_instruction')!;
    const match = goals.find((g) => g.id === 'g_matching')!;
    expect(instr).toMatchObject({ suggested: false, support_level: 'verbal' });
    expect(match).toMatchObject({ suggested: true, support_level: 'modeling_allowed' });
    expect(goals[0].id).toBe('g_matching'); // önerilenler önce

    // çıkış ve davetle oluşan hesapla e-posta koduyla yeniden giriş
    expect((await call('DELETE', '/session')).status).toBe(204);
    expect((await login('veli@ornek.test')).role).toBe('parent');
  });

  it('ters rol 403 FORBIDDEN', async () => {
    await loginParent();
    expect((await call('GET', '/teacher/dashboard')).body.error.code).toBe('FORBIDDEN');
  });
});

describe('fotoğraf önekleri', () => {
  beforeEach(loginParent);
  it.each([
    ['safe_1.jpg', 'ready', null, 3],
    ['image.jpg', 'ready', null, 3],
    ['scissors_1.jpg', 'ready', null, 3],
    ['pair_1.jpg', 'ready', null, 1],
    ['open_1.jpg', 'ready', null, 2],
    ['unsafe_1.jpg', 'rejected', 'UNSAFE_OBJECT', 0],
    ['unknown_1.jpg', 'manual_required', 'UNKNOWN_OBJECT', 0],
    ['invalid_1.jpg', 'manual_required', 'INVALID_MODEL_OUTPUT', 0],
    ['timeout_1.jpg', 'manual_required', 'MODEL_UNAVAILABLE', 0],
  ])('%s → %s', async (name, status, reason, count) => {
    const r = await analyze(name);
    expect(r.status).toBe(200);
    expect(r.body.status).toBe(status);
    expect(r.body.reason_code).toBe(reason);
    expect(r.body.candidates).toHaveLength(count);
    if (status !== 'ready') expect(r.body.analysis_id).toBeNull();
    if (name.startsWith('scissors_')) expect(r.body.excluded.map((h: Body) => h.id)).toEqual(['h_scissors']);
  });

  it('413 ve 415', async () => {
    expect((await analyze('a.gif', 'image/gif')).body.error.code).toBe('PHOTO_TYPE_UNSUPPORTED');
    expect((await analyze('a.jpg', 'image/jpeg', 5 * 1024 * 1024 + 1)).status).toBe(413);
  });
});

describe('bilinen durumlar ve uyarlama', () => {
  beforeEach(loginParent);

  async function record(planId: string, outcome = 'assisted') {
    const r = await call('POST', '/parent/attempts', { plan_id: planId, outcome });
    expect(r.status).toBe(201);
  }

  it('safe_ boş geçmiş → g_instruction / meth_instr_give, alternatif meth_instr_put_in', async () => {
    const an = (await analyze('safe_x.jpg')).body;
    const p = await plan(an);
    expect(p.status).toBe(201);
    expect([p.body.goal_id, p.body.method_id]).toEqual(['g_instruction', 'meth_instr_give']);
    expect(p.body.source).toBe('mock');
    expect(p.body.goal_reason).toBe('Ön tanımada önerilen alanlardan, bu hafta en az çalışılanı.');
    expect(p.body.reason).toBe('Bu hedef için ilk etkinlik; en sade yöntemle başlandı.');
    expect(p.body.steps).toEqual(['Masaya bir bardak koyun ve çocuğun dikkatini çekin.', 'Elinizi uzatıp "bardağı ver" deyin ve 5 saniye bekleyin.']);
    const alt = await plan(an, 'meth_instr_give');
    expect([alt.body.goal_id, alt.body.method_id]).toEqual(['g_instruction', 'meth_instr_put_in']);
  });

  it('safe_ 1 deneme g_instruction → g_matching / meth_match_distractor, alternatif meth_match_same', async () => {
    const an = (await analyze('safe_x.jpg')).body;
    await record((await plan(an)).body.id);
    const p = await plan(an);
    expect([p.body.goal_id, p.body.method_id]).toEqual(['g_matching', 'meth_match_distractor']);
    expect((await plan(an, 'meth_match_distractor')).body.method_id).toBe('meth_match_same');
  });

  it('pair_ boş → meth_instr_give / alternatif meth_instr_show', async () => {
    const an = (await analyze('pair_x.jpg')).body;
    expect((await plan(an)).body.method_id).toBe('meth_instr_give');
    expect((await plan(an, 'meth_instr_give')).body.method_id).toBe('meth_instr_show');
  });

  it('pair_ 1 deneme g_instruction → g_matching / meth_match_same, alternatif 409', async () => {
    const an = (await analyze('pair_x.jpg')).body;
    await record((await plan(an)).body.id);
    const p = await plan(an);
    expect([p.body.goal_id, p.body.method_id]).toEqual(['g_matching', 'meth_match_same']);
    const alt = await plan(an, 'meth_match_same');
    expect(alt.status).toBe(409);
    expect(alt.body.error.code).toBe('NO_ELIGIBLE_METHOD');
  });

  it('uyarlama örneği: give → distractor → put_in', async () => {
    const an = (await analyze('safe_x.jpg')).body;
    const seen: string[] = [];
    for (let i = 0; i < 3; i++) {
      const p = (await plan(an)).body;
      seen.push(`${p.goal_id}/${p.method_id}`);
      await record(p.id);
    }
    expect(seen).toEqual(['g_instruction/meth_instr_give', 'g_matching/meth_match_distractor', 'g_instruction/meth_instr_put_in']);
  });

  it('open_ dinamik adaylar ve excluded nesne adı', async () => {
    const an = (await analyze('open_x.jpg')).body;
    expect(an.status).toBe('ready');
    expect(an.reason_code).toBeNull();
    expect(an.candidates).toEqual([
      { id: 'd_mock_1', label: 'Oyuncak dinozor' },
      { id: 'd_mock_2', label: 'Tahta kaşık' },
    ]);
    expect(an.excluded).toEqual([{ id: 'size_small', label: 'Kalem' }]);
  });

  it('open_ boş geçmiş → g_instruction / meth_instr_give, alternatif meth_instr_show', async () => {
    const an = (await analyze('open_x.jpg')).body;
    const p = await plan(an);
    expect(p.status).toBe(201);
    expect([p.body.goal_id, p.body.method_id]).toEqual(['g_instruction', 'meth_instr_give']);
    expect(p.body.materials).toEqual(an.candidates);
    expect(p.body.steps).toEqual(['Masaya bir dinozor koyun ve çocuğun dikkatini çekin.', 'Elinizi uzatıp "dinozoru ver" deyin ve 5 saniye bekleyin.']);
    expect((await plan(an, 'meth_instr_give')).body.method_id).toBe('meth_instr_show');
  });

  it('dinamik ID elle seçim yolunda 422, başka analizde 422', async () => {
    const manual = await call('POST', '/parent/plans', { analysis_id: null, material_ids: ['d_mock_1'], confirmed: true, exclude_method_id: null });
    expect(manual.status).toBe(422);
    const safe = (await analyze('safe_x.jpg')).body;
    const other = await call('POST', '/parent/plans', { analysis_id: safe.analysis_id, material_ids: ['d_mock_1'], confirmed: true, exclude_method_id: null });
    expect(other.status).toBe(422);
  });

  it('elle seçim tek hedef → G_ONLY_ELIGIBLE, onaysız 422', async () => {
    const ok = await call('POST', '/parent/plans', { analysis_id: null, material_ids: ['m_ball'], confirmed: true, exclude_method_id: null });
    expect(ok.status).toBe(201);
    expect(ok.body.goal_id).toBe('g_instruction');
    expect(ok.body.goal_reason).toBe('Bu malzemelerle yapılabilecek alan bu.');
    const none = await call('POST', '/parent/plans', { analysis_id: null, material_ids: ['m_bowl', 'm_ball'], confirmed: false, exclude_method_id: null });
    expect(none.status).toBe(422);
  });

  it('X-Test-Fault plan → fallback', async () => {
    const an = (await analyze('safe_x.jpg')).body;
    const p = await plan(an, null, { 'X-Test-Fault': 'spark_unauthorized' });
    expect(p.body.source).toBe('fallback');
  });

  it('kalıp planı v5 alanlarını taşır: title = method_title, approach katalog eşlemesi', async () => {
    const an = (await analyze('safe_x.jpg')).body;
    const p = (await plan(an)).body;
    expect(p).toMatchObject({ method_id: 'meth_instr_give', approach: 'verbal', based_on_note: false });
    expect(p.title).toBe(p.method_title);
    await record(p.id);
    const m = (await plan(an)).body;
    expect([m.method_id, m.approach]).toEqual(['meth_match_distractor', 'choice']);
  });

  it('gen_ adayları safe_ ile aynı', async () => {
    const gen = (await analyze('gen_x.jpg')).body;
    const safe = (await analyze('safe_x.jpg')).body;
    expect(gen.status).toBe('ready');
    expect(gen.candidates).toEqual(safe.candidates);
    expect(gen.excluded).toEqual([]);
  });

  it('gen_ → sabit etkinlik "İçine, dışına", alternatif "Benim yaptığımı yap", sonra 409', async () => {
    const an = (await analyze('gen_x.jpg')).body;
    const p = await plan(an);
    expect(p.status).toBe(201);
    expect(p.body).toMatchObject({
      goal_id: 'g_concepts',
      goal_title: 'İç/dış, üst/alt kavramları',
      approach: 'play',
      method_id: 'gen_play',
      method_title: 'İçine, dışına',
      method_version: 0,
      title: 'İçine, dışına',
      duration_min: 5,
      based_on_note: false,
      source: 'mock',
    });
    expect(p.body.steps).toEqual([
      'Kaseyi masaya koyun, yanına bardağı bırakın.',
      '"Bardağı kasenin içine koy" deyin, sonra "Şimdi dışına çıkar" deyin.',
      'Her doğru hamlede birlikte alkışlayın.',
    ]);
    expect(p.body.materials).toEqual(an.candidates);

    const alt = await plan(an, 'gen_play');
    expect(alt.status).toBe(201);
    expect(alt.body).toMatchObject({ approach: 'imitation', method_id: 'gen_imitation', title: 'Benim yaptığımı yap', goal_id: 'g_concepts' });
    expect(alt.body.reason).toBe('Ebeveynin isteğiyle önceki yöntem dışarıda bırakıldı.');
    expect(alt.body.steps).toEqual(['Bardağı kasenin içine koyun ve çocuğunuza gösterin.', '"Sen de yap" deyip bardağı ona uzatın.']);

    const none = await plan(an, 'gen_imitation');
    expect(none.status).toBe(409);
    expect(none.body.error.code).toBe('NO_ELIGIBLE_METHOD');
  });

  it('gen_ yöntem ID başka analizde 422; gen_ denemesi bilinen durumları bozmaz', async () => {
    const safe = (await analyze('safe_x.jpg')).body;
    expect((await plan(safe, 'gen_play')).status).toBe(422);
    const gen = (await analyze('gen_x.jpg')).body;
    await record((await plan(gen)).body.id);
    const p = await plan(safe);
    expect([p.body.goal_id, p.body.method_id]).toEqual(['g_instruction', 'meth_instr_give']);
  });
});

describe('sonuç girişi', () => {
  beforeEach(loginParent);

  async function newPlan() {
    const an = (await analyze('safe_x.jpg')).body;
    return (await plan(an)).body.id as string;
  }

  it('düğme → parent, idempotent 200, farklı içerik 409, ikisi birden 422', async () => {
    const id = await newPlan();
    expect((await call('POST', '/parent/attempts', { plan_id: id, outcome: 'assisted', note: 'x' })).status).toBe(422);
    expect((await call('POST', '/parent/attempts', { plan_id: id })).status).toBe(422);
    const a = await call('POST', '/parent/attempts', { plan_id: id, outcome: 'assisted' });
    expect(a.status).toBe(201);
    expect(a.body.analysis_source).toBe('parent');
    const again = await call('POST', '/parent/attempts', { plan_id: id, outcome: 'assisted' });
    expect(again.status).toBe(200);
    expect(again.body.id).toBe(a.body.id);
    expect((await call('POST', '/parent/attempts', { plan_id: id, outcome: 'not_done' })).body.error.code).toBe('ATTEMPT_ALREADY_RECORDED');
    const home = (await call('GET', '/parent/home')).body;
    expect(home.week_report.total).toBe(1);
    expect(home.week_report.outcomes.assisted).toBe(1);
  });

  it.each([
    ['Kendi buldu', 'independent'],
    ['Gösterdim, sonra yaptı', 'assisted'],
    ['Yapamadı', 'not_done'],
    ['asdf qwer', 'unclear'],
  ])('not "%s" → %s', async (note, outcome) => {
    const id = await newPlan();
    const a = await call('POST', '/parent/attempts', { plan_id: id, note });
    expect(a.status).toBe(201);
    expect(a.body.outcome).toBe(outcome);
    expect(a.body.analysis_source).toBe('mock');
    expect(a.body.summary).toBe('Mock özet: veli notu kaydedildi.');
  });

  it('X-Test-Fault not → unclear / none', async () => {
    const id = await newPlan();
    const a = await call('POST', '/parent/attempts', { plan_id: id, note: 'Kendi yaptı' }, { 'X-Test-Fault': 'spark_timeout' });
    expect(a.body).toMatchObject({ outcome: 'unclear', observations: [], summary: null, analysis_source: 'none' });
  });

  it('başkasının planı 404', async () => {
    expect((await call('POST', '/parent/attempts', { plan_id: 'pl_other', outcome: 'assisted' })).status).toBe(404);
  });
});

describe('öğretmen', () => {
  it('not → veli ana sayfasında görünür', async () => {
    await loginTeacher();
    const dash = (await call('GET', '/teacher/dashboard')).body;
    expect(dash).toMatchObject({ teacher_name: 'Elif Hanım', center_name: 'Demo Rehabilitasyon Merkezi' });
    expect(dash.students.map((s: Body) => s.id)).toEqual(['s_demo', 's_demo2']);
    expect((await call('POST', '/teacher/notes', { student_id: 's_other', text: 'x' })).status).toBe(404);
    expect((await call('POST', '/teacher/notes', { student_id: 's_demo', text: 'Harika gidiyor' })).status).toBe(201);
    await loginParent();
    expect((await call('GET', '/parent/home')).body.teacher_note.text).toBe('Harika gidiyor');
  });

  it('Deniz: velisi Ayşe Hanım; Ela: velisi ve denemesi yok', async () => {
    await loginTeacher();
    const students = (await call('GET', '/teacher/dashboard')).body.students as Body[];
    const deniz = students.find((s) => s.id === 's_demo')!;
    expect(deniz.parents).toEqual([{ id: 'p_demo', name: 'Ayşe Hanım', email: 'ayse@demo.test' }]);
    expect(deniz.invites).toEqual([]);
    const ela = students.find((s) => s.id === 's_demo2')!;
    expect(ela).toMatchObject({ label: 'Ela', parents: [], invites: [], profile: null });
    expect(ela).not.toHaveProperty('invite_code');
    expect(ela.week_report.total).toBe(0);
    expect(ela.week_report.last_activity_at).toBeNull();
  });

  it('denemeler student_id taşır; Ela velisinin denemesi Deniz bloğuna karışmaz', async () => {
    // Deniz: hazır veli bir deneme kaydeder
    await loginParent();
    const deniz = (await plan((await analyze('safe_1.jpg')).body)).body;
    const a1 = await call('POST', '/parent/attempts', { plan_id: deniz.id, outcome: 'independent' });
    expect(a1.status).toBe(201);
    expect(a1.body.student_id).toBe('s_demo');
    expect((await call('GET', '/parent/attempts')).body.attempts.map((a: Body) => a.student_id)).toEqual(['s_demo']);

    // Ela: davetle yeni veli kaydolur, ön tanımayı doldurur ve bir deneme kaydeder
    await loginTeacher();
    const inv = (await call('POST', '/teacher/students/s_demo2/invites', { email: 'ela.annesi@ornek.test' })).body;
    expect((await call('POST', `/invites/${tokenOf(inv.link)}/accept`, { name: 'Ela Annesi' })).status).toBe(201);
    await completeOnboarding();
    const elaPlan = (await plan((await analyze('safe_2.jpg')).body)).body;
    const a2 = await call('POST', '/parent/attempts', { plan_id: elaPlan.id, outcome: 'assisted' });
    expect(a2.body.student_id).toBe('s_demo2');
    expect((await call('GET', '/parent/attempts')).body.attempts.map((a: Body) => a.id)).toEqual([a2.body.id]);

    await loginTeacher();
    const dash = (await call('GET', '/teacher/dashboard')).body;
    expect(dash.attempts.every((a: Body) => typeof a.student_id === 'string')).toBe(true);
    expect(attemptsForStudent(dash.attempts, 's_demo').map((a) => a.id)).toEqual([a1.body.id]);
    expect(attemptsForStudent(dash.attempts, 's_demo2').map((a) => a.id)).toEqual([a2.body.id]);
    const byId = Object.fromEntries(dash.students.map((s: Body) => [s.id, s.week_report.total]));
    expect(byId).toEqual({ s_demo: 1, s_demo2: 1 });
  });
});

describe('v4 · e-postayla kod girişi', () => {
  it('üç seed adresi 000000 ile girer; GET /session rol, ad ve e-posta döner', async () => {
    for (const [role, email] of Object.entries(SEED_EMAILS)) {
      const r = await login(email);
      expect(r.role).toBe(role);
      const s = await call('GET', '/session');
      expect(s.status).toBe(200);
      expect(s.body).toMatchObject({ role, email });
    }
  });

  it('e-posta küçük harfe çevrilip kırpılır', async () => {
    expect(normalizeEmail('  Elif@Demo.TEST ')).toBe('elif@demo.test');
    expect((await call('POST', '/auth/request-code', { email: ' ELIF@demo.test ' })).status).toBe(202);
    expect((await call('POST', '/auth/verify-code', { email: 'elif@DEMO.test', code: '000000' })).body.role).toBe('teacher');
  });

  it('kayıtlı olmayan adres: yine 202, mail yok, kod çalışmaz (401 INVALID_CODE)', async () => {
    const r = await call('POST', '/auth/request-code', { email: 'yok@ornek.test' });
    expect(r.status).toBe(202);
    expect(r.body).toEqual({ ok: true });
    expect((await call('GET', '/test/outbox')).body.mails).toEqual([]);
    const v = await call('POST', '/auth/verify-code', { email: 'yok@ornek.test', code: '000000' });
    expect(v.status).toBe(401);
    expect(v.body.error.code).toBe('INVALID_CODE');
  });

  it('kod maili outbox\'a düşer; kod tek kullanımlık', async () => {
    await call('POST', '/auth/request-code', { email: SEED_EMAILS.parent });
    expect(await lastMail()).toMatchObject({ to: 'ayse@demo.test', kind: 'login_code', code: '000000', link: null });
    expect((await call('POST', '/auth/verify-code', { email: SEED_EMAILS.parent, code: '000000' })).status).toBe(200);
    expect((await call('POST', '/auth/verify-code', { email: SEED_EMAILS.parent, code: '000000' })).body.error.code).toBe('INVALID_CODE');
  });

  it('yanlış kod 401; 5 yanlıştan sonra doğru kod da çalışmaz', async () => {
    await call('POST', '/auth/request-code', { email: SEED_EMAILS.teacher });
    for (let i = 0; i < 5; i++) {
      const r = await call('POST', '/auth/verify-code', { email: SEED_EMAILS.teacher, code: '123456' });
      expect(r.status).toBe(401);
      expect(r.body.error.code).toBe('INVALID_CODE');
    }
    expect((await call('POST', '/auth/verify-code', { email: SEED_EMAILS.teacher, code: '000000' })).status).toBe(401);
  });

  it('kod istemeden doğrulama 401; geçersiz biçim 422', async () => {
    expect((await call('POST', '/auth/verify-code', { email: SEED_EMAILS.admin, code: '000000' })).status).toBe(401);
    expect((await call('POST', '/auth/verify-code', { email: SEED_EMAILS.admin, code: '12' })).status).toBe(422);
    expect((await call('POST', '/auth/request-code', { email: 'adres-degil' })).status).toBe(422);
  });

  it('aynı adrese 15 dakikada 4. kod isteği 429 RATE_LIMITED ve Retry-After', async () => {
    for (let i = 0; i < 3; i++) expect((await call('POST', '/auth/request-code', { email: SEED_EMAILS.parent })).status).toBe(202);
    const res = await handle({ method: 'POST', path: '/auth/request-code', json: { email: SEED_EMAILS.parent }, headers: {} });
    expect(res.status).toBe(429);
    expect((res.body as Body).error.code).toBe('RATE_LIMITED');
    expect(res.retryAfter).toBeGreaterThan(0);
  });

  it('demo girişi üç hesaba oturum açar; health demo_mode true', async () => {
    expect((await call('GET', '/health')).body).toEqual({ status: 'ok', mode: 'mock', demo_mode: true });
    expect((await call('POST', '/auth/demo', { account: 'admin' })).body).toEqual({ role: 'admin', name: 'Merkez Yöneticisi' });
    expect((await call('POST', '/auth/demo', { account: 'teacher' })).body.role).toBe('teacher');
    expect((await call('POST', '/auth/demo', { account: 'parent' })).body).toEqual({ role: 'parent', name: 'Ayşe Hanım' });
    expect((await call('GET', '/parent/home')).status).toBe(200);
    expect((await call('POST', '/auth/demo', { account: 'root' })).status).toBe(422);
  });

  it('çıkış sonrası GET /session 401 UNAUTHENTICATED', async () => {
    await loginAdmin();
    expect((await call('DELETE', '/session')).status).toBe(204);
    const s = await call('GET', '/session');
    expect(s.status).toBe(401);
    expect(s.body.error.code).toBe('UNAUTHENTICATED');
  });
});

describe('v4 · davetler', () => {
  it('veli daveti: GET bilgileri, kabul → veli, davet tükenir (404 INVITE_INVALID)', async () => {
    await loginTeacher();
    const inv = await call('POST', '/teacher/students/s_demo2/invites', { email: ' Yeni.Veli@Ornek.test ' });
    expect(inv.status).toBe(201);
    expect(inv.body).toMatchObject({ kind: 'parent', email: 'yeni.veli@ornek.test', student_id: 's_demo2', status: 'pending' });
    expect(inv.body.link).toMatch(/\/davet\/[0-9a-f]{64}$/);
    expect(await lastMail()).toMatchObject({ to: 'yeni.veli@ornek.test', kind: 'parent_invite', link: inv.body.link });
    expect((await lastMail()).subject).toBe("Elif Hanım sizi Ela için OneLittleStep'e davet etti");

    // listede bekleyen davet, link null
    const ela = (await call('GET', '/teacher/dashboard')).body.students.find((s: Body) => s.id === 's_demo2');
    expect(ela.invites).toHaveLength(1);
    expect(ela.invites[0]).toMatchObject({ id: inv.body.id, link: null });

    const token = tokenOf(inv.body.link);
    const info = await call('GET', `/invites/${token}`);
    expect(info.status).toBe(200);
    expect(info.body).toEqual({
      kind: 'parent',
      inviter_name: 'Elif Hanım',
      center_name: 'Demo Rehabilitasyon Merkezi',
      student_label: 'Ela',
      email: 'yeni.veli@ornek.test',
    });
    expect((await call('POST', `/invites/${token}/accept`, { name: '' })).status).toBe(422);
    const acc = await call('POST', `/invites/${token}/accept`, { name: 'Yeni Veli' });
    expect(acc.status).toBe(201);
    expect((await call('GET', '/session')).body).toMatchObject({ role: 'parent', email: 'yeni.veli@ornek.test' });
    expect((await call('GET', '/parent/home')).body.onboarding_completed).toBe(false);

    const again = await call('GET', `/invites/${token}`);
    expect(again.status).toBe(404);
    expect(again.body.error.code).toBe('INVITE_INVALID');
    expect((await call('POST', `/invites/${token}/accept`, { name: 'X' })).body.error.code).toBe('INVITE_INVALID');
  });

  it('bilinmeyen token 404 INVITE_INVALID', async () => {
    const r = await call('GET', '/invites/yok');
    expect(r.status).toBe(404);
    expect(r.body.error.code).toBe('INVITE_INVALID');
  });

  it('başka hesaptaki adres 409 EMAIL_IN_USE', async () => {
    await loginTeacher();
    const r = await call('POST', '/teacher/students/s_demo2/invites', { email: 'ayse@demo.test' });
    expect(r.status).toBe(409);
    expect(r.body.error.code).toBe('EMAIL_IN_USE');
    await loginAdmin();
    expect((await call('POST', '/admin/invites', { email: 'elif@demo.test' })).body.error.code).toBe('EMAIL_IN_USE');
  });

  it('aynı adrese yeni davet eskisini iptal eder; iptal edilen davet 404', async () => {
    await loginTeacher();
    const a = (await call('POST', '/teacher/students/s_demo2/invites', { email: 'x@ornek.test' })).body;
    const b = (await call('POST', '/teacher/students/s_demo2/invites', { email: 'x@ornek.test' })).body;
    expect((await call('GET', `/invites/${tokenOf(a.link)}`)).status).toBe(404);
    expect((await call('GET', `/invites/${tokenOf(b.link)}`)).status).toBe(200);
    expect((await call('DELETE', `/teacher/invites/${b.id}`)).status).toBe(204);
    expect((await call('GET', `/invites/${tokenOf(b.link)}`)).body.error.code).toBe('INVITE_INVALID');
    expect((await call('DELETE', `/teacher/invites/${b.id}`)).status).toBe(404);
  });
});

describe('v4 · öğretmen: öğrenci ve veli yönetimi', () => {
  beforeEach(loginTeacher);

  it('öğrenci ekle: 201 Student, listeye girer; 1–40 karakter', async () => {
    const r = await call('POST', '/teacher/students', { label: '  Mert ' });
    expect(r.status).toBe(201);
    expect(r.body).toMatchObject({ label: 'Mert', parents: [], invites: [], profile: null });
    expect(r.body.week_report.total).toBe(0);
    const ids = (await call('GET', '/teacher/dashboard')).body.students.map((s: Body) => s.id);
    expect(ids).toEqual(['s_demo', 's_demo2', r.body.id]);
    expect((await call('POST', '/teacher/students', { label: '' })).status).toBe(422);
    expect((await call('POST', '/teacher/students', { label: 'x'.repeat(41) })).status).toBe(422);
  });

  it('veli çıkar: erişim ve oturum anında kapanır (401)', async () => {
    await loginParent();
    expect((await call('GET', '/parent/home')).status).toBe(200);
    const parentSession = withMockDb((db) => db.session);
    await loginTeacher();
    expect((await call('DELETE', '/teacher/students/s_demo/parents/p_demo')).status).toBe(204);
    // Velinin açık oturumu (başka cihaz) artık 401
    const teacherSession = withMockDb((db) => {
      const s = db.session;
      db.session = parentSession;
      return s;
    });
    expect((await call('GET', '/parent/home')).body.error.code).toBe('UNAUTHENTICATED');
    withMockDb((db) => {
      db.session = teacherSession;
    });
    const deniz = (await call('GET', '/teacher/dashboard')).body.students.find((s: Body) => s.id === 's_demo');
    expect(deniz.parents).toEqual([]);
    // Çıkarılan veli artık giriş yapamaz
    await call('POST', '/auth/request-code', { email: SEED_EMAILS.parent });
    expect((await call('POST', '/auth/verify-code', { email: SEED_EMAILS.parent, code: '000000' })).status).toBe(401);
    expect((await call('DELETE', '/teacher/students/s_demo/parents/p_demo')).status).toBe(404);
  });

  it('başka öğretmenin öğrencisi ve kayıtları 404 ile gizlenir', async () => {
    expect((await call('POST', '/teacher/students/s_other/invites', { email: 'a@ornek.test' })).status).toBe(404);
    expect((await call('DELETE', '/teacher/students/s_other/parents/p_demo')).status).toBe(404);
    const dash = (await call('GET', '/teacher/dashboard')).body;
    expect(dash.students.map((s: Body) => s.id)).not.toContain('s_other');
    expect(dash.attempts.map((a: Body) => a.id)).not.toContain('at_other');
  });

  it('yönetici uç noktaları öğretmene 403', async () => {
    expect((await call('GET', '/admin/teachers')).body.error.code).toBe('FORBIDDEN');
  });
});

describe('v4 · yönetici', () => {
  beforeEach(loginAdmin);

  it('öğretmen listesi: yalnız kendi işletmesi, öğrenci sayısı, son giriş', async () => {
    const r = await call('GET', '/admin/teachers');
    expect(r.status).toBe(200);
    expect(r.body.center_name).toBe('Demo Rehabilitasyon Merkezi');
    expect(r.body.teachers).toHaveLength(1);
    expect(r.body.teachers[0]).toMatchObject({ id: 't_demo', name: 'Elif Hanım', email: 'elif@demo.test', student_count: 2 });
    expect(r.body.teachers[0]).not.toHaveProperty('students');
    expect(r.body.invites).toEqual([]);
  });

  it('öğretmen daveti → kabul → öğretmen; bekleyen listede, iptal edilebilir', async () => {
    const inv = await call('POST', '/admin/invites', { email: 'yeni@ornek.test' });
    expect(inv.status).toBe(201);
    expect(inv.body).toMatchObject({ kind: 'teacher', student_id: null, status: 'pending' });
    expect((await lastMail()).kind).toBe('teacher_invite');
    const list = (await call('GET', '/admin/teachers')).body;
    expect(list.invites.map((i: Body) => [i.id, i.link])).toEqual([[inv.body.id, null]]);

    const info = (await call('GET', `/invites/${tokenOf(inv.body.link)}`)).body;
    expect(info).toMatchObject({ kind: 'teacher', center_name: 'Demo Rehabilitasyon Merkezi', student_label: null });
    expect((await call('POST', `/invites/${tokenOf(inv.body.link)}/accept`, { name: 'Can Bey' })).body).toEqual({ role: 'teacher', name: 'Can Bey' });
    expect((await call('GET', '/teacher/dashboard')).body.students).toEqual([]);

    await loginAdmin();
    const after = (await call('GET', '/admin/teachers')).body;
    expect(after.teachers.map((t: Body) => t.name)).toEqual(['Elif Hanım', 'Can Bey']);
    expect(after.invites).toEqual([]);

    const inv2 = (await call('POST', '/admin/invites', { email: 'iptal@ornek.test' })).body;
    expect((await call('DELETE', `/admin/invites/${inv2.id}`)).status).toBe(204);
    expect((await call('GET', '/admin/teachers')).body.invites).toEqual([]);
  });

  it('erişimi kapat: öğretmen giremez, öğrencileri işletmede kalır', async () => {
    expect((await call('DELETE', '/admin/teachers/t_demo')).status).toBe(204);
    expect((await call('GET', '/admin/teachers')).body.teachers).toEqual([]);
    await call('POST', '/auth/request-code', { email: SEED_EMAILS.teacher });
    expect((await call('POST', '/auth/verify-code', { email: SEED_EMAILS.teacher, code: '000000' })).status).toBe(401);
    // velinin erişimi sürer
    await loginParent();
    expect((await call('GET', '/parent/home')).body.student.label).toBe('Deniz');
  });

  it('pasifleştirilen öğretmenin açık oturumu 401', async () => {
    // İki cihaz: öğretmenin oturumunu sakla, yönetici pasifleştirsin, öğretmen oturumuyla devam et.
    await loginTeacher();
    const teacherSession = withMockDb((db) => db.session);
    await loginAdmin();
    expect((await call('DELETE', '/admin/teachers/t_demo')).status).toBe(204);
    withMockDb((db) => {
      db.session = teacherSession;
    });
    const r = await call('GET', '/teacher/dashboard');
    expect(r.status).toBe(401);
    expect(r.body.error.code).toBe('UNAUTHENTICATED');
    expect((await call('POST', '/auth/demo', { account: 'teacher' })).status).toBe(404);
  });

  it('başka işletmenin öğretmeni ve daveti 404; öğretmen uç noktaları 403', async () => {
    expect((await call('DELETE', '/admin/teachers/t_other')).status).toBe(404);
    expect((await call('DELETE', '/admin/invites/inv_yok')).status).toBe(404);
    expect((await call('GET', '/teacher/dashboard')).body.error.code).toBe('FORBIDDEN');
    expect((await call('GET', '/parent/home')).body.error.code).toBe('FORBIDDEN');
  });
});

describe('Son denemeler filtresi', () => {
  it('yalnız student_id eşleşenler, sıra korunur', () => {
    const mk = (id: string, student_id: string) => ({ id, student_id }) as Attempt;
    const all = [mk('a', 's_demo2'), mk('b', 's_demo'), mk('c', 's_demo2')];
    expect(attemptsForStudent(all, 's_demo2').map((a) => a.id)).toEqual(['a', 'c']);
    expect(attemptsForStudent(all, 's_demo').map((a) => a.id)).toEqual(['b']);
    expect(attemptsForStudent(all, 's_yok')).toEqual([]);
  });
});

describe('yardımcılar', () => {
  it('Türkçe büyük/küçük harf', () => {
    expect(capitalizeTr('iki bardak')).toBe('İki bardak');
    expect(capitalizeTr('"kitabı göster" deyin')).toBe('"Kitabı göster" deyin');
    expect(lowerTr('KENDİ YAPTI')).toBe('kendi yaptı');
    expect(mockAnalyzeNote('TEK BAŞINA YAPTI').outcome).toBe('independent');
    expect(mockAnalyzeNote('Yardım ettim ama istemedi').outcome).toBe('not_done');
  });

  it('dinamik malzeme: etiketler ve şüpheli belirtme hâli', () => {
    expect(dynamicMaterial('d_x', { name: 'Çorap', phrase: 'çorap', phrase_acc: 'çorabı', graspable: true, kind: 'pair' }).tags).toEqual(['graspable', 'pair']);
    expect(safePhraseAcc('kaşık', 'kaşığı')).toBe('kaşığı');
    expect(safePhraseAcc('kaşık', '')).toBe('kaşık nesnesini');
    expect(safePhraseAcc('kaşık', 'bardağı')).toBe('kaşık nesnesini');
    expect(safePhraseAcc('top', 'topuuuuuu')).toBe('top nesnesini');
  });

  it('hafta Pazartesi 00:00 İstanbul', () => {
    // 2026-12-06 Pazar 22:30 UTC = Pazartesi 01:30 İstanbul
    expect(weekStartIso(new Date('2026-12-06T22:30:00Z'))).toBe('2026-12-06T21:00:00.000Z');
    // 2026-12-06 Pazar 20:00 UTC = Pazar 23:00 İstanbul
    expect(weekStartIso(new Date('2026-12-06T20:00:00Z'))).toBe('2026-11-29T21:00:00.000Z');
  });
});

describe('v5 öğretmen raporu: hedef başlıkları katalogdan', () => {
  it('denemesi yokken eski iki hedef satırı aynı kalır', async () => {
    await loginTeacher();
    const deniz = (await call('GET', '/teacher/dashboard')).body.students.find((s: Body) => s.id === 's_demo');
    expect(deniz.week_report.by_goal.map((g: Body) => [g.goal_id, g.goal_title])).toEqual([
      ['g_instruction', 'Tek adımlı yönergeye uyma'],
      ['g_matching', 'Aynı nesneleri eşleştirme'],
    ]);
  });

  it('gen_ denemesi g_concepts satırını katalog başlığıyla ekler', async () => {
    await loginParent();
    const an = (await analyze('gen_x.jpg')).body;
    const p = (await plan(an)).body;
    expect((await call('POST', '/parent/attempts', { plan_id: p.id, outcome: 'independent' })).status).toBe(201);
    await loginTeacher();
    const deniz = (await call('GET', '/teacher/dashboard')).body.students.find((s: Body) => s.id === 's_demo');
    const rows = deniz.week_report.by_goal as Body[];
    expect(rows.map((g) => g.goal_id)).toEqual(['g_instruction', 'g_matching', 'g_concepts']);
    expect(rows[2]).toMatchObject({ goal_title: 'İç/dış, üst/alt kavramları', total: 1, independent: 1 });
  });

  it('10 hedefin hepsi katalog başlığıyla raporlanır', () => {
    const now = new Date();
    const ids = GOALS_V2.map((g) => g.id);
    const report = buildWeekReport(
      ids.map((goal_id) => ({ goal_id, outcome: 'assisted' as const, observations: [], created_at: now.toISOString() })),
      now,
    );
    expect(report.by_goal).toHaveLength(10);
    expect(report.by_goal.map((g) => [g.goal_id, g.goal_title])).toEqual(GOALS_V2.map((g) => [g.id, g.title]));
    expect(report.by_goal.every((g) => g.total === 1 && g.assisted === 1)).toBe(true);
  });
});
