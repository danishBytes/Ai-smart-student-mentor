import { clearSession, getSession, refreshSession } from "./auth";
import { ApiError, request } from "./http";
export { ApiError } from "./http";

export async function apiRequest<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const session = endpoint.startsWith("/api/v1/auth/") ? null : getSession();
  const send = (token?: string) => {
    const headers = new Headers(options.headers);
    if (token) headers.set("Authorization", `Bearer ${token}`);
    return request<T>(endpoint, { ...options, headers });
  };
  try { return await send(session?.access_token); }
  catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401 || !session) throw error;
    const current = getSession();
    if (!current || current.id !== session.id) throw error;
    // JWTs minted within the same second may be identical; rotation still changes the refresh token.
    const renewed = current.refresh_token !== session.refresh_token ? current : await refreshSession();
    if (!renewed || renewed.id !== session.id) throw error;
    try { return await send(renewed.access_token); }
    catch (retryError) {
      if (retryError instanceof ApiError && retryError.status === 401 &&
          getSession()?.refresh_token === renewed.refresh_token) clearSession();
      throw retryError;
    }
  }
}
