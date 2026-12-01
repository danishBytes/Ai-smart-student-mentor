'use client';
import { useCallback, useState, type FormEvent } from 'react';
import Link from 'next/link';
import { AlertTriangle, Copy, Download, KeyRound, ShieldCheck, UserPlus } from 'lucide-react';
import { Badge, Card, Empty, Query, buttonClass, inputClass, secondaryButtonClass } from '@/components/student/ui';
import { downloadAuthenticated } from '@/lib/campus-api';
import { DOCUMENT_TYPES, staffAccountsApi, staffReviewApi, type ContactMessage, type StaffAccount, type VerificationStatus } from '@/lib/learner-api';
import { PERMISSION_LABELS } from '@/lib/staff';
import { errorMessage } from '@/lib/student-api';

const date = (value: string | null) => value ? new Date(value).toLocaleString() : 'Never';

function OneTimeSecret({ label, secret, onDone }: { label: string; secret: string; onDone: () => void }) {
  const [copied, setCopied] = useState(false);
  return <div className="secret-box" role="status"><KeyRound size={18} aria-hidden="true" /><div className="min-w-0 flex-1"><p className="text-sm font-semibold">{label}</p><code>{secret}</code>
    <p className="mt-1 text-xs text-[var(--ts-muted)]">Shown once. Share it privately (not by email in plain text if you can avoid it). The person must choose a new password at first sign-in.</p></div>
    <button className={secondaryButtonClass} onClick={async () => { try { await navigator.clipboard.writeText(secret); setCopied(true); } catch { setCopied(false); } }}><Copy size={15} aria-hidden="true" />{copied ? 'Copied' : 'Copy'}</button>
    <button className="link-button" onClick={onDone}>Done</button></div>;
}

function PermissionPicker({ value, onChange, idPrefix }: { value: string[]; onChange: (next: string[]) => void; idPrefix: string }) {
  return <fieldset className="grid gap-2 sm:grid-cols-2"><legend className="form-label">Permissions</legend>{Object.entries(PERMISSION_LABELS).map(([name, label]) => <label key={name} htmlFor={`${idPrefix}-${name}`} className="flex items-center gap-2 text-sm">
    <input id={`${idPrefix}-${name}`} type="checkbox" checked={value.includes(name)} onChange={e => onChange(e.target.checked ? [...value, name] : value.filter(p => p !== name))} />{label}</label>)}</fieldset>;
}

