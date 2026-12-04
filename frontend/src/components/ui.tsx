import { useRef, type ButtonHTMLAttributes, type ReactNode } from 'react';
import { PHOTO_ACCEPT } from '../config';

interface PrimaryProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  busy?: boolean;
  busyLabel?: string;
  variant?: 'primary' | 'secondary' | 'light' | 'danger';
}

/** Hap biçimli düğme. İstek sürerken kilitlenir ve durumu yazıyla gösterir. */
export function Button({ busy, busyLabel, variant = 'primary', disabled, children, className, ...rest }: PrimaryProps) {
  return (
    <button
      type="button"
      {...rest}
      className={`btn btn-${variant}${className ? ` ${className}` : ''}`}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
    >
      {busy && <span className="spinner" aria-hidden="true" />}
      <span>{busy && busyLabel ? busyLabel : children}</span>
    </button>
  );
}

export function LinkButton({ children, className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type="button" {...rest} className={`link-btn${className ? ` ${className}` : ''}`}>
      {children}
    </button>
  );
}

export function Loading({ label = 'Yükleniyor…' }: { label?: string }) {
  return (
    <div className="loading" role="status" aria-live="polite">
      <span className="spinner spinner-blue" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorText({ id, children }: { id?: string; children: ReactNode }) {
  if (!children) return null;
  return (
    <p className="error-text" id={id} role="alert">
      <span aria-hidden="true">⚠ </span>
      {children}
    </p>
  );
}

export function Notice({ tone = 'info', children }: { tone?: 'info' | 'warn'; children: ReactNode }) {
  return (
    <div className={`notice notice-${tone}`} role={tone === 'warn' ? 'alert' : 'status'}>
      {children}
    </div>
  );
}

export function Pill({ children, tone = 'blue' }: { children: ReactNode; tone?: 'blue' | 'gray' | 'coral' | 'outline' }) {
  return <span className={`pill pill-${tone}`}>{children}</span>;
}

/**
 * İki ayrı dosya girişi: kamera (capture) ve galeri (capture yok).
 * capture bazı Android tarayıcılarında galeriyi kapattığı için ayrı tutulur.
 */
export function usePhotoInputs(onFile: (file: File) => void) {
  const cameraRef = useRef<HTMLInputElement>(null);
  const galleryRef = useRef<HTMLInputElement>(null);
  const handle = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    e.target.value = '';
    if (f) onFile(f);
  };
  const inputs = (
    <>
      <input
        ref={cameraRef}
        type="file"
        accept={PHOTO_ACCEPT}
        capture="environment"
        className="visually-hidden"
        tabIndex={-1}
        aria-hidden="true"
        data-testid="camera-input"
        onChange={handle}
      />
      <input
        ref={galleryRef}
        type="file"
        accept={PHOTO_ACCEPT}
        className="visually-hidden"
        tabIndex={-1}
        aria-hidden="true"
        data-testid="gallery-input"
        onChange={handle}
      />
    </>
  );
  return {
    inputs,
    openCamera: () => cameraRef.current?.click(),
    openGallery: () => galleryRef.current?.click(),
  };
}
