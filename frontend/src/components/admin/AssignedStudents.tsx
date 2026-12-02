'use client';
import { useCallback, useState } from 'react';
import { apiRequest } from '@/lib/api';
import { errorMessage, studentApi } from '@/lib/student-api';
import type { ProgressReport } from '@/lib/campus-api';
import { Card, Empty, Query, buttonClass, inputClass, label } from '@/components/student/ui';
import { History, Users } from 'lucide-react';

type Learner = { id: string; full_name: string; email: string; learner_type: string | null; onboarding_status: string; completed_assessments: number; report_shared: boolean };
function Report({ id }: { id: string }) {
  const load = useCallback(() => apiRequest<ProgressReport>(`/api/v1/staff/students/${id}/progress`), [id]);
  return <Query load={load}>{r => <div className="soft-panel space-y-2 text-sm"><p className="font-semibold text-[var(--ink-900)]">{r.reference.plan_title ?? 'No active learning plan'}</p><p>{r.completion.completed.length} milestones completed · {r.completion.partially_completed.length} in progress · {r.completion.pending.length} pending</p><p>Remaining gaps: {r.remaining_gaps.join('; ') || 'None identified'}</p><p className="meta">Completion is reported by the learner. Skill levels only change with quiz results or reviewed work. Viewing this is recorded.</p></div>}</Query>;
}
export function AssignedStudents() {
  const [search, setSearch] = useState('');
  const [term, setTerm] = useState('');
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [failure, setFailure] = useState('');
  const [signed, setSigned] = useState('');
  const load = useCallback(() => apiRequest<{ items: Learner[]; total: number }>(`/api/v1/staff/students?search=${encodeURIComponent(term)}&offset=${offset}`), [term, offset]);
  async function signoff(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setFailure(''); setSigned('');
    const form = new FormData(event.currentTarget);
    if (!window.confirm('Confirm expert level for this learner? We will check every level 5 requirement first.')) return;
    try { await apiRequest(`/api/v1/staff/students/${selected}/expert-signoff`, { method: 'POST', body: JSON.stringify({ skill_id: form.get('skill'), reason: form.get('reason') }) }); setSigned('Expert level confirmed.'); }
    catch (e) { setFailure(errorMessage(e)); }
  }
  return <div className="space-y-6"><Card title="Your learners" icon={<Users size={17} />} description="Learners in your departments. You see a progress report only when the learner has chosen to share it.">
    <form className="mb-4 flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); setTerm(search); setOffset(0); setSelected(null); }}><label className="grow">Find a learner<input className={inputClass} value={search} maxLength={100} onChange={e => setSearch(e.target.value)} /></label><button className={buttonClass}>Search</button></form>
    <Query load={load}>{data => <><p className="meta mb-3">{data.total} {data.total === 1 ? 'learner' : 'learners'}</p>{!data.items.length ? <Empty>No learners match your assignments and search.</Empty> : <ul className="space-y-3">{data.items.map(s => <li key={s.id} className={`item-card ${selected === s.id ? 'is-active' : ''}`}><div className="flex flex-wrap items-start justify-between gap-3"><div className="flex min-w-0 items-start gap-3"><span className="student-avatar shrink-0" aria-hidden="true">{s.full_name.slice(0, 1).toUpperCase()}</span><div className="min-w-0"><h3 className="item-title">{s.full_name}</h3><p className="meta break-all">{s.email}</p><p className="meta-row mt-1"><span className="capitalize">{label(s.learner_type ?? 'Learner')}</span><span>{label(s.onboarding_status)}</span><span>{s.completed_assessments} {s.completed_assessments === 1 ? 'quiz' : 'quizzes'} done</span></p></div></div><button className={selected === s.id ? 'button-secondary' : buttonClass} onClick={() => setSelected(selected === s.id ? null : s.id)}>{selected === s.id ? 'Close details' : 'Open learner'}</button></div>{selected === s.id && <div className="mt-4 space-y-4">{s.report_shared ? <Report id={s.id} /> : <p className="meta">This learner hasn’t shared their progress report.</p>}<details className="soft-panel"><summary className="cursor-pointer text-sm font-semibold text-[var(--ink-900)]">Confirm expert level (level 5)</summary><form onSubmit={signoff} className="mt-3 space-y-3"><label className="block">Skill<Query load={studentApi.skillCatalog}>{skills => <select required name="skill" className={inputClass}><option value="">Choose a skill</option>{skills.map(skill => <option key={skill.id} value={skill.id}>{skill.name}</option>)}</select>}</Query></label><label className="block">Why they meet expert level<textarea required name="reason" minLength={20} maxLength={4000} className={inputClass} /></label><p className="form-help">They need level 4 already, two approved advanced projects, and three advanced quiz results of 80% or more spread over at least 60 days.</p><button className={buttonClass}>Confirm expert level</button>{failure && <p role="alert">{failure}</p>}<p role="status">{signed}</p></form></details></div>}</li>)}</ul>}<div className="mt-4 flex justify-between gap-3"><button className="link-button" disabled={offset === 0} onClick={() => setOffset(n => Math.max(0, n - 50))}>Previous</button><button className="link-button" disabled={offset + 50 >= data.total} onClick={() => setOffset(n => n + 50)}>Next</button></div></>}</Query>
  </Card><Card title="Your recent activity" icon={<History size={17} />}><Query load={loadActivity}>{rows => !rows.length ? <Empty>No activity yet.</Empty> : <ul className="divide-y divide-[var(--ink-150)] text-sm">{rows.map(r => <li key={r.id} className="flex justify-between gap-3 py-2.5"><span className="text-[var(--ink-800)]">{label(r.action.replace(/[.]/g, ' '))}</span><span className="meta shrink-0">{new Date(r.created_at).toLocaleString()}</span></li>)}</ul>}</Query></Card></div>;
}
const loadActivity = () => apiRequest<{ id: string; action: string; created_at: string }[]>('/api/v1/staff/me/activity');
