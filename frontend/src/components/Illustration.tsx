// Özgün, düz, sevimli illüstrasyonlar (yalın SVG). Dekoratiftir, ekran okuyucudan gizlenir.

type Kind = 'hello' | 'general' | 'communication' | 'instruction' | 'cognitive' | 'attention' | 'done' | 'camera' | 'notes';

export function areaKind(area: string): Kind {
  const a = area.toLocaleLowerCase('tr-TR');
  if (a.includes('iletişim')) return 'communication';
  if (a.includes('yönerge')) return 'instruction';
  if (a.includes('bilişsel')) return 'cognitive';
  if (a.includes('dikkat')) return 'attention';
  return 'general';
}

const Face = ({ cx, cy, r, fill }: { cx: number; cy: number; r: number; fill: string }) => (
  <g>
    <circle cx={cx} cy={cy} r={r} fill={fill} />
    <circle cx={cx - r * 0.35} cy={cy - r * 0.1} r={r * 0.09} fill="#1E2B3A" />
    <circle cx={cx + r * 0.35} cy={cy - r * 0.1} r={r * 0.09} fill="#1E2B3A" />
    <path
      d={`M ${cx - r * 0.3} ${cy + r * 0.25} Q ${cx} ${cy + r * 0.55} ${cx + r * 0.3} ${cy + r * 0.25}`}
      stroke="#1E2B3A"
      strokeWidth={r * 0.08}
      fill="none"
      strokeLinecap="round"
    />
    <circle cx={cx - r * 0.55} cy={cy + r * 0.2} r={r * 0.12} fill="#F07A6E" opacity="0.45" />
    <circle cx={cx + r * 0.55} cy={cy + r * 0.2} r={r * 0.12} fill="#F07A6E" opacity="0.45" />
  </g>
);

