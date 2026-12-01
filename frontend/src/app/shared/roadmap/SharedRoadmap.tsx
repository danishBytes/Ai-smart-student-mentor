"use client";
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { BookOpen, Download, CheckCircle2, Circle, Clock } from 'lucide-react';
import { downloadSharedRoadmap, sharedRoadmap } from '@/lib/campus-api';
import { errorMessage } from '@/lib/student-api';

/** Allowlisted public view: no ids, skill levels, private notes or account details. */
type SharedMilestone = {
  position: number; title: string; kind: string; status: string; skills: string[]; why: string;
  resources: { id: string; title: string; url: string; progress: { percent: number; status: string } }[];
  estimated_effort_minutes: number | null; scheduled_start_week: number | null; scheduled_end_week: number | null;
};
type SharedPlan = { title: string; version: number; status: string; created_on: string; review_on: string | null; target_role: string | null; milestones: SharedMilestone[] };
type Shared = { student_first_name: string | null; plan_reference: string; expires_at: string; is_current_version: boolean; roadmap: SharedPlan; notice: string };
const label = (value: string) => value.replaceAll('_', ' ');

export default function SharedRoadmap() {
  const [state, setState] = useState<{ loading: boolean; data?: Shared; error?: string }>({ loading: true });
  const [token, setToken] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let request = 0;
    const open = (initial: boolean) => {
      // The token lives in the URL fragment, which is never sent to servers or in Referer headers.
      const value = new URLSearchParams(window.location.hash.slice(1)).get('t') ?? '';
      if (!value && !initial) return; // our own fragment removal below
      // Remove it from the address bar and session history so it is not copied, bookmarked or captured
      // by page analytics or error reports. The link itself (from the QR code) still works until it expires.
      if (value) window.history.replaceState(null, '', window.location.pathname);
      const id = ++request;
      setState({ loading: true });
      Promise.resolve().then(() => {
        if (!value) throw new Error('This link is incomplete. Scan the QR code again.');
        setToken(value);
        return sharedRoadmap<Shared>(value);
      }).then(data => { if (id === request) setState({ loading: false, data }); },
        error => { if (id === request) setState({ loading: false, error: error instanceof Error && !('status' in error) ? error.message : 'This link is invalid, expired or revoked. Ask for a new QR code.' }); });
    };
    // Opening another shared link in the same tab only changes the fragment, so listen for it.
    const onHash = () => open(false);
    window.addEventListener('hashchange', onHash);
    open(true);
    return () => { request = -1; window.removeEventListener('hashchange', onHash); };
  }, []);
  const data = state.data;
  return <main className="shared-roadmap">
    <header><span className="brand-mark"><BookOpen size={20} /></span><strong>Trialshopy</strong><span className="text-sm text-slate-500">Shared roadmap</span></header>
    {!data && <h1 className="text-2xl font-semibold">{state.loading ? 'Opening a shared roadmap' : 'This roadmap link cannot be opened'}</h1>}
    {state.loading && <p role="status" className="student-loading"><span><span className="student-spinner" />Opening the shared roadmap…</span></p>}
    {state.error && <div role="alert" className="failure"><div className="space-y-2"><p>{state.error}</p><p className="text-sm">Shared links expire and can be revoked by the student at any time. Only the student can create a new one.</p><Link className="link-button" href="/login">Sign in to Trialshopy</Link></div></div>}
    {data && <>
      <section className="space-y-2"><p className="student-kicker">{data.student_first_name ? `${data.student_first_name}’s plan` : 'Learning plan'} · {data.plan_reference}</p><h1 className="text-2xl font-semibold">{data.roadmap.title}</h1><p className="text-sm text-slate-600">Version {data.roadmap.version} · {label(data.roadmap.status)}{data.roadmap.review_on ? ` · Review on ${data.roadmap.review_on}` : ''}</p>{!data.is_current_version && <p className="rounded-lg bg-amber-50 p-3 text-sm">A newer version of this plan exists. This is the version that was shared.</p>}<p className="text-xs text-slate-500">Link expires {new Date(data.expires_at).toLocaleString()}. {data.notice}</p></section>
      <button className="student-button inline-flex items-center gap-2" disabled={busy} onClick={async () => { setBusy(true); try { await downloadSharedRoadmap(token); } catch (e) { setState(s => ({ ...s, error: errorMessage(e) })); } finally { setBusy(false); } }}><Download size={18} aria-hidden="true" />{busy ? 'Preparing PDF…' : 'Download as PDF'}</button>
      {!data.roadmap.milestones.length && <p className="rounded-xl bg-slate-50 p-4">This plan has no milestones yet: {label(data.roadmap.status)}.</p>}
      <ol className="space-y-4">{[...data.roadmap.milestones].sort((a, b) => a.position - b.position).map(m => <li key={m.position} className="rounded-xl border border-slate-200 bg-white p-4">
        <div className="flex items-start gap-3">{m.status === 'completed' ? <CheckCircle2 className="mt-1 shrink-0 text-emerald-700" size={20} aria-label="Completed" /> : <Circle className="mt-1 shrink-0 text-slate-400" size={20} aria-label={label(m.status)} />}<div className="min-w-0 space-y-1"><h2 className="font-semibold">{m.position}. {m.title}</h2><p className="text-sm text-slate-600">{label(m.status)}{m.scheduled_start_week !== null ? ` · Weeks ${m.scheduled_start_week}–${m.scheduled_end_week}` : ''}{m.estimated_effort_minutes ? ` · about ${Math.round(m.estimated_effort_minutes / 60 * 10) / 10} hours` : ''}</p>
          {m.skills.length > 0 && <p className="text-sm">Skills: {m.skills.join(', ')}</p>}
          {m.resources.map(r => <p key={r.id} className="text-sm"><Clock size={14} className="mr-1 inline" aria-hidden="true" />{r.title} · {r.progress.percent}% reported</p>)}
          {m.why && <p className="text-xs text-slate-500">Why: {m.why}</p>}</div></div>
      </li>)}</ol>
      <p className="text-xs text-slate-500">Progress shown here is self-reported by the student. Sign in to Trialshopy to update it.</p>
    </>}
  </main>;
}
