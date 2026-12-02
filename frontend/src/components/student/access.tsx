"use client";
import { useEffect, useState, type ReactNode } from 'react';
import { useRouter } from 'next/navigation';
import { studentDestination, watchStudentAccess, type StudentAccess } from '@/lib/student-routing';
import type { Profile } from '@/lib/student-types';
import { Failure } from './ui';
import { unauthenticatedDestination } from '@/lib/auth';

export function StudentGate({ destination, children }: { destination: '/dashboard' | '/onboarding'; children: (profile: Profile | null, sessionId: string) => ReactNode }) {
  const router = useRouter();
  const [state, setState] = useState<StudentAccess>({ session: null, loading: true });
  const [retry, setRetry] = useState(0);
  useEffect(() => watchStudentAccess(next => {
    setState(next);
    if (!next.session) router.replace(unauthenticatedDestination());
    else if (!next.loading && !next.error && studentDestination(next.profile ?? null) !== destination) router.replace(studentDestination(next.profile ?? null));
  }), [router, destination, retry]);
  if (state.error) return <Failure error={state.error} retry={() => setRetry(n => n + 1)} />;
  if (state.loading || !state.session || studentDestination(state.profile ?? null) !== destination) return <div role="status" className="student-loading"><span><span className="student-spinner" />Loading your learning space…</span><span className="skeleton mt-4" style={{ width: '55%' }} aria-hidden="true" /><span className="skeleton mt-2" style={{ width: '35%' }} aria-hidden="true" /></div>;
  return children(state.profile ?? null, state.session.id);
}

// Guard inside each page so layouts never drop Next.js's page segment.
// Mount content only after the session and onboarding checks pass.
export function withStudentAccess(Content: () => ReactNode) {
  return function ProtectedStudentPage() {
    return <StudentGate destination="/dashboard">{(_profile, sessionId) => <Content key={sessionId} />}</StudentGate>;
  };
}
export function StudentPageAccess({ children }: { children: ReactNode }) {
  return <StudentGate destination="/dashboard">{(_profile, sessionId) => <div key={sessionId}>{children}</div>}</StudentGate>;
}
