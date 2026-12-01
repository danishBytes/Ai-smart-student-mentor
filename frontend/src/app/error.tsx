'use client';
import Link from 'next/link';
import { AlertTriangle } from 'lucide-react';

/** Route-level error boundary. Shows no error details: messages can contain personal data. */
export default function RouteError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return <main className="student-onboarding page-status">
    <div role="alert" className="max-w-lg space-y-4 text-center">
      <span className="mx-auto grid h-12 w-12 place-items-center rounded-xl bg-[#fef3f2] text-[#b42318]" aria-hidden="true"><AlertTriangle size={24} /></span>
      <h1 className="text-3xl font-semibold tracking-tight text-[#1b2232]">Something went wrong on this page.</h1>
      <p className="text-[#5b6578]">Your data has not been changed by this error. Try again, or go back to your workspace. If it keeps happening, contact support from the Contact page.</p>
      <div className="flex flex-wrap justify-center gap-3"><button className="student-button" onClick={reset}>Try again</button><Link className="button-secondary" href="/dashboard">Open my workspace</Link></div>
    </div>
  </main>;
}