/** Super administrators provision administrators and faculty; permitted administrators provision faculty. */
export function StaffAccounts({ superAdmin, myId }: { superAdmin: boolean; myId: string }) {
  const [revision, setRevision] = useState(0);
  const [form, setForm] = useState({ full_name: '', username: '', email: '', role: superAdmin ? 'admin' : 'faculty' as 'admin' | 'faculty' });
  const [permissions, setPermissions] = useState<string[]>(['learners.manage', 'academic.verify', 'support.manage']);
  const [secret, setSecret] = useState<{ label: string; value: string } | null>(null);
  const [editing, setEditing] = useState<{ id: string; permissions: string[] } | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [failure, setFailure] = useState('');
  const load = useCallback(() => { void revision; return staffAccountsApi.list(); }, [revision]);
  async function act<T>(work: () => Promise<T>, done: (result: T) => void) {
    setBusy(true); setFailure(''); setMessage('');
    try { done(await work()); setRevision(n => n + 1); }
    catch (error) { setFailure(errorMessage(error)); }
    finally { setBusy(false); }
  }
  function create(event: FormEvent) {
    event.preventDefault();
    void act(() => staffAccountsApi.create({ full_name: form.full_name.trim(), username: form.username.trim().toLowerCase(), role: form.role, email: form.email.trim() || null, permissions: form.role === 'admin' ? permissions : null }),
      result => { setSecret({ label: `Temporary password for ${result.account.username}`, value: result.temporary_password }); setForm(f => ({ ...f, full_name: '', username: '', email: '' })); });
  }
  const canManage = (row: StaffAccount) => row.id !== myId && row.role !== 'super_admin' && (superAdmin || row.role === 'faculty');
  return <div className="space-y-6">
    {secret && <OneTimeSecret label={secret.label} secret={secret.value} onDone={() => setSecret(null)} />}
    <Card title="Create a staff account" description={superAdmin ? 'Administrators get only the permissions you tick. Faculty see learners in the departments assigned to them (Institution section).' : 'You can create faculty accounts. Assign their departments in the Institution section.'}>
      <form className="space-y-4" onSubmit={create}><fieldset disabled={busy} className="grid gap-4 sm:grid-cols-2">
        <div><label className="form-label" htmlFor="staff-name">Full name</label><input id="staff-name" className={inputClass} required minLength={2} maxLength={100} value={form.full_name} onChange={e => setForm({ ...form, full_name: e.target.value })} /></div>
        <div><label className="form-label" htmlFor="staff-username">Username</label><input id="staff-username" className={inputClass} required pattern="[a-z][a-z0-9._-]{2,49}" maxLength={50} placeholder="admin_firstname" value={form.username} onChange={e => setForm({ ...form, username: e.target.value.toLowerCase() })} /><p className="form-help">Lowercase letters, digits, dots, hyphens or underscores; starts with a letter.</p></div>
        <div><label className="form-label" htmlFor="staff-role">Role</label><select id="staff-role" className={inputClass} value={form.role} onChange={e => setForm({ ...form, role: e.target.value as 'admin' | 'faculty' })}>{superAdmin && <option value="admin">Administrator</option>}<option value="faculty">Faculty mentor</option></select></div>
        <div><label className="form-label" htmlFor="staff-email">Contact email (optional)</label><input id="staff-email" type="email" className={inputClass} maxLength={255} value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} /><p className="form-help">Not used for sign-in.</p></div>
        {form.role === 'admin' && <div className="sm:col-span-2"><PermissionPicker idPrefix="new" value={permissions} onChange={setPermissions} /></div>}
      </fieldset><button className={buttonClass} disabled={busy}><UserPlus size={16} aria-hidden="true" />Create account</button></form>
    </Card>
    <Card title="Staff accounts" description="Deactivating, renaming or changing permissions signs the account out everywhere.">
      {failure && <p role="alert" className="text-sm text-[var(--ts-danger)]">{failure}</p>}<p role="status" className="text-sm">{message}</p>
      <Query load={load}>{rows => !rows.length ? <Empty>No staff accounts yet.</Empty> : <div className="table-wrap"><table className="w-full text-sm"><thead><tr>{['Name', 'Username', 'Role', 'Permissions', 'Status', 'Last sign-in', 'Actions'].map(h => <th key={h} className="p-2 text-left">{h}</th>)}</tr></thead><tbody>{rows.map(row => <tr key={row.id} className="border-t align-top">
        <td className="p-2">{row.full_name}{row.id === myId && <span className="block text-xs text-[var(--ts-subtle)]">You</span>}</td>
        <td className="p-2">{row.username ?? <span className="text-[var(--ts-danger)]">Not set: cannot sign in</span>}</td>
        <td className="p-2">{row.role.replace('_', ' ')}</td>
        <td className="p-2 text-xs">{row.role === 'super_admin' ? 'All' : row.role === 'faculty' ? 'Department-scoped' : editing?.id === row.id ? <div className="space-y-2"><PermissionPicker idPrefix={row.id} value={editing.permissions} onChange={p => setEditing({ id: row.id, permissions: p })} /><div className="flex gap-2"><button className="link-button" disabled={busy} onClick={() => act(() => staffAccountsApi.update(row.id, { permissions: editing.permissions }), () => { setEditing(null); setMessage(`Permissions updated for ${row.username}.`); })}>Save</button><button className="link-button" onClick={() => setEditing(null)}>Cancel</button></div></div> : (row.permissions ?? []).map(p => PERMISSION_LABELS[p] ?? p).join(', ') || 'None'}</td>
        <td className="p-2"><Badge status={row.is_active ? 'active' : 'deactivated'}>{row.is_active ? 'Active' : 'Deactivated'}</Badge>{row.must_change_password && <span className="mt-1 block text-xs text-[var(--ts-warning)]">Password change pending</span>}</td>
        <td className="p-2 text-xs">{date(row.last_login_at)}</td>
        <td className="space-y-1 p-2">{canManage(row) ? <>
          <button className="link-button block" disabled={busy} onClick={() => act(() => staffAccountsApi.update(row.id, { is_active: !row.is_active }), () => setMessage(`${row.username ?? row.full_name} ${row.is_active ? 'deactivated' : 'activated'}.`))}>{row.is_active ? 'Deactivate' : 'Activate'}</button>
          <button className="link-button block" disabled={busy || !row.username} onClick={() => act(() => staffAccountsApi.resetPassword(row.id), r => setSecret({ label: `New temporary password for ${row.username}`, value: r.temporary_password }))}>Reset password</button>
          {superAdmin && row.role === 'admin' && editing?.id !== row.id && <button className="link-button block" onClick={() => setEditing({ id: row.id, permissions: row.permissions ?? [] })}>Edit permissions</button>}
          {!row.username && <button className="link-button block" disabled={busy} onClick={() => { const name = window.prompt('Username for this account (for example faculty_name)'); if (name) void act(() => staffAccountsApi.update(row.id, { username: name.trim().toLowerCase() }), () => setMessage('Username assigned.')); }}>Assign username</button>}
        </> : <span className="text-xs text-[var(--ts-subtle)]">{row.role === 'super_admin' ? 'Recover from the server shell' : row.id === myId ? 'Use My account' : '—'}</span>}</td>
      </tr>)}</tbody></table></div>}</Query>
    </Card>
  </div>;
}

