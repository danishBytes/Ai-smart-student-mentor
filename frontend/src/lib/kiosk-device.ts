/**
 * Kiosk device identity and heartbeat.
 *
 * An administrator registers a kiosk and opens `/kiosk#device=<token>` once on that device. The token
 * is moved from the URL fragment into localStorage (device configuration, not personal data) and the
 * fragment is removed from the address bar and history. Heartbeats report operational status only:
 * never the student, their answers or audio.
 */
const KEY = 'trialshopy-kiosk-device';
export const APP_VERSION = '1.5.0';

export function captureDeviceToken(): string | null {
  try {
    const hash = new URLSearchParams(window.location.hash.slice(1));
    const fromHash = hash.get('device');
    if (fromHash && /^kd_[A-Za-z0-9_-]{20,100}$/.test(fromHash)) {
      window.localStorage.setItem(KEY, fromHash);
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    }
    return window.localStorage.getItem(KEY);
  } catch {
    return null; // storage disabled: the kiosk still works, it just is not monitored
  }
}

export interface HeartbeatState { sessionActive: boolean; language: 'en' | 'hi' }

let errors = 0;
let lastError: string | null = null;
let listening = false;
function listen() {
  if (listening) return;
  listening = true;
  window.addEventListener('error', () => { errors += 1; lastError = 'client.error'; });
  window.addEventListener('unhandledrejection', () => { errors += 1; lastError = 'client.unhandled_rejection'; });
}

export async function sendHeartbeat(token: string, state: HeartbeatState, startedAt: number): Promise<{ kiosk_idle_seconds?: number } | null> {
  const base = process.env.NEXT_PUBLIC_API_URL;
  if (!base) return null;
  listen();
  const body = {
    app_version: APP_VERSION,
    session_active: state.sessionActive,
    language: state.language,
    speech_recognition: 'SpeechRecognition' in window || 'webkitSpeechRecognition' in window,
    speech_synthesis: 'speechSynthesis' in window,
    online: navigator.onLine,
    screen: `${window.screen.width}x${window.screen.height}`,
    errors_since_last: errors,
    last_error_code: lastError,
    uptime_seconds: Math.max(0, Math.round((Date.now() - startedAt) / 1000)),
  };
  try {
    const response = await fetch(`${base.replace(/\/$/, '')}/api/v1/kiosk/heartbeat`, {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Kiosk-Token': token }, body: JSON.stringify(body),
    });
    if (!response.ok) return null;
    errors = 0; lastError = null;
    return await response.json();
  } catch {
    return null;
  }
}
