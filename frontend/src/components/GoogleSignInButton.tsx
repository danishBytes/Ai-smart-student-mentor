'use client';

import { useEffect, useRef } from 'react';
import { useGoogleOAuth, type CredentialResponse, type GsiButtonConfiguration } from '@react-oauth/google';
import { subscribeGoogleIdentity, type IdentityClient } from '@/lib/google-identity';

type Props = Pick<GsiButtonConfiguration, 'type' | 'theme' | 'size' | 'shape' | 'text' | 'width'> & {
  onSuccess: (response: CredentialResponse) => void;
  onError: () => void;
};

export function GoogleSignInButton({ onSuccess, onError, type = 'standard', theme = 'outline', size = 'large', shape, text, width }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const handlers = useRef({ onSuccess, onError });
  const { clientId, locale, scriptLoadedSuccessfully } = useGoogleOAuth();
  useEffect(() => { handlers.current = { onSuccess, onError }; }, [onSuccess, onError]);
  useEffect(() => {
    if (!scriptLoadedSuccessfully || !container.current) return;
    const client = (window as Window & { google?: { accounts?: { id?: IdentityClient } } }).google?.accounts?.id;
    if (!client) { handlers.current.onError(); return; }
    const element = container.current;
    let unsubscribe: (() => void) | undefined;
    try {
      unsubscribe = subscribeGoogleIdentity(client, clientId, response => {
        if (response.credential) handlers.current.onSuccess(response);
        else handlers.current.onError();
      });
      client.renderButton(element, { type, theme, size, shape, text, width, locale });
    } catch {
      unsubscribe?.();
      handlers.current.onError();
    }
    return () => { unsubscribe?.(); element.replaceChildren(); };
  }, [clientId, locale, scriptLoadedSuccessfully, type, theme, size, shape, text, width]);
  return <div ref={container} style={{ minHeight: size === 'large' ? 40 : size === 'medium' ? 32 : 20 }} />;
}
