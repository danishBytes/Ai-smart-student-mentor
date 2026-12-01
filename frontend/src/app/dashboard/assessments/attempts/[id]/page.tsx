import { Suspense } from 'react';
import { StudentPageAccess } from '@/components/student/access';
import { AssessmentAttempt } from '@/components/student/assessment';

type Params = Promise<{ id: string }>;

// The route parameter is resolved inside a Suspense boundary so navigation can render instantly.
async function Resolved({ params }: { params: Params }) {
  const { id } = await params;
  return <AssessmentAttempt id={id} />;
}

export default function Page({ params }: { params: Params }) {
  return <StudentPageAccess><Suspense fallback={<p role="status" className="p-4">Loading…</p>}><Resolved params={params} /></Suspense></StudentPageAccess>;
}
