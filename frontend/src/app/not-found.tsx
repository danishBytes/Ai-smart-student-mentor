import Link from 'next/link';
import { ArrowLeft, Compass } from 'lucide-react';

export default function NotFound() {
  return <main className="student-onboarding page-status">
    <div className="max-w-lg space-y-5 text-center">
      <p className="font-[var(--font-display)] text-[96px] italic leading-none text-[var(--brand-300)]" aria-hidden="true" style={{ fontFamily: 'var(--font-display)' }}>404</p>
      <span className="empty-icon mx-auto !h-12 !w-12" aria-hidden="true"><Compass size={22} /></span>
      <h1 className="text-3xl font-semibold tracking-tight">We couldn&apos;t find that page.</h1>
      <p className="text-[var(--ink-600)]">The address may be mistyped, or the page may have moved. Shared roadmap links only work from the original QR code or link.</p>
      <div className="flex flex-wrap justify-center gap-3 pt-2"><Link className="student-button" href="/"><ArrowLeft size={16} aria-hidden="true" />Go to the home page</Link><Link className="button-secondary" href="/dashboard">Open my dashboard</Link></div>
    </div>
  </main>;
}
