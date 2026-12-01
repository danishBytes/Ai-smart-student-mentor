import { request } from "./http";

export interface AuthUser {
  id: string;
  full_name: string;
  // Provisioned staff sign in with a username and may have no email address.
  email: string | null;
  role?: string;
  username?: string | null;
  must_change_password?: boolean;
  permissions?: string[];
}
export const STAFF_ROLES = ['faculty', 'admin', 'super_admin'];
export const isStaff = (user?: Pick<AuthUser, 'role'> | null) => STAFF_ROLES.includes(user?.role ?? '');
/** Where a freshly signed-in account should land. */
export function homeFor(user: AuthUser) {
  if (!isStaff(user)) return '/dashboard';
  return user.must_change_password ? '/staff/change-password' : '/admin';
}
export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  user: AuthUser;
}
export interface Session extends LoginResponse {
  id: string;
  persistent: boolean;
}
const KEY = "trialshopy.session";
const EVENT = "trialshopy:session";
const keys = [KEY, "access_token", "refresh_token", "user"];
let refreshing: { id: string; promise: Promise<Session | null> } | null = null;
let loggingOut: Promise<void> | null = null;
let signedOut = false;
export function unauthenticatedDestination() { return signedOut ? '/' : '/login'; }
export function updateSessionUser(user: AuthUser) {
  const session = getSession();
  if (session?.user.id === user.id) persist({ ...session, user: { ...session.user, ...user } });
}

function removeStored() {
  for (const storage of [window.localStorage, window.sessionStorage]) {
    for (const key of keys) storage.removeItem(key);
  }
}
function notify() { window.dispatchEvent(new Event(EVENT)); }
export function clearSession() {
  if (typeof window === "undefined") return;
  removeStored();
  notify();
}
function valid(value: Session): boolean {
  return !!value && typeof value.id === "string" && typeof value.persistent === "boolean" &&
    typeof value.access_token === "string" && !!value.access_token &&
    typeof value.refresh_token === "string" && !!value.refresh_token &&
    !!value.user && typeof value.user.id === "string" &&
    typeof value.user.full_name === "string" && (typeof value.user.email === "string" || value.user.email === null);
}
export function getSession(): Session | null {
  if (typeof window === "undefined") return null;
  try {
    const local = window.localStorage.getItem(KEY);
    const temporary = window.sessionStorage.getItem(KEY);
    // Ambiguous or legacy token-only sessions require a fresh login.
    if (local && temporary) { clearSession(); return null; }
    const raw = local || temporary;
    if (!raw) {
      if ([window.localStorage, window.sessionStorage].some(s => keys.slice(1).some(k => s.getItem(k)))) clearSession();
      return null;
    }
    const session: Session = JSON.parse(raw);
    if (!valid(session) || session.persistent !== !!local) { clearSession(); return null; }
    return session;
  } catch {
    try { clearSession(); } catch { /* Storage may be disabled. */ }
    return null;
  }
}
function persist(session: Session) {
  removeStored();
  try {
    (session.persistent ? window.localStorage : window.sessionStorage).setItem(KEY, JSON.stringify(session));
  } finally { notify(); }
}
export function saveSession(data: LoginResponse, persistent = false) {
  signedOut = false;
  const session = { ...data, id: crypto.randomUUID(), persistent };
  if (!valid(session)) throw new Error("Invalid authentication response");
  persist(session);
  return session;
}
function expiresAt(token: string): number {
  try {
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return typeof payload.exp === "number" ? payload.exp * 1000 : 0;
  } catch { return 0; }
}
export function refreshSession(): Promise<Session | null> {
  const session = getSession();
  if (!session || loggingOut) return Promise.resolve(null);
  if (refreshing?.id === session.id) return refreshing.promise;
  const promise = (async () => {
    try {
      const tokens = await request<{ access_token: string; refresh_token: string }>("/api/v1/auth/refresh", {
        method: "POST", body: JSON.stringify({ refresh_token: session.refresh_token }),
        signal: AbortSignal.timeout(15000),
      });
      if (getSession()?.id !== session.id) return null;
      const renewed = { ...session, access_token: tokens.access_token, refresh_token: tokens.refresh_token };
      if (!valid(renewed) || expiresAt(renewed.access_token) <= Date.now()) throw new Error("Invalid refresh response");
      persist(renewed);
      return renewed;
    } catch {
      if (getSession()?.id === session.id) clearSession();
      return null;
    } finally {
      if (refreshing?.id === session.id) refreshing = null;
    }
  })();
  refreshing = { id: session.id, promise };
  return promise;
}
export async function validateSession() {
  const session = getSession();
  if (!session || loggingOut) return null;
  return expiresAt(session.access_token) <= Date.now() + 5000 ? refreshSession() : session;
}
// Both mounted consumers use the same session and expiry lifecycle.
export function watchSession(listener: (session: Session | null) => void) {
  let disposed = false;
  let revision = 0;
  let timer: ReturnType<typeof setTimeout>;
  const update = async () => {
    const currentRevision = ++revision;
    const session = await validateSession();
    if (disposed || currentRevision !== revision) return;
    clearTimeout(timer);
    listener(session);
    if (session) timer = setTimeout(update, Math.min(2147483647, Math.max(1000, expiresAt(session.access_token) - Date.now() - 5000)));
  };
  const storage = (event: StorageEvent) => { if (!event.key || keys.includes(event.key)) void update(); };
  window.addEventListener(EVENT, update);
  window.addEventListener("storage", storage);
  window.addEventListener("focus", update);
  void update();
  return () => {
    disposed = true;
    clearTimeout(timer);
    window.removeEventListener(EVENT, update);
    window.removeEventListener("storage", storage);
    window.removeEventListener("focus", update);
  };
}
export function logout(): Promise<void> {
  if (loggingOut) return loggingOut;
  signedOut = true;
  const original = getSession();
  loggingOut = (async () => {
    // Yield before cleanup, including when no session exists.
    await Promise.resolve();
    if (refreshing) await refreshing.promise;
    const session = getSession();
    try {
      if (session && session.id === original?.id) await request("/api/v1/auth/logout", {
        method: "POST", body: JSON.stringify({ refresh_token: session.refresh_token }),
        signal: AbortSignal.timeout(15000),
      });
    } catch { /* Local logout still succeeds if the server is unavailable. */ }
    finally {
      loggingOut = null;
      if (getSession()?.id === original?.id) clearSession();
    }
  })();
  return loggingOut;
}