/** Academic evidence and institution-association review for faculty and permitted administrators. */
export function VerificationReview() {
  const [status, setStatus] = useState<VerificationStatus>('pending');
  const [revision, setRevision] = useState(0);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [failure, setFailure] = useState('');
  const loadDocs = useCallback(() => { void revision; return staffReviewApi.documents(status); }, [status, revision]);
  const loadRequests = useCallback(() => { void revision; return staffReviewApi.institutionRequests(status); }, [status, revision]);
  async function decide(work: () => Promise<unknown>, done: string) {
    setBusy(true); setFailure(''); setMessage('');
    try { await work(); setMessage(done); setRevision(n => n + 1); }
    catch (error) { setFailure(errorMessage(error)); }
    finally { setBusy(false); }
  }
  const reasonField = (key: string) => <input aria-label="Reason (required to reject)" className={inputClass} placeholder="Reason (required to reject)" maxLength={1000} value={reasons[key] ?? ''} onChange={e => setReasons(r => ({ ...r, [key]: e.target.value }))} />;
  return <div className="space-y-6">
    <div className="flex flex-wrap items-center gap-3"><span className="text-sm font-semibold">Show</span><div className="segmented" role="group" aria-label="Review status">{(['pending', 'verified', 'rejected'] as VerificationStatus[]).map(s => <button key={s} aria-pressed={status === s} onClick={() => setStatus(s)}>{s[0].toUpperCase() + s.slice(1)}</button>)}</div></div>
    {failure && <p role="alert" className="text-sm text-[var(--ts-danger)]">{failure}</p>}<p role="status" className="text-sm text-[var(--ts-success)]">{message}</p>
    <Card title="Academic documents" description="Open the file, compare it with institutional records, then verify or reject with a reason the learner will see. Every file view is audited.">
      <Query load={loadDocs}>{docs => !docs.length ? <Empty>No {status} documents in your scope.</Empty> : <ul className="space-y-3">{docs.map(doc => <li key={doc.id} className="rounded-xl border border-[var(--ts-border)] p-4">
        <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="font-semibold">{doc.title} <span className="font-normal text-[var(--ts-subtle)]">· {DOCUMENT_TYPES[doc.document_type]}</span></p>
          <p className="text-sm text-[var(--ts-muted)]">{doc.student_name}{doc.student_email ? ` (${doc.student_email})` : ''} · {doc.institution ?? 'Institution not given'} · Enrolment {doc.enrollment_number ?? 'not given'}</p>
          <p className="text-xs text-[var(--ts-subtle)]">Uploaded {date(doc.created_at)}{doc.review_reason ? ` · Reason: ${doc.review_reason}` : ''}</p></div>
          <button className={secondaryButtonClass} onClick={() => downloadAuthenticated(`/staff/academic-documents/${doc.id}/file`, 'academic-document').catch(e => setFailure(errorMessage(e)))}><Download size={15} aria-hidden="true" />Open file</button></div>
        {doc.status === 'pending' && <div className="mt-3 grid gap-2 sm:grid-cols-[1fr_auto_auto]">{reasonField(doc.id)}
          <button className={buttonClass} disabled={busy} onClick={() => decide(() => staffReviewApi.reviewDocument(doc.id, 'verified', reasons[doc.id]), 'Document verified.')}>Verify</button>
          <button className={secondaryButtonClass} disabled={busy || !(reasons[doc.id] ?? '').trim()} onClick={() => decide(() => staffReviewApi.reviewDocument(doc.id, 'rejected', reasons[doc.id]), 'Document rejected; the learner sees your reason.')}>Reject</button></div>}
      </li>)}</ul>}</Query>
    </Card>
    <Card title="Institution association requests" description="College learners ask staff to confirm they study at the institution they named. Check the enrolment number against your records.">
      <Query load={loadRequests}>{rows => !rows.length ? <Empty>No {status} requests in your scope.</Empty> : <div className="table-wrap"><table className="w-full text-sm"><thead><tr>{['Learner', 'Institution', 'Enrolment', 'Course', 'Documents', status === 'pending' ? 'Decision' : 'Reason'].map(h => <th key={h} className="p-2 text-left">{h}</th>)}</tr></thead><tbody>{rows.map(row => <tr key={row.user_id} className="border-t align-top">
        <td className="p-2">{row.student_name}<span className="block text-xs text-[var(--ts-subtle)]">{row.student_email}</span></td><td className="p-2">{row.institution}</td><td className="p-2">{row.enrollment_number}</td>
        <td className="p-2">{[row.course, row.branch, row.current_year && (/^\d+$/.test(String(row.current_year).trim()) ? `Year ${row.current_year}` : row.current_year)].filter(Boolean).join(' · ')}</td><td className="p-2">{row.documents}</td>
        <td className="min-w-64 space-y-2 p-2">{row.status === 'pending' ? <>{reasonField('i-' + row.user_id)}<div className="flex gap-2">
          <button className={buttonClass} disabled={busy} onClick={() => decide(() => staffReviewApi.reviewInstitution(row.user_id, 'verified', reasons['i-' + row.user_id]), 'Association verified.')}>Verify</button>
          <button className={secondaryButtonClass} disabled={busy || !(reasons['i-' + row.user_id] ?? '').trim()} onClick={() => decide(() => staffReviewApi.reviewInstitution(row.user_id, 'rejected', reasons['i-' + row.user_id]), 'Request rejected.')}>Reject</button></div></> : row.reason ?? '—'}</td>
      </tr>)}</tbody></table></div>}</Query>
    </Card>
  </div>;
}

