'use client';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { BookOpen, CheckCircle2, ShieldCheck, XCircle } from 'lucide-react';
import { publicApi } from '@/lib/learner-api';
import { buttonClass, secondaryButtonClass } from '@/components/student/ui';

type Details = { learner_first_name: string; learner_type: string | null; age_band: string | null };
const TYPES: Record<string, string> = { college: 'a college or university student', school: 'a school student', self: 'an independent learner' };

export default function GuardianConsentPage() {
  const [token, setToken] = useState('');
  const [details, setDetails] = useState<Details | null>(null);
  const [state, setState] = useState<'loading' | 'ready' | 'invalid' | 'confirmed' | 'declined'>('loading');
  const [agree, setAgree] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    // The token is in the fragment so it never reaches server logs; clear it from the address bar.
    const value = new URLSearchParams(window.location.hash.slice(1)).get('token') ?? '';
    if (window.location.hash) history.replaceState(null, '', window.location.pathname);
    let active = true;
    const load = async () => {
      if (!value) { setState('invalid'); return; }
      setToken(value);
      try { const data = await publicApi.guardianDetails(value); if (active) { setDetails(data); setState('ready'); } }
      catch (err) { if (active) { setState('invalid'); setError(err instanceof Error ? err.message : ''); } }
    };
    void load();
    return () => { active = false; };
  }, []);

  async function decide(decision: boolean) {
    setBusy(true); setError('');
    try { await publicApi.guardianDecision(token, decision, agree); setState(decision ? 'confirmed' : 'declined'); }
    catch (err) { setError(err instanceof Error ? err.message : 'Something went wrong. Please try again.'); }
    finally { setBusy(false); }
  }

  const name = details?.learner_first_name || 'The learner';
  return <main className="min-h-screen bg-[var(--ts-canvas)] px-4 py-10 sm:py-16">
    <div className="mx-auto max-w-2xl">
      <Link href="/" className="mb-8 inline-flex items-center gap-3 font-bold text-[var(--ts-ink)]"><span className="icon-chip"><BookOpen size={20} /></span>Trialshopy</Link>
      <section className="student-card space-y-5">
        <p className="student-kicker"><ShieldCheck size={16} aria-hidden="true" /> PARENT OR GUARDIAN CONSENT</p>
        {state === 'loading' && <p role="status">Checking your link…</p>}
        {state === 'invalid' && <><h1 className="text-2xl font-semibold">This link cannot be used</h1><p className="text-[var(--ts-muted)]">{error || 'The link is invalid, was already used, or has expired.'} Ask the learner to send a new request from their Trialshopy profile.</p></>}
        {state === 'confirmed' && <><h1 className="flex items-center gap-3 text-2xl font-semibold"><CheckCircle2 className="text-[var(--ts-success)]" /> Thank you</h1><p className="text-[var(--ts-muted)]">You confirmed consent for {name}. The AI Mentor and sharing features are now available in their account. You can withdraw consent at any time through the contact page.</p></>}
        {state === 'declined' && <><h1 className="flex items-center gap-3 text-2xl font-semibold"><XCircle className="text-[var(--ts-danger)]" /> Not confirmed</h1><p className="text-[var(--ts-muted)]">Nothing was switched on. {name} can still use assessments and learning resources.</p></>}
        {state === 'ready' && details && <>
          <h1 className="text-2xl font-semibold">{name} asked for your consent</h1>
          <p className="text-[var(--ts-muted)]">{name} registered on Trialshopy, an AI-assisted learning platform, as {TYPES[details.learner_type ?? ''] ?? 'a learner'} under 18, and listed you as their parent or guardian.</p>
          <div className="rounded-xl border border-[var(--ts-border)] bg-[var(--ts-surface-2)] p-4 text-sm leading-6">
            <p className="font-semibold">If you agree, these features switch on:</p>
            <ul className="mt-2 list-disc space-y-1 pl-5">
              <li><strong>AI Mentor</strong>: their questions are processed by an AI model to produce answers, and the conversation is stored in their account. Answers are written in simple, age-appropriate language.</li>
              <li><strong>Sharing</strong>: they can open their roadmap on a phone with a time-limited QR link, and choose to share a progress report with a teacher or mentor.</li>
              <li><strong>Academic documents</strong>: college learners can upload evidence for staff to verify.</li>
            </ul>
            <p className="mt-3">Assessments and learning resources work without your consent. Staff see only what the learner chooses to share; access is recorded in an audit log. We never ask children for addresses, phone numbers or photos.</p>
          </div>
          <label className="flex items-start gap-3 text-sm"><input type="checkbox" className="mt-1 h-4 w-4" checked={agree} onChange={e => setAgree(e.target.checked)} />I am {name}’s parent or legal guardian, and I have read what these features do.</label>
          {error && <p role="alert" className="text-sm text-[var(--ts-danger)]">{error}</p>}
          <div className="flex flex-wrap gap-3"><button className={buttonClass} disabled={busy || !agree} onClick={() => decide(true)}>I agree</button><button className={secondaryButtonClass} disabled={busy} onClick={() => decide(false)}>I do not agree</button></div>
          <p className="text-xs text-[var(--ts-subtle)]">This link works once. See our <Link className="underline" href="/privacy">privacy notice</Link> for details.</p>
        </>}
      </section>
    </div>
  </main>;
}
