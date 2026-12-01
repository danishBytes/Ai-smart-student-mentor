'use client';
import { useCallback, useState } from 'react';
import { apiRequest } from '@/lib/api';
import { errorMessage } from '@/lib/student-api';
import type { ProgressReport, Referral } from '@/lib/campus-api';
import { Card, Failure, Query, buttonClass, inputClass, label } from '@/components/student/ui';
import { AssignToFaculty, StaffScopeNote, StudentDepartment } from './Organization';

const api = <T,>(path: string, init?: RequestInit) => apiRequest<T>('/api/v1' + path, init);

function SharedReport({ id }: { id: string }) {
  const load = useCallback(() => api<ProgressReport>(`/staff/referrals/${id}/report`), [id]);
  return <Query load={load}>{r => <div className="space-y-2 rounded-lg bg-slate-50 p-3 text-sm"><p><strong>{r.reference.plan_title ?? 'No active plan'}</strong> · {r.reference.plan_reference} · review {r.reference.review_on ?? 'not set'}</p><p>Milestones: {r.completion.completed.length} completed, {r.completion.partially_completed.length} in progress, {r.completion.pending.length} pending (self-reported completion).</p><p>Academic: {r.verified_academic.summary.status === 'ready' ? `${r.verified_academic.summary.needs_attention.join(', ') || 'no subject'} flagged; ${r.verified_academic.summary.strengths.join(', ') || 'no'} strengths` : label(r.verified_academic.summary.status)}</p><p>Remaining gaps: {r.remaining_gaps.join('; ') || 'none identified'}</p><p className="text-xs text-slate-500">Access to this report is recorded in the audit log.</p></div>}</Query>;
}

export function ReferralQueue({ admin = false }: { admin?: boolean }) {
  const [status, setStatus] = useState<'open' | 'in_review' | 'closed'>('open');
  const [revision, setRevision] = useState(0);
  const [open, setOpen] = useState<string>();
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [message, setMessage] = useState('');
  const load = useCallback(() => { void revision; return api<Referral[]>(`/staff/referrals?status=${status}`); }, [status, revision]);
  async function update(id: string, body: object) {
    setMessage('');
    try { await api(`/staff/referrals/${id}`, { method: 'PATCH', body: JSON.stringify(body) }); setRevision(n => n + 1); setMessage('Updated.'); }
    catch (e) { setMessage(errorMessage(e)); }
  }
  return <Card title="Human mentor requests (intervention queue)"><p className="text-sm">Students raise these requests themselves. You see their message and programme; a progress report only if the student chose to share it. Mentor conversations are never visible here.</p>
    <StaffScopeNote />
    <div className="segmented" role="group" aria-label="Filter by status">{(['open', 'in_review', 'closed'] as const).map(s => <button key={s} type="button" aria-pressed={status === s} onClick={() => setStatus(s)}>{label(s)}</button>)}</div>
    <p role="status">{message}</p>
    <Query load={load}>{rows => !rows.length ? <p>No {label(status)} requests.</p> : <ul className="space-y-3">{rows.map(r => <li key={r.id} className="space-y-2 rounded-xl border border-purple-100 p-4 text-sm">
      <div className="flex flex-wrap justify-between gap-2"><strong>{r.student?.full_name} · <span className="capitalize">{r.category}</span></strong><span>{new Date(r.created_at).toLocaleString()}{r.assigned_to_me ? ' · assigned to you' : r.assigned ? ' · assigned' : ''}</span></div>
      <p className="text-slate-600">{r.student?.email}{r.student?.field_of_study ? ` · ${r.student.field_of_study}` : ''}{r.student?.institution ? ` · ${r.student.institution}` : ''}{r.department ? ` · ${r.department.code}` : ' · no department'}{r.preferred_contact ? ` · prefers: ${r.preferred_contact}` : ''}</p>
      {r.category === 'wellbeing' && <p className="rounded bg-red-50 p-2 text-red-800">Wellbeing request: follow your institution&apos;s counselling and safeguarding procedure.</p>}
      <p className="whitespace-pre-wrap">{r.message}</p>
      {r.share_progress_report ? <><button className="link-button" onClick={() => setOpen(open === r.id ? undefined : r.id)}>{open === r.id ? 'Hide shared progress report' : 'View shared progress report'}</button>{open === r.id && <SharedReport id={r.id} />}</> : <p className="text-xs text-slate-500">No progress report shared.</p>}
      <label className="block">Note for the student<textarea className={inputClass} rows={2} maxLength={2000} value={notes[r.id] ?? r.staff_note ?? ''} onChange={e => setNotes(n => ({ ...n, [r.id]: e.target.value }))} /></label>
      <div className="flex flex-wrap gap-2">{!r.assigned_to_me && <button className={buttonClass} onClick={() => update(r.id, { assign_to_me: true, status: 'in_review' })}>Take this request</button>}<button className={buttonClass} onClick={() => update(r.id, { staff_note: notes[r.id] ?? r.staff_note ?? '' })}>Save note</button>{admin && r.status !== 'closed' && <AssignToFaculty referralId={r.id} departmentId={r.department?.id ?? null} onDone={m => { setMessage(m); setRevision(n => n + 1); }} />}{r.status !== 'closed' ? <button className={buttonClass} onClick={() => update(r.id, { status: 'closed', staff_note: notes[r.id] ?? r.staff_note ?? '' })}>Close</button> : <button className={buttonClass} onClick={() => update(r.id, { status: 'in_review' })}>Reopen</button>}</div>
    </li>)}</ul>}</Query></Card>;
}

