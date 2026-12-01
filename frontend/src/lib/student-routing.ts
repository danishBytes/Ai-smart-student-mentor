import { getSession, watchSession, type Session } from './auth';
import { studentApi } from './student-api';
import type { Profile } from './student-types';

export const studentDestination = (profile: Profile | null) => profile?.onboarding_status === 'completed' ? '/dashboard' : '/onboarding';
export type StudentAccess = { session: Session | null; profile?: Profile | null; loading: boolean; error?: unknown };

// Ignore late results after logout, account switches, retries and unmounts.
export function watchStudentAccess(listener: (state: StudentAccess) => void) {
  let revision = 0;
  let lastId: string | undefined;
  const stop = watchSession(async session => {
    if (session && session.id === lastId) return; // Token refresh must not reset an edited form.
    lastId = session?.id;
    const current = ++revision;
    listener({ session, loading: !!session });
    if (!session) return;
    try {
      const profile = await studentApi.profile();
      if (current === revision && getSession()?.id === session.id) listener({ session, profile, loading: false });
    } catch (error) {
      if (current === revision && getSession()?.id === session.id) listener({ session, loading: false, error });
    }
  });
  return () => { revision++; stop(); };
}
