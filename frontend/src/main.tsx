import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { captureInstallPrompt } from './lib/hooks';
import { applyInitialPalette } from './state/palette';
import './styles.css';

// Test kancası: ?test_fault=spark_timeout → bu sekmede plan/not isteklerine X-Test-Fault eklenir.
try {
  const fault = new URLSearchParams(window.location.search).get('test_fault');
  if (fault !== null) {
    if (fault) sessionStorage.setItem('ols_test_fault', fault);
    else sessionStorage.removeItem('ols_test_fault');
  }
} catch {
  /* yok say */
}

applyInitialPalette();
captureInstallPrompt();

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => undefined);
  });
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
