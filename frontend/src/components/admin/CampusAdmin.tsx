'use client';
import { useCallback, useState } from 'react';
import { apiRequest } from '@/lib/api';
import { errorMessage } from '@/lib/student-api';
import type { ProgressReport, Referral } from '@/lib/campus-api';
import { Badge, Card, Empty, Failure, Query, buttonClass, inputClass, label, secondaryButtonClass } from '@/components/student/ui';
import { AlertTriangle, FileText, Upload } from 'lucide-react';
import { AssignToFaculty, StaffScopeNote, StudentDepartment } from './Organization';

const api = <T,>(path: string, init?: RequestInit) => apiRequest<T>('/api/v1' + path, init);

function SharedReport({ id }: { id: string }) {
  const load = useCallback(() => api<ProgressReport>(`/staff/referrals/${id}/report`), [id]);
  return <Query load={load}>{r => <div className="soft-panel space-y-2 text-sm"><p><strong>{r.reference.plan_title ?? 'No active plan'}</strong> · review {r.reference.review_on ?? 'not set'}</p><p>Milestones: {r.completion.completed.length} completed, {r.completion.partially_completed.length} in progress, {r.completion.pending.length} to do (as reported by the learner).</p><p>Academic: {r.verified_academic.summary.status === 'ready' ? `${r.verified_academic.summary.needs_attention.join(', ') || 'no subject'} flagged; ${r.verified_academic.summary.strengths.join(', ') || 'no'} strengths` : label(r.verified_academic.summary.status)}</p><p>Remaining gaps: {r.remaining_gaps.join('; ') || 'none identified'}</p><p className="meta">Access to this report is recorded in the audit log.</p></div>}</Query>;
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
  return <Card title="Requests for help" description="Learners send these themselves. You see their message and course, and their progress report only if they chose to share it. Mentor conversations are never shown here.">
    <StaffScopeNote />
    <div className="segmented" role="group" aria-label="Filter by status">{(['open', 'in_review', 'closed'] as const).map(s => <button key={s} type="button" aria-pressed={status === s} onClick={() => setStatus(s)}>{label(s)}</button>)}</div>
    <p role="status" className="meta">{message}</p>
    <Query load={load}>{rows => !rows.length ? <Empty>No {label(status)} requests right now.</Empty> : <ul className="space-y-3">{rows.map(r => <li key={r.id} className="item-card space-y-3 text-sm">
      <div className="flex flex-wrap items-start justify-between gap-2"><div><p className="item-title">{r.student?.full_name}</p><p className="meta capitalize">{r.category} request · {new Date(r.created_at).toLocaleString()}</p></div>{(r.assigned_to_me || r.assigned) && <Badge status="in_progress">{r.assigned_to_me ? 'Assigned to you' : 'Assigned'}</Badge>}</div>
      <p className="meta">{r.student?.email}{r.student?.field_of_study ? ` · ${r.student.field_of_study}` : ''}{r.student?.institution ? ` · ${r.student.institution}` : ''}{r.department ? ` · ${r.department.code}` : ' · no department'}{r.preferred_contact ? ` · prefers: ${r.preferred_contact}` : ''}</p>
      {r.category === 'wellbeing' && <p className="inline-note" data-tone="danger"><AlertTriangle size={16} aria-hidden="true" />Wellbeing request: follow your institution&apos;s counselling and safeguarding procedure.</p>}
      <p className="soft-panel whitespace-pre-wrap text-[var(--ink-800)]">{r.message}</p>
      {r.share_progress_report ? <><button className="link-button" onClick={() => setOpen(open === r.id ? undefined : r.id)}>{open === r.id ? 'Hide shared progress report' : 'View shared progress report'}</button>{open === r.id && <SharedReport id={r.id} />}</> : <p className="meta">No progress report shared.</p>}
      <label className="block">Note for the student<textarea className={inputClass} rows={2} maxLength={2000} value={notes[r.id] ?? r.staff_note ?? ''} onChange={e => setNotes(n => ({ ...n, [r.id]: e.target.value }))} /></label>
      <div className="button-row">{!r.assigned_to_me && <button className={buttonClass} onClick={() => update(r.id, { assign_to_me: true, status: 'in_review' })}>Take this request</button>}<button className={secondaryButtonClass} onClick={() => update(r.id, { staff_note: notes[r.id] ?? r.staff_note ?? '' })}>Save note</button>{admin && r.status !== 'closed' && <AssignToFaculty referralId={r.id} departmentId={r.department?.id ?? null} onDone={m => { setMessage(m); setRevision(n => n + 1); }} />}{r.status !== 'closed' ? <button className={secondaryButtonClass} onClick={() => update(r.id, { status: 'closed', staff_note: notes[r.id] ?? r.staff_note ?? '' })}>Close</button> : <button className={secondaryButtonClass} onClick={() => update(r.id, { status: 'in_review' })}>Reopen</button>}</div>
    </li>)}</ul>}</Query></Card>;
}