export function ContactMessages() {
  const [filter, setFilter] = useState<ContactMessage['status'] | ''>('new');
  const [revision, setRevision] = useState(0);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [failure, setFailure] = useState('');
  const load = useCallback(() => { void revision; return staffAccountsApi.contactMessages(filter || undefined); }, [filter, revision]);
  async function update(row: ContactMessage, status: ContactMessage['status']) {
    setFailure('');
    try { await staffAccountsApi.updateContact(row.id, status, (notes[row.id] ?? row.staff_note ?? '').trim() || null); setRevision(n => n + 1); }
    catch (error) { setFailure(errorMessage(error)); }
  }
  return <Card title="Contact form messages" description="Messages from the public contact page. Reply from your own email client; record what you did here.">
    <div className="flex flex-wrap items-center gap-3"><label htmlFor="contact-filter" className="text-sm font-semibold">Status</label><select id="contact-filter" className={inputClass + ' max-w-48'} value={filter} onChange={e => setFilter(e.target.value as ContactMessage['status'] | '')}><option value="new">New</option><option value="in_progress">In progress</option><option value="closed">Closed</option><option value="">All</option></select></div>
    {failure && <p role="alert" className="text-sm text-[var(--ts-danger)]">{failure}</p>}
    <Query load={load}>{rows => !rows.length ? <Empty>No messages.</Empty> : <ul className="space-y-3">{rows.map(row => <li key={row.id} className="rounded-xl border border-[var(--ts-border)] p-4">
      <div className="flex flex-wrap items-start justify-between gap-2"><div><p className="font-semibold">{row.subject}</p><p className="text-sm text-[var(--ts-muted)]">{row.name} · <a className="underline" href={`mailto:${row.email}`}>{row.email}</a> · {row.topic.replace('_', ' ')} · {date(row.created_at)}</p></div><Badge status={row.status} /></div>
      <p className="mt-3 whitespace-pre-wrap text-sm">{row.message}</p>
      <div className="mt-3 grid gap-2 sm:grid-cols-[1fr_auto_auto]"><input aria-label="Staff note" className={inputClass} placeholder="Internal note" maxLength={2000} value={notes[row.id] ?? row.staff_note ?? ''} onChange={e => setNotes(n => ({ ...n, [row.id]: e.target.value }))} />
        <button className={secondaryButtonClass} onClick={() => update(row, 'in_progress')}>Mark in progress</button><button className={buttonClass} onClick={() => update(row, 'closed')}>Close</button></div>
    </li>)}</ul>}</Query>
  </Card>;
}

