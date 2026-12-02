'use client';
import Link from 'next/link';
import { AlertTriangle, RotateCcw } from 'lucide-react';

/** Route-level error boundary. Shows no error details: messages can contain personal data. */
export default function RouteError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return <main className="student-onboarding page-status">
    <div role="alert" className="max-w-lg space-y-5 text-center">
      <span className="mx-auto grid h-12 w-12 place-items-center rounded-xl bg-[var(--ts-danger-soft)] text-[var(--ts-danger)] ring-1 ring-[var(--ts-danger-line)]" aria-hidden="true"><AlertTriangle size={22} /></span>
      <h1 className="text-3xl font-semibold tracking-tight">Something went wrong on this page.</h1>
      <p className="text-[var(--ink-600)]">Nothing you saved has been lost. Try again, or head back to your dashboard. If it keeps happening, let us know through the Contact page.</p>
      <div className="flex flex-wrap justify-center gap-3 pt-2"><button className="student-button" onClick={reset}><RotateCcw size={16} aria-hidden="true" />Try again</button><Link className="button-secondary" href="/dashboard">Open my dashboard</Link></div>
    </div>
  </main>;
}
