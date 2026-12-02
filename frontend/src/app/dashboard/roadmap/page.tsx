"use client";
import { withStudentAccess } from '@/components/student/access';
import { useState } from 'react';
import Link from 'next/link';
import { studentApi } from '@/lib/student-api';
import type { Milestone, Roadmap } from '@/lib/student-types';
import { Badge, Card, Heading, Empty, Failure, Loading, Lines, ExternalLink, buttonClass, inputClass, label, useQuery } from '@/components/student/ui';
import { History, Route, TrendingUp } from 'lucide-react';
import { plainTitle } from '@/lib/plain-language';
import { ProgressSummary } from '@/components/student/reports';
import { ReviewPlan, ShareRoadmap } from '@/components/student/RoadmapTools';

const load = async () => {
  // Summary may adapt the active roadmap; fetch history afterwards to include the archived version.
  const summary = await studentApi.summary();
  const history = await studentApi.history();
  return { summary, history };
};
function ResourceEditor({ resource, milestone, refresh }: { resource: Milestone['resources'][number]; milestone: string; refresh: () => void }) {
  const [percent, setPercent] = useState(resource.progress.percent);
  const [minutes, setMinutes] = useState(resource.progress.minutes_spent);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  async function save(complete: boolean) {
    setBusy(true); setError(undefined);
    try {
      if (complete) await studentApi.complete(milestone, resource.id, minutes);
      else await studentApi.progress(milestone, resource.id, percent, minutes);
      refresh();
    } catch (e) { setError(e); } finally { setBusy(false); }
  }
  if (resource.progress.completed_at) return <p className="text-sm">Completed · {resource.progress.minutes_spent} minutes reported</p>;
  return <form className="space-y-3" onSubmit={event => { event.preventDefault(); void save(false); }}><div className="grid gap-3 sm:grid-cols-2"><label className="text-sm">Progress (%)<input className={inputClass} type="number" min={resource.progress.percent} max={99} step={1} required value={percent} onChange={e => setPercent(e.target.valueAsNumber)} disabled={busy} /></label><label className="text-sm">Total minutes spent<input className={inputClass} type="number" min={resource.progress.minutes_spent} max={525600} step={1} required value={minutes} onChange={e => setMinutes(e.target.valueAsNumber)} disabled={busy} /></label></div>{!!error && <Failure error={error} />}<div className="flex flex-wrap gap-3"><button className={buttonClass} disabled={busy}>{busy ? 'Saving…' : 'Save progress'}</button><button className="button-secondary" type="button" disabled={busy || !Number.isInteger(minutes) || minutes < resource.progress.minutes_spent || minutes > 525600} onClick={() => void save(true)}>Mark resource complete</button></div><p className="meta">Enter your total time so far. Press “Mark resource complete” when you’ve finished it.</p></form>;
}
function RoadmapView({ roadmap, refresh }: { roadmap: Roadmap; refresh: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  async function mark(id: string, status: 'in_progress' | 'completed') {
    setBusy(true); setError(undefined);
    try { await studentApi.milestone(id, status); refresh(); } catch (e) { setError(e); } finally { setBusy(false); }
  }
  return <div className="space-y-4"><div className="flex flex-wrap items-center gap-2"><p className="item-title">{plainTitle(roadmap.title)}</p><Badge status={roadmap.status} /><span className="meta">Version {roadmap.version}{roadmap.review_on ? ` · Review on ${roadmap.review_on}` : ''}</span></div>{roadmap.guidance.length > 0 && <details className="soft-panel is-brand text-sm"><summary className="cursor-pointer font-semibold">How we planned this</summary><Lines items={roadmap.guidance} /></details>}{!!error && <Failure error={error} />}{!roadmap.milestones.length && <Empty>No milestones available: {label(roadmap.status)}.</Empty>}<ol className="space-y-5">{[...roadmap.milestones].sort((a, b) => a.position - b.position).map(m => <li key={m.id} className="item-card space-y-3"><div className="flex flex-wrap items-start justify-between gap-2"><h3 className="flex items-center gap-3 font-semibold text-[var(--ink-900)]"><span className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-xs font-bold ${m.status === 'completed' ? 'bg-[var(--ts-success-dot)] text-white' : m.status === 'in_progress' ? 'bg-[var(--brand-600)] text-white' : 'bg-[var(--ink-100)] text-[var(--ink-600)]'}`}>{m.status === 'completed' ? '✓' : m.position}</span>{plainTitle(m.title)}</h3><Badge status={m.status} /></div><div className="flex flex-wrap gap-1">{m.skills.map(s => <span key={s.skill_name} className="tag is-brand">{s.skill_name}</span>)}</div><p className="meta-row"><span>About {m.estimated_effort_minutes === null ? '—' : `${m.estimated_effort_minutes} min`} in total</span><span>{m.remaining_effort_minutes === null ? '—' : `${m.remaining_effort_minutes} min`} left</span>{m.scheduled_start_week !== null && <span>Weeks {m.scheduled_start_week}–{m.scheduled_end_week}</span>}</p>{m.explanations.length > 0 && <details className="text-sm"><summary className="cursor-pointer font-semibold text-[var(--brand-700)]">Why this step</summary><Lines items={m.explanations} /></details>}{m.resources.map(r => <div key={r.id} className="space-y-3 soft-panel is-brand"><ExternalLink url={r.url}>{r.title}</ExternalLink><p className="meta capitalize">{r.difficulty} · {r.estimated_duration_minutes} min · {r.progress.percent}% done</p>{r.progress.percent > 0 && <progress aria-label={`${r.title} progress`} value={r.progress.percent} max={100} />}{roadmap.is_active ? <ResourceEditor key={`${r.id}:${r.progress.percent}:${r.progress.minutes_spent}`} resource={r} milestone={m.id} refresh={refresh} /> : <p className="meta">{r.progress.minutes_spent} minutes recorded · earlier version</p>}</div>)}{roadmap.is_active && m.kind === 'learning' && m.status !== 'completed' && <div className="button-row"><button className="button-secondary" disabled={busy} onClick={() => void mark(m.id, 'in_progress')}>Start milestone</button><button className={buttonClass} disabled={busy} onClick={() => void mark(m.id, 'completed')}>Confirm milestone completion</button></div>}{m.reassessment_required && <Link href="/dashboard/assessments" className="inline-link">Take a quiz to check your skills</Link>}</li>)}</ol></div>;
}
function RoadmapPage() {
  const query = useQuery(load);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  return <><Heading description="Follow your personal learning plan, record your progress, and revisit each milestone at your own pace.">Roadmap & progress</Heading>{query.loading ? <Loading /> : query.error ? <Failure error={query.error} retry={query.reload} /> : query.data && <div className="space-y-6"><Card id="progress" title="Your learning progress" icon={<TrendingUp size={17} />}><ProgressSummary data={query.data.summary} /><p className="mt-3 meta">Progress and time are what you record, and they’re saved on every device. Your skill levels only change through quizzes and reviewed work.</p></Card><Card title="Current roadmap" icon={<Route size={17} />}>{!!error && <Failure error={error} />}{query.data.summary.active_roadmap ? <RoadmapView roadmap={query.data.summary.active_roadmap} refresh={query.reload} /> : <><Empty>We’ll build a step-by-step plan from your goals and quiz results.</Empty><button className={buttonClass} disabled={busy} onClick={async () => { setBusy(true); setError(undefined); try { await studentApi.generateRoadmap(); query.reload(); } catch (e) { setError(e); } finally { setBusy(false); } }}>{busy ? 'Generating…' : 'Generate roadmap'}</button></>}</Card>{query.data.summary.active_roadmap && <div className="dashboard-columns"><ReviewPlan key={query.data.summary.active_roadmap.id + (query.data.summary.active_roadmap.review_on ?? '')} roadmap={query.data.summary.active_roadmap} refresh={query.reload} /><ShareRoadmap /></div>}<Card title="Earlier versions" icon={<History size={17} />}>{!query.data.history.length && <Empty>No earlier versions yet.</Empty>}{query.data.history.map(r => <details key={r.id} className="item-card"><summary className="cursor-pointer font-semibold text-[var(--ink-900)]">Version {r.version} · {new Date(r.created_at).toLocaleDateString()}</summary><div className="mt-4"><RoadmapView roadmap={r} refresh={query.reload} /></div></details>)}</Card></div>}</>;
}


export default withStudentAccess(RoadmapPage);
