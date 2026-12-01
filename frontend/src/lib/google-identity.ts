import type { CredentialResponse, GsiButtonConfiguration, IdConfiguration } from '@react-oauth/google';

export interface IdentityClient {
  initialize(config: IdConfiguration): void;
  renderButton(element: HTMLElement, config: GsiButtonConfiguration & { locale?: string }): void;
}
type Listener = (response: CredentialResponse) => void;
type Registration = { clientId: string; listeners: Map<symbol, Listener> };
type IdentityWindow = Window & { __trialshopyIdentity?: WeakMap<IdentityClient, Registration> };

// Keep ownership for the lifetime of the SDK, including Strict Mode and Fast Refresh.
// A stable callback dispatches to the currently mounted button, never an old page.
export function subscribeGoogleIdentity(client: IdentityClient, clientId: string, listener: Listener) {
  if (!clientId) throw new Error('Google Sign-In is not configured.');
  const host = window as IdentityWindow;
  const clients = host.__trialshopyIdentity ??= new WeakMap();
  let registration = clients.get(client);
  if (registration && registration.clientId !== clientId) {
    throw new Error('Google Sign-In configuration changed. Reload the page.');
  }
  if (!registration) {
    const listeners = new Map<symbol, Listener>();
    client.initialize({ client_id: clientId, callback: response => {
      const current = Array.from(listeners.values()).at(-1);
      current?.(response);
    } });
    registration = { clientId, listeners };
    clients.set(client, registration);
  }
  const key = Symbol();
  registration.listeners.set(key, listener);
  return () => { registration.listeners.delete(key); };
}
