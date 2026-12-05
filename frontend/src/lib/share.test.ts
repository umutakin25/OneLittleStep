import { describe, expect, it, vi } from 'vitest';
import { shareLink } from './share';

const data = { title: 'One Little Step', text: 'Ela için davet bağlantısı:', url: 'http://x/davet/abc' };

describe('Bağlantıyı paylaş', () => {
  it('Web Share API varsa onu kullanır', async () => {
    const share = vi.fn().mockResolvedValue(undefined);
    const writeText = vi.fn();
    expect(await shareLink(data, { share, clipboard: { writeText } })).toBe('shared');
    expect(share).toHaveBeenCalledWith(data);
    expect(writeText).not.toHaveBeenCalled();
  });

  it('Web Share yoksa panoya kopyalar', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    expect(await shareLink(data, { clipboard: { writeText } })).toBe('copied');
    expect(writeText).toHaveBeenCalledWith('http://x/davet/abc');
  });

  it('kullanıcı iptal ederse kopyalamaz', async () => {
    const share = vi.fn().mockRejectedValue(Object.assign(new Error('x'), { name: 'AbortError' }));
    const writeText = vi.fn();
    expect(await shareLink(data, { share, clipboard: { writeText } })).toBe('cancelled');
    expect(writeText).not.toHaveBeenCalled();
  });

  it('paylaşım hata verirse panoya düşer; ikisi de yoksa failed', async () => {
    const share = vi.fn().mockRejectedValue(new Error('NotAllowed'));
    const writeText = vi.fn().mockResolvedValue(undefined);
    expect(await shareLink(data, { share, clipboard: { writeText } })).toBe('copied');
    expect(await shareLink(data, {})).toBe('failed');
  });
});
