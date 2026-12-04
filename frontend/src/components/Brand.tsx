import { APP_DISPLAY_NAME } from '../config';

/** Küçük ayak izi ve adım çizgisi. */
export function LogoMark({ size = 40 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" aria-hidden="true" focusable="false">
      <rect width="48" height="48" rx="14" fill="#1A9BE8" />
      <g fill="#FFFFFF">
        <ellipse cx="22" cy="25" rx="7" ry="10" transform="rotate(-12 22 25)" />
        <circle cx="15.5" cy="12.5" r="2.6" />
        <circle cx="20.5" cy="10.2" r="2.3" />
        <circle cx="25.3" cy="10.4" r="2" />
        <circle cx="29.2" cy="12.4" r="1.8" />
        <circle cx="32" cy="15.6" r="1.6" />
      </g>
      <rect x="10" y="38" width="28" height="3.5" rx="1.75" fill="#FFFFFF" opacity="0.9" />
      <rect x="31" y="33" width="7" height="3.5" rx="1.75" fill="#FFFFFF" opacity="0.6" />
    </svg>
  );
}

export function Brand({ size = 40 }: { size?: number }) {
  return (
    <div className="brand">
      <LogoMark size={size} />
      <span className="brand-name">{APP_DISPLAY_NAME}</span>
    </div>
  );
}
