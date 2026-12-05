/// <reference types="node" />
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import photoSrc from './Photo.tsx?raw';
import teacherSrc from './Teacher.tsx?raw';

// Vitest CSS içe aktarımlarını boşalttığı için dosya doğrudan okunur.
const css = readFileSync(new URL('../styles.css', import.meta.url), 'utf8').replace(/\r\n/g, '\n');

/** Bir seçicinin ilk kural gövdesini döndürür (medya sorgusu dışındaki tanım). */
function rule(selector: string): string {
  const i = css.indexOf(`\n${selector} {`);
  expect(i, `${selector} kuralı bulunamadı`).toBeGreaterThanOrEqual(0);
  return css.slice(i, css.indexOf('}', i));
}

describe('sözleşme v5.3 metinleri', () => {
  it('13 Öğrencilerim: "Veliye not" altında bilgi satırı', () => {
    expect(teacherSrc).toContain(
      'Not veliye görünür. Etkinlik önerileri için adlar gizlenerek yapay zekâya da gönderilir.',
    );
    expect(teacherSrc).toMatch(/className="note-hint muted small"/);
  });

  it('06 Fotoğraf: bilgi notu v5.3 metni', () => {
    expect(photoSrc).toContain('Fotoğraf yapay zekâ ile incelenir, saklanmaz.');
    expect(photoSrc).not.toContain('OpenRouter');
  });
});

describe('13 Öğrencilerim dar ekran (390 px) taşması', () => {
  it('öğrenci ızgarasının tek sütunu kartı aşamaz', () => {
    expect(rule('.student-grid')).toMatch(/grid-template-columns:\s*minmax\(0,\s*1fr\)/);
    expect(rule('.student-grid > *')).toMatch(/min-width:\s*0/);
  });

  it('sayaçlar içeriğe göre genişlemez', () => {
    expect(rule('.counters')).toMatch(/repeat\(3,\s*minmax\(0,\s*1fr\)\)/);
  });

  it('hedef tablosu kaydırma kabı içinde kalır', () => {
    expect(rule('.table-wrap')).toMatch(/overflow-x:\s*auto/);
    expect(rule(".goal-table th[scope='row']")).toMatch(/overflow-wrap:\s*anywhere/);
  });
});