export function PlatformOverview() {
  const load = useCallback(() => staffAccountsApi.overview(), []);
  return <Query load={load}>{o => {
    const tiles: [string, number | string, string][] = [
      ['Learners', o.accounts_by_role.student ?? 0, Object.entries(o.learners_by_type).map(([k, v]) => `${k}: ${v}`).join(' · ') || 'No profiles yet'],
      ['Staff', (o.accounts_by_role.faculty ?? 0) + (o.accounts_by_role.admin ?? 0) + (o.accounts_by_role.super_admin ?? 0), `${o.accounts_by_role.admin ?? 0} ${(o.accounts_by_role.admin ?? 0) === 1 ? 'administrator' : 'administrators'} · ${o.accounts_by_role.faculty ?? 0} faculty`],
      ['Pending verification', o.pending_documents + o.pending_institution_requests, `${o.pending_documents} ${o.pending_documents === 1 ? 'document' : 'documents'} · ${o.pending_institution_requests} association ${o.pending_institution_requests === 1 ? 'request' : 'requests'}`],
      ['Awaiting guardian consent', o.minors_awaiting_guardian, 'Learners under 18'],
      ['New contact messages', o.new_contact_messages, 'From the public contact form'],
      ['Database', o.database === 'ok' ? 'Healthy' : 'Unavailable', 'Checked just now'],
    ];
    return <div className="space-y-6">
      {(o.staff_without_username > 0 || o.staff_pending_password_change > 0) && <p className="inline-note" data-tone="warning"><AlertTriangle size={18} aria-hidden="true" />{o.staff_without_username > 0 && `${o.staff_without_username} staff account(s) have no username and cannot sign in; assign one in Staff accounts. `}{o.staff_pending_password_change > 0 && `${o.staff_pending_password_change} account(s) still use a temporary password.`}</p>}
      <div className="dashboard-stats">{tiles.map(([name, value, note]) => <div key={name} className="stat-card"><div><span>{name}</span></div><strong>{value}</strong><p>{note}</p></div>)}</div>
      <Card title="Security in the last 24 hours" description="Administration Logins and account changes. Open the audit log for details.">
        <dl className="profile-details">{[['Administration Logins', 'staff.login'], ['Failed Administration Logins', 'staff.login_failed'], ['Accounts created', 'staff.created'], ['Passwords reset', 'staff.password_reset'], ['Accounts changed', 'staff.updated']].map(([label, key]) => <div key={key}><dt>{label}</dt><dd>{o.security_last_24h[key] ?? 0}</dd></div>)}</dl>
        {(o.security_last_24h['staff.login_failed'] ?? 0) >= 10 && <p className="inline-note" data-tone="warning"><AlertTriangle size={18} aria-hidden="true" />Many failed sign-ins. Check the audit log for repeated usernames; sign-in is throttled automatically.</p>}
      </Card>
    </div>;
  }}</Query>;
}

export function MyStaffAccount({ username, role, permissions }: { username?: string | null; role: string; permissions: string[] }) {
  return <Card title="My account" description="Staff sign in with a username. Passwords are never sent by email.">
    <dl className="profile-details"><div><dt>Username</dt><dd>{username ?? 'Not set'}</dd></div><div><dt>Role</dt><dd>{role.replace('_', ' ')}</dd></div>
      <div><dt>Permissions</dt><dd>{role === 'faculty' ? 'Learners in your assigned departments' : permissions.map(p => PERMISSION_LABELS[p] ?? p).join(', ') || 'None'}</dd></div></dl>
    <Link href="/staff/change-password" className={buttonClass}><ShieldCheck size={16} aria-hidden="true" />Change my password</Link>
  </Card>;
}