type Insights = { min_group_size: number; note: string; scope?: string; referrals: Record<string, number>; subjects: { code: string; name: string; programme: string | null; students: number | null; suppressed: boolean; mean_percent: number | null; below_50_count: number | null; below_50_suppressed?: boolean }[] };
export function AcademicInsights() {
  const load = useCallback(() => api<Insights>('/staff/insights/academic'), []);
  return <Card title="Aggregate academic insights"><Query load={load}>{d => <>{d.scope === 'assigned_departments' && <p className="text-sm">Only students in your assigned departments are included.</p>}<p className="text-sm">Requests: {d.referrals.open} open · {d.referrals.in_review} in review · {d.referrals.closed} closed</p><div className="table-wrap"><table className="w-full min-w-[520px]"><thead><tr><th className="p-2">Subject</th><th>Students</th><th>Mean %</th><th>Below 50% (2+ assessments)</th></tr></thead><tbody>{d.subjects.map(s => <tr key={s.code} className="border-t"><td className="p-2">{s.code} {s.name}</td><td>{s.students ?? `fewer than ${d.min_group_size}`}</td><td>{s.suppressed ? 'suppressed' : s.mean_percent}</td><td>{s.suppressed ? 'suppressed' : s.below_50_suppressed ? 'withheld (small count)' : s.below_50_count}</td></tr>)}</tbody></table></div><p className="text-xs text-slate-500">{d.note}</p></>}</Query></Card>;
}

const sample = JSON.stringify({ dry_run: true, source_reference: 'department-export-2026-11', subjects: [{ code: 'CS401', name: 'Data Structures and Algorithms', programme: 'B.Tech CSE', semester: 4 }], marks: [{ student_email: 'student@example.edu', subject_code: 'CS401', assessment_name: 'Quiz 1', assessment_type: 'quiz', score: 14, max_score: 20, assessed_on: '2026-11-01' }], attendance: [{ student_email: 'student@example.edu', subject_code: 'CS401', period_start: '2026-08-01', period_end: '2026-10-31', sessions_held: 36, sessions_attended: 31 }], enrolments: [{ student_email: 'student@example.edu', subject_code: 'CS401', term: '2026-ODD' }] }, null, 2);
type ImportReport = { dry_run: boolean; applied: boolean; accepted: Record<string, number>; unchanged: Record<string, number>; rejected: { kind: string; index: number; issues: string[] }[]; warnings: string[] };
export function AcademicImport() {
  const [payload, setPayload] = useState(sample);
  const [report, setReport] = useState<ImportReport>();
  const [error, setError] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  async function run(dryRun: boolean) {
    setBusy(true); setError(undefined); setReport(undefined);
    try { const body = { ...JSON.parse(payload), dry_run: dryRun }; setReport(await api<ImportReport>('/admin/academic/import', { method: 'POST', body: JSON.stringify(body) })); }
    catch (e) { setError(e instanceof SyntaxError ? new Error('The import is not valid JSON.') : e); } finally { setBusy(false); }
  }
  return <Card title="Academic data import (approved exports)"><p className="text-sm">Paste records exported from the institution&apos;s approved system. Validation checks missing fields, unknown students or subjects, invalid scores and attendance, duplicates, conflicts, future and outdated dates (marks and attendance alike). Enrolments let enrolled subjects without marks show as missing. Maximum 5 MB, 5000 rows per kind. Imports are all-or-nothing and audited. No live SIS/LMS/ERP integration exists yet.</p>
    <label className="block text-sm font-semibold" htmlFor="academic-import">Records (JSON)</label><textarea id="academic-import" className={inputClass + ' font-mono text-xs'} rows={14} value={payload} onChange={e => setPayload(e.target.value)} />
    <div className="flex flex-wrap gap-2"><button className={buttonClass} disabled={busy} onClick={() => run(true)}>Validate (dry run)</button><button className={buttonClass} disabled={busy} onClick={() => run(false)}>Import</button></div>
    {!!error && <Failure error={error} />}
    {report && <div role="status" className="space-y-2 text-sm"><p><strong>{report.applied ? 'Imported.' : report.dry_run ? 'Validation only — nothing saved.' : 'Nothing saved.'}</strong> Accepted: {Object.entries(report.accepted).map(([k, v]) => `${v} ${k}`).join(', ')} · Unchanged: {Object.entries(report.unchanged).map(([k, v]) => `${v} ${k}`).join(', ')}</p>{report.rejected.length > 0 && <ul className="list-disc pl-5 text-red-800">{report.rejected.map(r => <li key={r.kind + r.index}>{r.kind} row {r.index + 1}: {r.issues.map(label).join(', ')}</li>)}</ul>}{report.warnings.map(w => <p key={w}>{w}</p>)}</div>}
  </Card>;
}

