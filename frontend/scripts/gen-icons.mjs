// PWA ikonlarını (PNG) bağımlılıksız üretir: mavi zemin, beyaz ayak izi ve adım çizgisi.
// Kullanım: npm run icons
import { deflateSync } from 'node:zlib';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..', 'public', 'icons');
mkdirSync(root, { recursive: true });

const BLUE = [0x1a, 0x9b, 0xe8];
const WHITE = [255, 255, 255];

// 48x48 tasarım alanındaki şekiller (LogoMark ile aynı).
const shapes = [
  { t: 'ellipse', cx: 22, cy: 25, rx: 7, ry: 10, rot: (-12 * Math.PI) / 180, a: 1 },
  { t: 'circle', cx: 15.5, cy: 12.5, r: 2.6, a: 1 },
  { t: 'circle', cx: 20.5, cy: 10.2, r: 2.3, a: 1 },
  { t: 'circle', cx: 25.3, cy: 10.4, r: 2, a: 1 },
  { t: 'circle', cx: 29.2, cy: 12.4, r: 1.8, a: 1 },
  { t: 'circle', cx: 32, cy: 15.6, r: 1.6, a: 1 },
  { t: 'rrect', x: 10, y: 38, w: 28, h: 3.5, r: 1.75, a: 0.9 },
  { t: 'rrect', x: 31, y: 33, w: 7, h: 3.5, r: 1.75, a: 0.6 },
];

function inside(s, x, y) {
  if (s.t === 'circle') return (x - s.cx) ** 2 + (y - s.cy) ** 2 <= s.r ** 2;
  if (s.t === 'ellipse') {
    const dx = x - s.cx;
    const dy = y - s.cy;
    const c = Math.cos(-s.rot);
    const si = Math.sin(-s.rot);
    const u = dx * c - dy * si;
    const v = dx * si + dy * c;
    return (u / s.rx) ** 2 + (v / s.ry) ** 2 <= 1;
  }
  const qx = Math.max(s.x + s.r - x, 0, x - (s.x + s.w - s.r));
  const qy = Math.max(s.y + s.r - y, 0, y - (s.y + s.h - s.r));
  return qx * qx + qy * qy <= s.r * s.r;
}

function inRoundedSquare(x, y, size, radius) {
  const qx = Math.max(radius - x, 0, x - (size - radius));
  const qy = Math.max(radius - y, 0, y - (size - radius));
  return qx * qx + qy * qy <= radius * radius;
}

/**
 * @param size piksel
 * @param opts.full maskable: zemin tüm kareyi kaplar, şekil güvenli bölgeye küçültülür
 * @param opts.corner yuvarlak köşe (0..0.5, kenara oranla)
 */
function render(size, { full = false, corner = 0.29, scale = 1 } = {}) {
  const SS = 4;
  const px = Buffer.alloc(size * size * 4);
  const s48 = (size / 48) * scale;
  const off = (size - 48 * s48) / 2;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      let bgCov = 0;
      let fg = 0;
      for (let sy = 0; sy < SS; sy++) {
        for (let sx = 0; sx < SS; sx++) {
          const X = x + (sx + 0.5) / SS;
          const Y = y + (sy + 0.5) / SS;
          const inBg = full || inRoundedSquare(X, Y, size, size * corner);
          if (!inBg) continue;
          bgCov++;
          const u = (X - off) / s48;
          const v = (Y - off) / s48;
          let a = 0;
          for (const sh of shapes) if (inside(sh, u, v)) a = Math.max(a, sh.a);
          fg += a;
        }
      }
      const n = SS * SS;
      const alpha = bgCov / n;
      const f = bgCov ? fg / bgCov : 0;
      const i = (y * size + x) * 4;
      for (let c = 0; c < 3; c++) px[i + c] = Math.round(BLUE[c] * (1 - f) + WHITE[c] * f);
      px[i + 3] = Math.round(alpha * 255);
    }
  }
  return px;
}

const CRC_TABLE = new Uint32Array(256).map((_, n) => {
  let c = n;
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});
function crc32(buf) {
  let c = 0xffffffff;
  for (const b of buf) c = CRC_TABLE[(c ^ b) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}
function chunk(type, data) {
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length);
  const td = Buffer.concat([Buffer.from(type, 'ascii'), data]);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(td));
  return Buffer.concat([len, td, crc]);
}
function png(size, rgba) {
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(size, 0);
  ihdr.writeUInt32BE(size, 4);
  ihdr[8] = 8;
  ihdr[9] = 6;
  const raw = Buffer.alloc((size * 4 + 1) * size);
  for (let y = 0; y < size; y++) {
    raw[y * (size * 4 + 1)] = 0;
    rgba.copy(raw, y * (size * 4 + 1) + 1, y * size * 4, (y + 1) * size * 4);
  }
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', ihdr),
    chunk('IDAT', deflateSync(raw, { level: 9 })),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

const out = [
  ['icon-192.png', 192, {}],
  ['icon-512.png', 512, {}],
  ['maskable-512.png', 512, { full: true, scale: 0.78 }],
  ['apple-touch-icon.png', 180, { full: true, scale: 0.86 }],
];
for (const [name, size, opts] of out) {
  writeFileSync(join(root, name), png(size, render(size, opts)));
  console.log('yazıldı', name);
}