type Insights = { min_group_size: number; note: string; scope?: string; referrals: Record<string, number>; subjects: { code: string; name: string; programme: string | null; students: number | null; suppressed: boolean; mean_percent: number | null; below_50_count: number | null; below_50_suppressed?: boolean }[] };
export function AcademicInsights() {
  const load = useCallback(() => api<Insights>('/staff/insights/academic'), []);
  return <Card title="Subject overview" description="Averages across learners — never individual marks."><Query load={load}>{d => <>{d.scope === 'assigned_departments' && <p className="inline-note">Only learners in your departments are included.</p>}<div className="status-tiles">{([['Open requests', d.referrals.open], ['In review', d.referrals.in_review], ['Closed', d.referrals.closed]] as const).map(([name, value]) => <div key={name} className="status-tile"><p className="tile-label">{name}</p><p className="!mt-1 text-2xl font-semibold text-[var(--ink-900)]">{value ?? 0}</p></div>)}</div>{!d.subjects.length ? <Empty>No subject data yet.</Empty> : <div className="table-wrap"><table className="w-full min-w-[520px]"><thead><tr><th>Subject</th><th>Learners</th><th>Average</th><th>Below 50%</th></tr></thead><tbody>{d.subjects.map(s => <tr key={s.code}><td><span className="font-medium text-[var(--ink-900)]">{s.name}</span><span className="block text-xs text-[var(--ink-500)]">{s.code}</span></td><td>{s.students ?? `Fewer than ${d.min_group_size}`}</td><td>{s.suppressed ? <span className="meta">Hidden (small group)</span> : `${s.mean_percent}%`}</td><td>{s.suppressed ? <span className="meta">Hidden</span> : s.below_50_suppressed ? <span className="meta">Hidden (small count)</span> : s.below_50_count}</td></tr>)}</tbody></table></div>}<p className="meta">{d.note}</p></>}</Query></Card>;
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
    catch (e) { setError(e instanceof SyntaxError ? new Error('These records could not be read. Check that the file matches the example layout.') : e); } finally { setBusy(false); }
  }
  return <Card title="Upload academic records" icon={<Upload size={17} />} description="Add subjects, marks, attendance and enrolments exported from your institution’s records system. Everything is checked first, and nothing is saved unless every row is valid.">
    <ul className="grid gap-2 text-sm sm:grid-cols-3">{['Checks for missing details, unknown learners or subjects, and impossible scores', 'Spots duplicates, conflicts and dates in the future', 'Up to 5 MB and 5,000 rows of each kind per upload'].map(t => <li key={t} className="soft-panel text-[13px]">{t}</li>)}</ul>
    <div className="flex flex-wrap items-end justify-between gap-3"><label className="form-label !mb-0" htmlFor="academic-import">Records</label><label className="button-secondary cursor-pointer"><FileText size={15} aria-hidden="true" />Load from file<input type="file" accept=".json,application/json" className="sr-only" onChange={async e => { const file = e.target.files?.[0]; if (file) setPayload(await file.text()); e.target.value = ''; }} /></label></div>
    <textarea id="academic-import" className={inputClass + ' font-mono text-xs'} rows={12} value={payload} onChange={e => setPayload(e.target.value)} />
    <p className="form-help">The box starts with an example showing the expected layout. Replace it with your own records.</p>
    <div className="button-row"><button className="button-secondary" disabled={busy} onClick={() => run(true)}>Check without saving</button><button className={buttonClass} disabled={busy} onClick={() => run(false)}>Import records</button></div>
    {!!error && <Failure error={error} />}
    {report && <div role="status" className={`inline-note !block space-y-2 ${report.rejected.length ? '' : ''}`} data-tone={report.rejected.length ? 'warning' : 'success'}><p><strong>{report.applied ? 'Imported.' : report.dry_run ? 'Check complete — nothing saved yet.' : 'Nothing saved.'}</strong> Accepted: {Object.entries(report.accepted).map(([k, v]) => `${v} ${k}`).join(', ')} · Unchanged: {Object.entries(report.unchanged).map(([k, v]) => `${v} ${k}`).join(', ')}</p>{report.rejected.length > 0 && <ul className="list-disc pl-5">{report.rejected.map(r => <li key={r.kind + r.index}>{r.kind} row {r.index + 1}: {r.issues.map(label).join(', ')}</li>)}</ul>}{report.warnings.map(w => <p key={w}>{w}</p>)}</div>}
  </Card>;
}