type Event = { id: string; created_at: string; actor_user_id: string | null; actor_role: string | null; action: string; subject_user_id: string | null; resource_type: string | null; resource_id: string | null; details: Record<string, unknown> };
export function AuditLog() {
  const [filter, setFilter] = useState('');
  const [term, setTerm] = useState('');
  const load = useCallback(() => api<Event[]>(`/admin/audit-events?limit=100${term ? `&action=${encodeURIComponent(term)}` : ''}`), [term]);
  return <Card title="Access audit log"><form className="flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); setTerm(filter.trim()); }}><label className="sr-only" htmlFor="audit-filter">Filter by action prefix</label><input id="audit-filter" className={inputClass + ' max-w-xs'} placeholder="Action prefix, e.g. report." value={filter} onChange={e => setFilter(e.target.value)} /><button className={buttonClass}>Filter</button></form>
    <Query load={load}>{rows => !rows.length ? <p>No events.</p> : <div className="table-wrap"><table className="w-full min-w-[720px]"><thead><tr><th className="p-2">Time</th><th>Action</th><th>Actor</th><th>Subject user</th><th>Resource</th><th>Details</th></tr></thead><tbody>{rows.map(e => <tr key={e.id} className="border-t align-top"><td className="p-2">{new Date(e.created_at).toLocaleString()}</td><td className="font-semibold">{e.action}</td><td>{e.actor_role ?? 'link holder'}<br />{e.actor_user_id?.slice(0, 8)}</td><td>{e.subject_user_id?.slice(0, 8) ?? '—'}</td><td>{e.resource_type}</td><td className="break-all">{JSON.stringify(e.details)}</td></tr>)}</tbody></table></div>}</Query></Card>;
}

type Overview = Record<string, unknown> & { consents: Record<string, boolean> };
export function StudentOverview({ id, onClose }: { id: string; onClose: () => void }) {
  const load = useCallback(() => api<Overview>(`/admin/students/${id}/overview`), [id]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  return <Card title="Student overview"><Query load={load}>{o => <div className="space-y-2 text-sm"><dl className="grid gap-x-4 gap-y-1 sm:grid-cols-2">{Object.entries(o).filter(([k]) => !['consents', 'privacy_note', 'id'].includes(k)).map(([k, v]) => <div key={k}><dt className="inline font-semibold capitalize">{label(k)}: </dt><dd className="inline">{String(v ?? '—')}</dd></div>)}</dl><p>Consents: {Object.entries(o.consents).map(([k, v]) => `${label(k)} ${v ? 'granted' : 'not granted'}`).join(' · ')}</p><p className="text-xs text-slate-500">{String(o.privacy_note)} This lookup was recorded in the audit log.</p><StudentDepartment id={id} current={(o.department_id as string | null) ?? null} /></div>}</Query>
    <div className="flex flex-wrap gap-2"><button className={buttonClass} disabled={busy} onClick={async () => { setBusy(true); setMessage(''); try { await api(`/admin/academic/students/${id}/synthetic`, { method: 'POST' }); setMessage('Synthetic demo records loaded (clearly labelled as synthetic).'); } catch (e) { setMessage(errorMessage(e)); } finally { setBusy(false); } }}>Load synthetic demo records</button><button className={buttonClass} onClick={onClose}>Close</button></div><p role="status" className="text-sm">{message}</p></Card>;
}
