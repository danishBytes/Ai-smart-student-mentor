'use client';
import { useCallback, useState, type FormEvent } from 'react';
import { apiRequest } from '@/lib/api';
import { studentApi, errorMessage } from '@/lib/student-api';
import { Badge, Card, Empty, ExternalLink, Query, buttonClass, inputClass, secondaryButtonClass } from './ui';

type Evidence = { id: string; user_id: string; skill_id: string; student_name: string; skill_name: string; source: string; title: string; description: string; url: string | null; status: string; difficulty: string; review_note: string | null; reviewed_at: string | null; created_at: string; tests_passed: number | null; tests_total: number | null };
const root = '/api/v1';
const write = (path: string, body: unknown) => apiRequest(root + path, { method: 'POST', body: JSON.stringify(body) });

function Review({ row, done }: { row: Evidence; done: () => void }) {
  const [note, setNote] = useState('');
  const [passed, setPassed] = useState('');
  const [total, setTotal] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function decide(status: 'approved' | 'rejected') {
    if (!window.confirm(`${status === 'approved' ? 'Approve' : 'Reject'} this evidence? This decision is recorded in the audit history.`)) return;
    setBusy(true); setError('');
    try { await write(`/staff/practical-evidence/${row.id}/review`, { status, review_note: note, tests_passed: passed === '' ? null : Number(passed), tests_total: total === '' ? null : Number(total) }); done(); }
    catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  }
  return <fieldset disabled={busy} className="mt-4 space-y-3"><label className="block text-sm font-semibold">Review notes<textarea className={inputClass} minLength={10} maxLength={4000} value={note} onChange={e => setNote(e.target.value)} placeholder="Describe what you checked, including the test suite and results for coding exercises." /></label>
    {row.source === 'coding' && <div className="grid gap-3 sm:grid-cols-2"><label>Tests passed<input type="number" min={0} max={100000} className={inputClass} value={passed} onChange={e => setPassed(e.target.value)} /></label><label>Total tests<input type="number" min={1} max={100000} className={inputClass} value={total} onChange={e => setTotal(e.target.value)} /></label></div>}
    {error && <p role="alert">{error}</p>}<div className="flex gap-2"><button className={buttonClass} disabled={note.trim().length < 10 || (row.source === 'coding' && (!total || passed === ''))} onClick={() => decide('approved')}>Approve evidence</button><button className={secondaryButtonClass} disabled={note.trim().length < 10} onClick={() => decide('rejected')}>Reject evidence</button></div></fieldset>;
}

export function PracticalEvidence({ staff = false }: { staff?: boolean }) {
  const [revision, setRevision] = useState(0);
  const [status, setStatus] = useState('pending');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [form, setForm] = useState({ skill_id: '', source: 'project', difficulty: 'beginner', title: '', description: '', url: '' });
  const load = useCallback(() => { void revision; return apiRequest<Evidence[]>(root + (staff ? `/staff/practical-evidence?status=${status}` : '/users/me/practical-evidence')); }, [revision, staff, status]);
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(''); setMessage('');
    try { await write('/users/me/practical-evidence', { ...form, url: form.url.trim() || null }); setRevision(n => n + 1); setForm(f => ({ ...f, title: '', description: '', url: '' })); setMessage('Submitted for review. Your skill level can change after your work is approved.'); }
    catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  }
  return <div className="space-y-6">{!staff && <Card title="Demonstrate your skills" description="Submit a project or coding exercise for review. Adding work to your portfolio alone does not change your skill level."><form onSubmit={submit} className="space-y-4"><fieldset disabled={busy} className="grid gap-4 sm:grid-cols-2">
    <label>Skill<Query load={studentApi.skillCatalog}>{skills => <select aria-label="Skill" required className={inputClass} value={form.skill_id} onChange={e => setForm({ ...form, skill_id: e.target.value })}><option value="">Choose a skill</option>{skills.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select>}</Query></label>
    <label>Evidence type<select aria-label="Evidence type" className={inputClass} value={form.source} onChange={e => setForm({ ...form, source: e.target.value })}><option value="project">Project</option><option value="coding">Graded coding exercise</option></select></label>
    <label>Difficulty<select aria-label="Difficulty" className={inputClass} value={form.difficulty} onChange={e => setForm({ ...form, difficulty: e.target.value })}>{['beginner', 'intermediate', 'advanced'].map(d => <option key={d}>{d}</option>)}</select></label>
    <label>Title<input required minLength={3} maxLength={200} className={inputClass} value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} /></label>
    <label className="sm:col-span-2">Work and evidence<textarea required minLength={20} maxLength={20000} rows={5} className={inputClass} value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} placeholder="Explain the task, your approach and results. For coding, include the solution and how a reviewer can reproduce the tests." /></label>
    <label className="sm:col-span-2">Repository or project URL (optional)<input type="url" maxLength={2048} className={inputClass} value={form.url} onChange={e => setForm({ ...form, url: e.target.value })} /></label>
    </fieldset><p className="text-sm text-[var(--ink-500)]">For coding, a staff member runs the tests and records the results. Your code isn’t run on this page.</p>{error && <p role="alert">{error}</p>}<p role="status">{message}</p><button disabled={busy} className={buttonClass}>{busy ? 'Submitting…' : 'Submit for review'}</button></form></Card>}
    <Card title={staff ? 'Practical evidence review' : 'Your submitted work'} description="See your projects, coding exercises and review feedback. Approved work from the last 180 days helps show your current skill level.">
      {staff && <label>Review status<select className={inputClass} value={status} onChange={e => setStatus(e.target.value)}>{['pending', 'approved', 'rejected'].map(s => <option key={s}>{s}</option>)}</select></label>}
      <Query load={load}>{rows => !rows.length ? <Empty>No submitted work in this view yet.</Empty> : <ul className="space-y-4">{rows.map(row => <li key={row.id} className="item-card"><div className="flex flex-wrap justify-between gap-2"><h3 className="item-title">{row.title}</h3><Badge status={row.status}>{row.status}</Badge></div><p className="meta capitalize">{staff && `${row.student_name} · `}{row.skill_name} · {row.source === 'coding' ? 'coding exercise' : row.source} · {row.difficulty}</p><p className="mt-2 whitespace-pre-wrap break-words text-sm">{row.description}</p>{row.url && <ExternalLink url={row.url}>Open submitted work</ExternalLink>}<p className="mt-2 text-xs">Submitted {new Date(row.created_at).toLocaleString()}{row.reviewed_at && ` · Reviewed ${new Date(row.reviewed_at).toLocaleString()}`}</p>{row.tests_total !== null && <p>{row.tests_passed} / {row.tests_total} test cases passed</p>}{row.review_note && <p className="soft-panel mt-3 text-sm"><strong>Reviewer’s note:</strong> {row.review_note}</p>}{staff && row.status === 'pending' && <Review row={row} done={() => setRevision(n => n + 1)} />}</li>)}</ul>}</Query>
    </Card>
  </div>;
}
