import { useEffect, useRef } from 'react';
import { Button, ErrorText } from './ui';

/** Geri alınamaz işlemler için onay penceresi (Çıkar, Erişimi kapat). */
export function ConfirmDialog({
  title,
  message,
  confirmLabel,
  busy,
  error,
  onConfirm,
  onClose,
}: {
  title: string;
  message: string;
  confirmLabel: string;
  busy?: boolean;
  error?: string | null;
  onConfirm: () => void;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
  }, []);

  return (
    <dialog
      ref={ref}
      className="dialog"
      aria-labelledby="confirm-title"
      aria-describedby="confirm-message"
      onClose={onClose}
      onCancel={(e) => {
        if (busy) e.preventDefault();
      }}
    >
      <h2 id="confirm-title">{title}</h2>
      <p id="confirm-message">{message}</p>
      <ErrorText>{error}</ErrorText>
      <div className="dialog-actions">
        <Button variant="danger" onClick={onConfirm} busy={busy} busyLabel="İşleniyor…">
          {confirmLabel}
        </Button>
        <button type="button" className="link-btn" onClick={() => ref.current?.close()} disabled={busy}>
          Vazgeç
        </button>
      </div>
    </dialog>
  );
}
