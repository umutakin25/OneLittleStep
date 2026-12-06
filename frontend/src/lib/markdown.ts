// Aydınlatma metni için küçük, güvenli bir markdown ayrıştırıcısı.
// Yalnız başlık (#, ##, ###), paragraf, madde listesi (- ya da *) ve **kalın** tanınır.
// Çıktı düz veri yapısıdır; React metin olarak basar, ham HTML hiçbir zaman yorumlanmaz.

export type Inline = { text: string; bold: boolean };

export type Block =
  | { type: 'heading'; level: 1 | 2 | 3; inlines: Inline[] }
  | { type: 'paragraph'; inlines: Inline[] }
  | { type: 'list'; items: Inline[][] };

/** "**kalın** düz" → parçalar. Kapanmayan ** düz metin olarak kalır. */
export function parseInline(src: string): Inline[] {
  const out: Inline[] = [];
  let rest = src;
  while (rest) {
    const open = rest.indexOf('**');
    const close = open >= 0 ? rest.indexOf('**', open + 2) : -1;
    if (open < 0 || close < 0) {
      out.push({ text: rest, bold: false });
      break;
    }
    if (open > 0) out.push({ text: rest.slice(0, open), bold: false });
    const inner = rest.slice(open + 2, close);
    if (inner) out.push({ text: inner, bold: true });
    rest = rest.slice(close + 2);
  }
  return out;
}

const HEADING = /^(#{1,3})\s+(.*)$/;
const ITEM = /^[-*]\s+(.*)$/;

export function parseMarkdown(src: string): Block[] {
  const blocks: Block[] = [];
  let para: string[] = [];
  let list: Inline[][] | null = null;

  const flushPara = () => {
    if (para.length) blocks.push({ type: 'paragraph', inlines: parseInline(para.join(' ')) });
    para = [];
  };
  const flushList = () => {
    if (list) blocks.push({ type: 'list', items: list });
    list = null;
  };

  for (const raw of src.replace(/\r\n?/g, '\n').split('\n')) {
    const line = raw.trim();
    if (!line) {
      flushPara();
      flushList();
      continue;
    }
    const h = HEADING.exec(line);
    if (h) {
      flushPara();
      flushList();
      blocks.push({ type: 'heading', level: h[1].length as 1 | 2 | 3, inlines: parseInline(h[2]) });
      continue;
    }
    const item = ITEM.exec(line);
    if (item) {
      flushPara();
      (list ??= []).push(parseInline(item[1]));
      continue;
    }
    flushList();
    para.push(line);
  }
  flushPara();
  flushList();
  return blocks;
}
