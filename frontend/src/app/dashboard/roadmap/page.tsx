"use client";
import { withStudentAccess } from '@/components/student/access';
import { useState } from 'react';
import Link from 'next/link';
import { studentApi } from '@/lib/student-api';
import type { Milestone, Roadmap } from '@/lib/student-types';
import { Card, Heading, Empty, Failure, Loading, Lines, ExternalLink, buttonClass, inputClass, label, useQuery } from '@/components/student/ui';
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
  return <form className="space-y-3" onSubmit={event => { event.preventDefault(); void save(false); }}><div className="grid gap-3 sm:grid-cols-2"><label className="text-sm">Progress (%)<input className={inputClass} type="number" min={resource.progress.percent} max={99} step={1} required value={percent} onChange={e => setPercent(e.target.valueAsNumber)} disabled={busy} /></label><label className="text-sm">Total minutes spent<input className={inputClass} type="number" min={resource.progress.minutes_spent} max={525600} step={1} required value={minutes} onChange={e => setMinutes(e.target.valueAsNumber)} disabled={busy} /></label></div>{!!error && <Failure error={error} />}<div className="flex flex-wrap gap-3"><button className={buttonClass} disabled={busy}>{busy ? 'Saving…' : 'Save progress'}</button><button className={buttonClass} type="button" disabled={busy || !Number.isInteger(minutes) || minutes < resource.progress.minutes_spent || minutes > 525600} onClick={() => void save(true)}>Mark resource complete</button></div><p className="text-xs">Report cumulative time. Use “Mark resource complete” to explicitly report completion.</p></form>;
}
function RoadmapView({ roadmap, refresh }: { roadmap: Roadmap; refresh: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  async function mark(id: string, status: 'in_progress' | 'completed') {
    setBusy(true); setError(undefined);
    try { await studentApi.milestone(id, status); refresh(); } catch (e) { setError(e); } finally { setBusy(false); }
  }
  return <div className="space-y-4"><p>{roadmap.title} · Version {roadmap.version} · {label(roadmap.status)}{roadmap.review_on ? ` · Review on ${roadmap.review_on}` : ''}</p>{roadmap.guidance.length > 0 && <details className="rounded-xl bg-purple-50 p-3 text-sm"><summary className="cursor-pointer font-semibold">How this roadmap was planned</summary><Lines items={roadmap.guidance} /></details>}{!!error && <Failure error={error} />}{!roadmap.milestones.length && <Empty>No milestones available: {label(roadmap.status)}.</Empty>}<ol className="space-y-5">{[...roadmap.milestones].sort((a, b) => a.position - b.position).map(m => <li key={m.id} className="space-y-3 rounded-xl border border-purple-100 p-4"><h3 className="font-bold">{m.position}. {m.title}</h3><p className="text-sm">{label(m.status)} · Skills: {m.skills.map(s => s.skill_name).join(', ')}</p><p className="text-sm">Estimated effort: {m.estimated_effort_minutes === null ? 'Unknown' : `${m.estimated_effort_minutes} minutes`} · Remaining: {m.remaining_effort_minutes === null ? 'Unknown' : `${m.remaining_effort_minutes} minutes`}</p>{m.scheduled_start_week !== null && <p className="text-sm">Weeks {m.scheduled_start_week}–{m.scheduled_end_week}</p>}{m.explanations.length > 0 && <details className="text-sm"><summary className="cursor-pointer text-purple-700">Why this step</summary><Lines items={m.explanations} /></details>}{m.resources.map(r => <div key={r.id} className="space-y-3 rounded-xl bg-purple-50 p-4"><ExternalLink url={r.url}>{r.title}</ExternalLink><p className="text-sm">{r.difficulty} · {r.estimated_duration_minutes} minutes · {r.progress.percent}% complete</p>{roadmap.is_active ? <ResourceEditor key={`${r.id}:${r.progress.percent}:${r.progress.minutes_spent}`} resource={r} milestone={m.id} refresh={refresh} /> : <p className="text-sm">{r.progress.minutes_spent} minutes reported · Historical snapshot</p>}</div>)}{roadmap.is_active && m.kind === 'learning' && m.status !== 'completed' && <div className="flex gap-3"><button className={buttonClass} disabled={busy} onClick={() => void mark(m.id, 'in_progress')}>Start milestone</button><button className={buttonClass} disabled={busy} onClick={() => void mark(m.id, 'completed')}>Confirm milestone completion</button></div>}{m.reassessment_required && <Link href="/dashboard/assessments" className="text-purple-700 underline">Take an assessment to measure your skills</Link>}</li>)}</ol></div>;
}
function RoadmapPage() {
  const query = useQuery(load);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  return <><Heading description="Follow your personal learning plan, record your progress, and revisit each milestone at your own pace.">Roadmap & progress</Heading>{query.loading ? <Loading /> : query.error ? <Failure error={query.error} retry={query.reload} /> : query.data && <div className="space-y-6"><Card id="progress" title="Your learning progress"><ProgressSummary data={query.data.summary} /><p className="mt-3 text-xs text-gray-600">Resource percentages, minutes and completions are what you report. They are saved across devices but are not course mastery: Trialshopy does not yet have lesson-by-lesson courses with mastery checks or unlocking. Skill levels change only through assessments and reviewed evidence.</p></Card><Card title="Current roadmap">{!!error && <Failure error={error} />}{query.data.summary.active_roadmap ? <RoadmapView roadmap={query.data.summary.active_roadmap} refresh={query.reload} /> : <><Empty>Generate a roadmap using your current profile and assessment results.</Empty><button className={buttonClass} disabled={busy} onClick={async () => { setBusy(true); setError(undefined); try { await studentApi.generateRoadmap(); query.reload(); } catch (e) { setError(e); } finally { setBusy(false); } }}>{busy ? 'Generating…' : 'Generate roadmap'}</button></>}</Card>{query.data.summary.active_roadmap && <div className="dashboard-columns"><ReviewPlan key={query.data.summary.active_roadmap.id + (query.data.summary.active_roadmap.review_on ?? '')} roadmap={query.data.summary.active_roadmap} refresh={query.reload} /><ShareRoadmap /></div>}<Card title="Roadmap history">{!query.data.history.length && <Empty>No previous roadmap versions.</Empty>}{query.data.history.map(r => <details key={r.id} className="rounded-xl border border-purple-100 p-4"><summary className="cursor-pointer font-bold">Version {r.version} · {new Date(r.created_at).toLocaleDateString()}</summary><div className="mt-4"><RoadmapView roadmap={r} refresh={query.reload} /></div></details>)}</Card></div>}</>;
}


export default withStudentAccess(RoadmapPage);
