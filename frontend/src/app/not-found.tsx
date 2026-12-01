import Link from 'next/link';
import { Compass } from 'lucide-react';

export default function NotFound() {
  return <main className="student-onboarding page-status">
    <div className="max-w-lg space-y-4 text-center">
      <span className="empty-icon mx-auto grid h-12 w-12 place-items-center rounded-xl bg-[#f1edfc] text-[#5b3cc4]" aria-hidden="true"><Compass size={24} /></span>
      <p className="student-kicker justify-center">PAGE NOT FOUND</p>
      <h1 className="text-3xl font-semibold tracking-tight text-[#1b2232]">We couldn&apos;t find that page.</h1>
      <p className="text-[#5b6578]">The address may be mistyped, or the page may have moved. Shared roadmap links only work from the original QR code or link.</p>
      <div className="flex flex-wrap justify-center gap-3"><Link className="student-button" href="/">Go to the home page</Link><Link className="button-secondary" href="/dashboard">Open my workspace</Link></div>
    </div>
  </main>;
}
