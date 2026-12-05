import { beforeEach, describe, expect, it } from 'vitest';
import type { TransportRequest } from '../api/client';
import type { Attempt } from '../api/types';
import { attemptsForStudent } from '../lib/teacher';
import { handle, MOCK_CODES, resetMockDb } from './server';
import { capitalizeTr } from './selection';
import { dynamicMaterial, safePhraseAcc } from './catalog';
import { lowerTr, mockAnalyzeNote, weekStartIso } from './rules';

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

async function loginParent() {
  const r = await call('POST', '/session', { role: 'parent', access_code: MOCK_CODES.parent });
  expect(r.status).toBe(200);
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

beforeEach(() => resetMockDb());

describe('oturum ve kayıt', () => {
  it('anonim istek 401 UNAUTHENTICATED', async () => {
    const r = await call('GET', '/parent/home');
    expect(r.status).toBe(401);
    expect(r.body.error.code).toBe('UNAUTHENTICATED');
  });

  it('hatalı kod 401 INVALID_ACCESS_CODE, hatalı davet 401 INVALID_INVITE_CODE', async () => {
    expect((await call('POST', '/session', { role: 'parent', access_code: '000000' })).body.error.code).toBe('INVALID_ACCESS_CODE');
    const r = await call('POST', '/parent/register', { invite_code: 'YANLIS', parent_name: 'Test' });
    expect(r.status).toBe(401);
    expect(r.body.error.code).toBe('INVALID_INVITE_CODE');
  });

  it('kayıt → ön tanıma zorunlu → tamamlanınca hedefler önerilir', async () => {
    const reg = await call('POST', '/parent/register', { invite_code: MOCK_CODES.invite, parent_name: 'Veli' });
    expect(reg.status).toBe(201);
    expect(reg.body.access_code).toMatch(/^\d{6}$/);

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

    // yedek kodla çıkış/giriş
    expect((await call('DELETE', '/session')).status).toBe(204);
    expect((await call('POST', '/session', { role: 'parent', access_code: reg.body.access_code })).status).toBe(200);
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
    await call('POST', '/session', { role: 'teacher', access_code: MOCK_CODES.teacher });
    const dash = (await call('GET', '/teacher/dashboard')).body;
    expect(dash.students.map((s: Body) => s.id)).toEqual(['s_demo', 's_demo2']);
    expect((await call('POST', '/teacher/notes', { student_id: 's_other', text: 'x' })).status).toBe(404);
    expect((await call('POST', '/teacher/notes', { student_id: 's_demo', text: 'Harika gidiyor' })).status).toBe(201);
    await loginParent();
    expect((await call('GET', '/parent/home')).body.teacher_note.text).toBe('Harika gidiyor');
  });

  it('ikinci öğrenci Ela: davet ELA2026, hazır velisi ve denemesi yok', async () => {
    expect(MOCK_CODES.invite2).toBe('ELA2026');
    await call('POST', '/session', { role: 'teacher', access_code: MOCK_CODES.teacher });
    const ela = (await call('GET', '/teacher/dashboard')).body.students.find((s: Body) => s.id === 's_demo2');
    expect(ela).toMatchObject({ label: 'Ela', invite_code: 'ELA2026', profile: null });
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
    expect((await call('POST', '/parent/register', { invite_code: 'ela2026', parent_name: 'Ela Annesi' })).status).toBe(201);
    const onb = await call('GET', '/parent/onboarding');
    const answers = onb.body.questions.map((q: Body) => ({ question_id: q.id, value: q.options[0].value }));
    expect((await call('POST', '/parent/onboarding', { consent: true, answers })).status).toBe(200);
    const elaPlan = (await plan((await analyze('safe_2.jpg')).body)).body;
    const a2 = await call('POST', '/parent/attempts', { plan_id: elaPlan.id, outcome: 'assisted' });
    expect(a2.body.student_id).toBe('s_demo2');
    expect((await call('GET', '/parent/attempts')).body.attempts.map((a: Body) => a.id)).toEqual([a2.body.id]);

    await call('POST', '/session', { role: 'teacher', access_code: MOCK_CODES.teacher });
    const dash = (await call('GET', '/teacher/dashboard')).body;
    expect(dash.attempts.every((a: Body) => typeof a.student_id === 'string')).toBe(true);
    expect(attemptsForStudent(dash.attempts, 's_demo').map((a) => a.id)).toEqual([a1.body.id]);
    expect(attemptsForStudent(dash.attempts, 's_demo2').map((a) => a.id)).toEqual([a2.body.id]);
    const byId = Object.fromEntries(dash.students.map((s: Body) => [s.id, s.week_report.total]));
    expect(byId).toEqual({ s_demo: 1, s_demo2: 1 });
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
