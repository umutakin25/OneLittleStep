import { beforeEach, describe, expect, it } from 'vitest';
import type { AnalysisResult, Material, Plan } from '../api/types';
import { handle, resetMockDb } from '../mock/server';
import type { FlowState } from '../state/flow';
import { approachLabel, canSwitchToCatalog, catalogSwitchPatch, planRequestBody, planTitle } from './activity';

type FlowPart = Pick<FlowState, 'manual' | 'analysis' | 'selected' | 'confirmed' | 'plan'>;

async function call<T>(method: 'GET' | 'POST', path: string, json?: unknown, form?: FormData) {
  const res = await handle({ method, path, json, form, headers: {} });
  return { status: res.status, body: res.body as T };
}

async function analyzeMock(name: string): Promise<AnalysisResult> {
  const form = new FormData();
  form.append('photo', new File([new Uint8Array(10)], name, { type: 'image/jpeg' }));
  return (await call<AnalysisResult>('POST', '/parent/analyses', undefined, form)).body;
}

beforeEach(async () => {
  resetMockDb();
  expect((await call('POST', '/auth/demo', { account: 'parent' })).status).toBe(200);
  // Seed hesaplarında KVKK onayı yoktur; veli önce onay verir.
  const { body } = await call<{ version: string }>('GET', '/kvkk');
  const consent = { version: body.version, aydinlatma: true, acik_riza: true, taahhut: false };
  expect((await call('POST', '/consent', consent)).status).toBe(200);
});

describe('08 · Yanlış mı tanındı? Listeden seç', () => {
  it('bağlantı fotoğraf yolunda plandan önce görünür, plandan sonra ve elle seçimde gizlenir', () => {
    expect(canSwitchToCatalog({ manual: false, plan: null })).toBe(true);
    expect(canSwitchToCatalog({ manual: false, plan: {} as Plan })).toBe(false);
    expect(canSwitchToCatalog({ manual: true, plan: null })).toBe(false);
  });

  it('geçiş: elle seçim, analiz bırakılır, seçili adaylar ve onay temizlenir', () => {
    expect(catalogSwitchPatch()).toEqual({ manual: true, analysis: null, selected: [], confirmed: false, plan: null });
  });

  it("plan isteği analysis_id: null ve katalog ID'leriyle gider, mock 201 döner", async () => {
    const analysis = await analyzeMock('open_1.jpg');
    expect(analysis.status).toBe('ready');
    let flow: FlowPart = {
      manual: false,
      analysis,
      selected: analysis.candidates.map((m) => m.id),
      confirmed: true,
      plan: null,
    };
    // Fotoğraf yolunda istek analizin ID'siyle gider.
    expect(planRequestBody(flow).analysis_id).toBe(analysis.analysis_id);

    flow = { ...flow, ...catalogSwitchPatch() };
    expect(canSwitchToCatalog(flow)).toBe(false);
    expect(flow.selected).toEqual([]);

    const catalog = (await call<{ materials: Material[] }>('GET', '/materials')).body.materials;
    expect(catalog.length).toBeGreaterThan(0);
    expect(catalog.every((m) => m.id.startsWith('m_'))).toBe(true);
    flow = { ...flow, selected: catalog.slice(0, 2).map((m) => m.id), confirmed: true };

    const body = planRequestBody(flow);
    expect(body).toEqual({
      analysis_id: null,
      material_ids: catalog.slice(0, 2).map((m) => m.id),
      confirmed: true,
      exclude_method_id: null,
    });
    const res = await call<Plan>('POST', '/parent/plans', body);
    expect(res.status).toBe(201);
    expect(res.body.method_id).toBeTruthy();

    // "Başka yöntem dene" de analysis_id: null ile gider.
    expect(planRequestBody(flow, res.body.method_id)).toMatchObject({
      analysis_id: null,
      exclude_method_id: res.body.method_id,
    });
  });
});

describe('v5 plan kartı: başlık ve yaklaşım etiketi', () => {
  it('başlık plan.title, yoksa method_title', () => {
    expect(planTitle({ title: 'İçine, dışına', method_title: '"Ver" yönergesi' })).toBe('İçine, dışına');
    expect(planTitle({ method_title: '"Ver" yönergesi' })).toBe('"Ver" yönergesi');
    expect(planTitle({ title: '  ', method_title: '"Ver" yönergesi' })).toBe('"Ver" yönergesi');
  });

  it('beş yaklaşımın etiketi; bilinmeyen ya da eksikse null', () => {
    expect(approachLabel({ approach: 'verbal' })).toBe('Sözel yönerge');
    expect(approachLabel({ approach: 'model' })).toBe('Model olma');
    expect(approachLabel({ approach: 'choice' })).toBe('Seçim yapma');
    expect(approachLabel({ approach: 'imitation' })).toBe('Taklit');
    expect(approachLabel({ approach: 'play' })).toBe('Oyun içinde');
    expect(approachLabel({})).toBeNull();
    expect(approachLabel({ approach: 'other' as Plan['approach'] })).toBeNull();
  });
});