export function Illustration({ kind, size = 150 }: { kind: Kind; size?: number }) {
  return (
    <svg className="illustration" width={size} height={size} viewBox="0 0 160 160" aria-hidden="true" focusable="false">
      <circle cx="80" cy="84" r="66" fill="#E8F4FD" />
      {kind === 'hello' && (
        <g>
          <circle cx="126" cy="36" r="13" fill="#FFE065" />
          <rect x="34" y="92" width="40" height="46" rx="18" fill="#1A9BE8" />
          <Face cx={54} cy={74} r={22} fill="#FFD9B8" />
          <rect x="88" y="108" width="34" height="30" rx="14" fill="#F07A6E" />
          <Face cx={105} cy={94} r={17} fill="#FFE2C7" />
          <path d="M80 58 c-4-6 -13-3 -11 4 c1 4 11 10 11 10 s10-6 11-10 c2-7 -7-10 -11-4z" fill="#F07A6E" />
        </g>
      )}
      {kind === 'general' && (
        <g>
          <rect x="44" y="92" width="72" height="40" rx="10" fill="#1A9BE8" />
          <rect x="52" y="70" width="56" height="28" rx="8" fill="#82D2C5" />
          <rect x="62" y="50" width="6" height="20" rx="3" fill="#FFE065" />
          <rect x="77" y="50" width="6" height="20" rx="3" fill="#FFE065" />
          <rect x="92" y="50" width="6" height="20" rx="3" fill="#FFE065" />
          <circle cx="65" cy="45" r="4" fill="#F07A6E" />
          <circle cx="80" cy="45" r="4" fill="#F07A6E" />
          <circle cx="95" cy="45" r="4" fill="#F07A6E" />
          <circle cx="62" cy="112" r="5" fill="#FFFFFF" />
          <circle cx="80" cy="112" r="5" fill="#FFFFFF" />
          <circle cx="98" cy="112" r="5" fill="#FFFFFF" />
        </g>
      )}
      {kind === 'communication' && (
        <g>
          <path d="M30 50 h62 a12 12 0 0 1 12 12 v22 a12 12 0 0 1 -12 12 h-36 l-14 12 v-12 h-12 a12 12 0 0 1 -12 -12 v-22 a12 12 0 0 1 12 -12z" fill="#1A9BE8" />
          <circle cx="47" cy="73" r="5" fill="#FFFFFF" />
          <circle cx="62" cy="73" r="5" fill="#FFFFFF" />
          <circle cx="77" cy="73" r="5" fill="#FFFFFF" />
          <path d="M84 92 h44 a10 10 0 0 1 10 10 v16 a10 10 0 0 1 -10 10 h-6 v10 l-12 -10 h-26 a10 10 0 0 1 -10 -10 v-16 a10 10 0 0 1 10 -10z" fill="#FFE065" />
          <path d="M98 112 q8 7 16 0" stroke="#1E2B3A" strokeWidth="3" fill="none" strokeLinecap="round" />
        </g>
      )}
      {kind === 'instruction' && (
        <g>
          <circle cx="58" cy="96" r="26" fill="#EE6856" />
          <path d="M34 92 q24 -10 48 0" stroke="#FFFFFF" strokeWidth="4" fill="none" />
          <path d="M40 112 q18 -24 36 -40" stroke="#FFFFFF" strokeWidth="4" fill="none" opacity="0.8" />
          <path d="M96 118 v-36 a8 8 0 0 1 16 0 v-6 a7 7 0 0 1 14 0 v10 a7 7 0 0 1 14 0 v32 a20 20 0 0 1 -20 20 h-8 a16 16 0 0 1 -16 -20z" fill="#FFD9B8" />
          <path d="M80 60 l10 -10 M86 66 l14 -4 M74 56 l2 -14" stroke="#1A9BE8" strokeWidth="4" strokeLinecap="round" />
        </g>
      )}
      {kind === 'cognitive' && (
        <g>
          <path d="M40 46 h20 v40 a14 14 0 0 1 -14 14 h-10 a10 10 0 0 1 0 -20 h4z" fill="#1A9BE8" />
          <path d="M100 46 h20 v40 a14 14 0 0 1 -14 14 h-10 a10 10 0 0 1 0 -20 h4z" fill="#1A9BE8" />
          <rect x="40" y="52" width="20" height="5" fill="#FFFFFF" opacity="0.7" />
          <rect x="100" y="52" width="20" height="5" fill="#FFFFFF" opacity="0.7" />
          <path d="M66 74 h28" stroke="#F07A6E" strokeWidth="5" strokeLinecap="round" strokeDasharray="2 9" />
          <rect x="58" y="114" width="44" height="18" rx="9" fill="#C8DF89" />
          <circle cx="70" cy="123" r="4" fill="#FFFFFF" />
          <circle cx="90" cy="123" r="4" fill="#FFFFFF" />
        </g>
      )}
      {kind === 'attention' && (
        <g>
          <circle cx="80" cy="86" r="42" fill="#FFFFFF" stroke="#1A9BE8" strokeWidth="8" />
          <path d="M80 86 L80 60" stroke="#1E2B3A" strokeWidth="6" strokeLinecap="round" />
          <path d="M80 86 L98 96" stroke="#F07A6E" strokeWidth="6" strokeLinecap="round" />
          <circle cx="80" cy="86" r="5" fill="#1E2B3A" />
          <rect x="70" y="34" width="20" height="10" rx="4" fill="#1A9BE8" />
          <circle cx="126" cy="48" r="8" fill="#FFE065" />
        </g>
      )}
      {kind === 'done' && (
        <g>
          <circle cx="80" cy="84" r="44" fill="#1A9BE8" />
          <path d="M60 85 l14 14 l28 -30" stroke="#FFFFFF" strokeWidth="10" fill="none" strokeLinecap="round" strokeLinejoin="round" />
          <circle cx="32" cy="46" r="6" fill="#FFE065" />
          <circle cx="130" cy="52" r="5" fill="#F07A6E" />
          <circle cx="126" cy="126" r="7" fill="#82D2C5" />
        </g>
      )}
      {kind === 'camera' && (
        <g>
          <rect x="34" y="58" width="92" height="64" rx="16" fill="#1A9BE8" />
          <rect x="60" y="46" width="40" height="18" rx="7" fill="#1A9BE8" />
          <circle cx="80" cy="90" r="22" fill="#FFFFFF" />
          <circle cx="80" cy="90" r="13" fill="#E8F4FD" />
          <circle cx="112" cy="72" r="4" fill="#FFE065" />
        </g>
      )}
      {kind === 'notes' && (
        <g>
          <rect x="46" y="38" width="68" height="90" rx="12" fill="#FFFFFF" stroke="#1A9BE8" strokeWidth="5" />
          <rect x="58" y="58" width="44" height="6" rx="3" fill="#1A9BE8" />
          <rect x="58" y="74" width="36" height="6" rx="3" fill="#82D2C5" />
          <rect x="58" y="90" width="40" height="6" rx="3" fill="#FFE065" />
          <circle cx="112" cy="116" r="14" fill="#F07A6E" />
        </g>
      )}
    </svg>
  );
}