type Event = { id: string; created_at: string; actor_user_id: string | null; actor_role: string | null; action: string; subject_user_id: string | null; resource_type: string | null; resource_id: string | null; details: Record<string, unknown> };
const RESOURCE_LABELS: Record<string, string> = { user: 'Learner accounts', skill_practice: 'Submitted work', mentor_referral: 'Help requests', academic_document: 'Academic documents', share_link: 'Share links', kiosk: 'Kiosks', report: 'Progress reports' };
/** "report.viewed" -> "Report viewed" for people; the raw code stays visible underneath. */
const humanAction = (action: string) => { const text = action.replace(/[._]/g, ' ').trim(); return text.charAt(0).toUpperCase() + text.slice(1); };
export function AuditLog() {
  const [filter, setFilter] = useState('');
  const [term, setTerm] = useState('');
  const load = useCallback(() => api<Event[]>(`/admin/audit-events?limit=100${term ? `&action=${encodeURIComponent(term)}` : ''}`), [term]);
  return <Card title="Activity log" description="The latest 100 events. Filter by the start of an activity name, for example “report” or “staff”."><form className="flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); setTerm(filter.trim()); }}><label className="sr-only" htmlFor="audit-filter">Filter by action prefix</label><input id="audit-filter" className={inputClass + ' max-w-xs'} placeholder="For example: report" value={filter} onChange={e => setFilter(e.target.value)} /><button className={buttonClass}>Filter</button></form>
    <Query load={load}>{rows => !rows.length ? <Empty>No activity matches.</Empty> : <div className="table-wrap"><table className="w-full min-w-[720px]"><thead><tr><th>When</th><th>Activity</th><th>By</th><th>About</th><th>Details</th></tr></thead><tbody>{rows.map(e => <tr key={e.id}><td className="whitespace-nowrap">{new Date(e.created_at).toLocaleString()}</td><td><span className="font-medium text-[var(--ink-900)]">{humanAction(e.action)}</span><span className="block font-mono text-[11px] text-[var(--ink-400)]">{e.action}</span></td><td className="capitalize">{e.actor_role ? e.actor_role.replace('_', ' ') : 'Share-link visitor'}</td><td>{e.resource_type ? (RESOURCE_LABELS[e.resource_type] ?? label(e.resource_type)) : '—'}</td><td>{Object.keys(e.details ?? {}).length ? <dl className="space-y-0.5 text-xs">{Object.entries(e.details).slice(0, 6).map(([k, v]) => <div key={k}><dt className="inline text-[var(--ink-500)]">{label(k)}: </dt><dd className="inline break-all">{typeof v === 'object' ? JSON.stringify(v) : String(v)}</dd></div>)}</dl> : <span className="meta">—</span>}</td></tr>)}</tbody></table></div>}</Query></Card>;
}

type Overview = Record<string, unknown> & { consents: Record<string, boolean> };
export function StudentOverview({ id, onClose }: { id: string; onClose: () => void }) {
  const load = useCallback(() => api<Overview>(`/admin/students/${id}/overview`), [id]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  return <Card title="Learner overview"><Query load={load}>{o => <div className="space-y-3 text-sm"><dl className="profile-details">{Object.entries(o).filter(([k]) => !['consents', 'privacy_note', 'id', 'department_id'].includes(k) && !k.endsWith('_id')).map(([k, v]) => <div key={k}><dt className="capitalize">{label(k)}</dt><dd>{typeof v === 'boolean' ? (v ? 'Yes' : 'No') : String(v ?? '—')}</dd></div>)}</dl><div className="flex flex-wrap gap-2">{Object.entries(o.consents).map(([k, v]) => <Badge key={k} status={v ? 'granted' : 'not_started'}>{label(k)}: {v ? 'allowed' : 'not allowed'}</Badge>)}</div><p className="meta">{String(o.privacy_note)} This lookup was recorded in the audit log.</p><StudentDepartment id={id} current={(o.department_id as string | null) ?? null} /></div>}</Query>
    <div className="button-row"><button className="button-secondary" disabled={busy} onClick={async () => { setBusy(true); setMessage(''); try { await api(`/admin/academic/students/${id}/synthetic`, { method: 'POST' }); setMessage('Sample records loaded (clearly labelled as sample data).'); } catch (e) { setMessage(errorMessage(e)); } finally { setBusy(false); } }}>Load synthetic demo records</button><button className={buttonClass} onClick={onClose}>Close</button></div><p role="status" className="meta">{message}</p></Card>;
}
