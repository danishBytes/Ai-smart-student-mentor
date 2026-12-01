'use client';
import { useCallback, useState } from 'react';
import { apiRequest } from '@/lib/api';
import { errorMessage, studentApi } from '@/lib/student-api';
import type { ProgressReport } from '@/lib/campus-api';
import { Card, Empty, Query, buttonClass, inputClass, label } from '@/components/student/ui';

type Learner = { id: string; full_name: string; email: string; learner_type: string | null; onboarding_status: string; completed_assessments: number; report_shared: boolean };
function Report({ id }: { id: string }) {
  const load = useCallback(() => apiRequest<ProgressReport>(`/api/v1/staff/students/${id}/progress`), [id]);
  return <Query load={load}>{r => <div className="space-y-2 rounded-xl bg-[var(--ts-surface-soft)] p-4"><p className="font-semibold">{r.reference.plan_title ?? 'No active learning plan'}</p><p>{r.completion.completed.length} milestones completed · {r.completion.partially_completed.length} in progress · {r.completion.pending.length} pending</p><p>Remaining gaps: {r.remaining_gaps.join('; ') || 'None identified'}</p><p className="text-xs">Completion is self-reported. Skill levels require qualifying evidence. Access is audited.</p></div>}</Query>;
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
    if (!window.confirm('Record explicit expert sign-off? All Level 5 prerequisites will be checked.')) return;
    try { await apiRequest(`/api/v1/staff/students/${selected}/expert-signoff`, { method: 'POST', body: JSON.stringify({ skill_id: form.get('skill'), reason: form.get('reason') }) }); setSigned('Expert sign-off recorded.'); }
    catch (e) { setFailure(errorMessage(e)); }
  }
  return <div className="space-y-6"><Card title="Assigned learners" description="Your current department assignments determine this list. Progress reports require the learner’s sharing consent.">
    <form className="mb-4 flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); setTerm(search); setOffset(0); setSelected(null); }}><label className="grow">Find a learner<input className={inputClass} value={search} maxLength={100} onChange={e => setSearch(e.target.value)} /></label><button className={buttonClass}>Search</button></form>
    <Query load={load}>{data => <><p className="mb-3 text-sm">{data.total} {data.total === 1 ? 'learner' : 'learners'} in your scope</p>{!data.items.length ? <Empty>No learners match your assignments and search.</Empty> : <ul className="space-y-3">{data.items.map(s => <li key={s.id} className="rounded-xl border border-[var(--ts-border)] p-4"><div className="flex flex-wrap justify-between gap-3"><div><h3 className="font-semibold">{s.full_name}</h3><p className="text-sm break-all">{s.email}</p><p className="text-xs">{label(s.learner_type ?? 'Learner')} · {label(s.onboarding_status)} · {s.completed_assessments} completed {s.completed_assessments === 1 ? 'assessment' : 'assessments'}</p></div><button className={buttonClass} onClick={() => setSelected(selected === s.id ? null : s.id)}>{selected === s.id ? 'Close details' : 'Open learner'}</button></div>{selected === s.id && <div className="mt-4 space-y-4">{s.report_shared ? <Report id={s.id} /> : <p className="text-sm">The learner has not shared their progress report.</p>}<details><summary className="cursor-pointer text-sm font-semibold">Expert proficiency sign-off</summary><form onSubmit={signoff} className="mt-3 space-y-3"><label className="block">Skill<Query load={studentApi.skillCatalog}>{skills => <select required name="skill" className={inputClass}><option value="">Choose a skill</option>{skills.map(skill => <option key={skill.id} value={skill.id}>{skill.name}</option>)}</select>}</Query></label><label className="block">Review justification<textarea required name="reason" minLength={20} maxLength={4000} className={inputClass} /></label><p className="text-xs">Requires Level 4, two approved advanced projects, and three advanced results of at least 80% spanning 60 days.</p><button className={buttonClass}>Record expert sign-off</button>{failure && <p role="alert">{failure}</p>}<p role="status">{signed}</p></form></details></div>}</li>)}</ul>}<div className="mt-4 flex gap-3"><button className="link-button" disabled={offset === 0} onClick={() => setOffset(n => Math.max(0, n - 50))}>Previous</button><button className="link-button" disabled={offset + 50 >= data.total} onClick={() => setOffset(n => n + 50)}>Next</button></div></>}</Query>
  </Card><Card title="Your activity"><Query load={loadActivity}>{rows => !rows.length ? <Empty>No activity recorded.</Empty> : <ul className="space-y-2 text-sm">{rows.map(r => <li key={r.id}>{label(r.action)} · {new Date(r.created_at).toLocaleString()}</li>)}</ul>}</Query></Card></div>;
}
const loadActivity = () => apiRequest<{ id: string; action: string; created_at: string }[]>('/api/v1/staff/me/activity');
