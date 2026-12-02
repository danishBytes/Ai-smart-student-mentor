'use client';
import { useCallback, useState } from 'react';
import { apiRequest } from '@/lib/api';
import { errorMessage } from '@/lib/student-api';
import { Badge, Card, Empty, Query, buttonClass, inputClass, label, secondaryButtonClass } from '@/components/student/ui';
import { KeyRound, RefreshCw } from 'lucide-react';

const api = <T,>(path: string, init?: RequestInit) => apiRequest<T>('/api/v1' + path, init);
const json = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) });

type Institution = { name: string; short_name: string | null; support_contact: string | null; privacy_contact: string | null; kiosk_idle_seconds: number; aggregate_min_group_size: number; updated_at: string | null };
function InstitutionForm({ initial }: { initial: Institution }) {
  const [values, setValues] = useState(initial);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const text = (key: 'name' | 'short_name' | 'support_contact' | 'privacy_contact', title: string, max: number) =>
    <label className="block">{title}<input className={inputClass} maxLength={max} value={values[key] ?? ''} onChange={e => setValues(v => ({ ...v, [key]: e.target.value }))} /></label>;
  return <form className="space-y-3 text-sm" onSubmit={async e => {
    e.preventDefault(); setBusy(true); setMessage('');
    try {
      const saved = await api<Institution>('/admin/institution', json('PUT', { name: values.name, short_name: values.short_name || null, support_contact: values.support_contact || null, privacy_contact: values.privacy_contact || null, kiosk_idle_seconds: Number(values.kiosk_idle_seconds), aggregate_min_group_size: Number(values.aggregate_min_group_size) }));
      setValues(saved); setMessage('Saved. Kiosks use the new timeout within a minute or on their next restart.');
    } catch (error) { setMessage(errorMessage(error)); } finally { setBusy(false); }
  }}><fieldset disabled={busy} className="grid gap-3 sm:grid-cols-2">
      {text('name', 'Institution name', 200)}{text('short_name', 'Short name', 40)}{text('support_contact', 'Student support contact', 200)}{text('privacy_contact', 'Privacy / grievance contact', 200)}
      <label className="block">Kiosk inactivity timeout (seconds, 30–600)<input className={inputClass} type="number" min={30} max={600} value={values.kiosk_idle_seconds} onChange={e => setValues(v => ({ ...v, kiosk_idle_seconds: Number(e.target.value) }))} /></label>
      <label className="block">Smallest group shown in summaries (5–100)<input className={inputClass} type="number" min={5} max={100} value={values.aggregate_min_group_size} onChange={e => setValues(v => ({ ...v, aggregate_min_group_size: Number(e.target.value) }))} /><span className="field-hint">Groups smaller than this are hidden to protect privacy. It can’t go below 5.</span></label>
    </fieldset><div className="button-row"><button className={buttonClass} disabled={busy}>{busy ? 'Saving…' : 'Save institution settings'}</button><p role="status" className="status-ok">{message}</p></div>
    {values.updated_at && <p className="meta">Last changed {new Date(values.updated_at).toLocaleString()}. Changes are recorded in the audit log.</p>}</form>;
}

type Department = { id: string; code: string; name: string; is_active: boolean; students?: number; faculty?: number };
type Faculty = { id: string; full_name: string; email: string; is_active: boolean; departments: { id: string; code: string; name: string }[] };
function FacultyRow({ member, departments, onSaved }: { member: Faculty; departments: Department[]; onSaved: (m: string) => void }) {
  const [chosen, setChosen] = useState(() => new Set(member.departments.map(d => d.id)));
  const [busy, setBusy] = useState(false);
  return <tr className="border-t align-top"><td className="p-2">{member.full_name}<br /><span className="text-xs text-slate-500 break-all">{member.email}</span></td>
    <td className="p-2"><fieldset><legend className="sr-only">Departments for {member.full_name}</legend><div className="flex flex-wrap gap-3">{departments.map(d => <label key={d.id} className="inline-flex items-center gap-1"><input type="checkbox" checked={chosen.has(d.id)} onChange={e => setChosen(s => { const n = new Set(s); if (e.target.checked) n.add(d.id); else n.delete(d.id); return n; })} />{d.code}</label>)}</div></fieldset>{!chosen.size && <p className="mt-1 text-xs text-[var(--ts-warning)]">No department yet — they only see requests assigned to them.</p>}</td>
    <td className="p-2"><button className={secondaryButtonClass} disabled={busy} onClick={async () => { setBusy(true); try { await api(`/admin/faculty/${member.id}/departments`, json('PUT', { department_ids: [...chosen] })); onSaved(`Updated access for ${member.full_name}.`); } catch (e) { onSaved(errorMessage(e)); } finally { setBusy(false); } }}>Save access</button></td></tr>;
}
export function DepartmentsAndFaculty() {
  const [revision, setRevision] = useState(0);
  const [message, setMessage] = useState('');
  const [draft, setDraft] = useState({ code: '', name: '' });
  const load = useCallback(async () => { void revision; return { departments: await api<Department[]>('/admin/departments'), faculty: await api<Faculty[]>('/admin/faculty') }; }, [revision]);
  return <Card title="Departments and faculty access" description="Faculty mentors only see requests and summaries for the departments ticked here, plus requests assigned to them. Put a learner in a department from their overview under Accounts.">
    <p role="status" className="meta">{message}</p>
    <form className="soft-panel flex flex-wrap items-end gap-3" onSubmit={async e => { e.preventDefault(); setMessage(''); try { await api('/admin/departments', json('POST', draft)); setDraft({ code: '', name: '' }); setRevision(n => n + 1); setMessage('Department added.'); } catch (error) { setMessage(errorMessage(error)); } }}>
      <label>Code<input className={inputClass} required maxLength={20} value={draft.code} onChange={e => setDraft(d => ({ ...d, code: e.target.value }))} /></label>
      <label className="grow">Name<input className={inputClass} required maxLength={200} value={draft.name} onChange={e => setDraft(d => ({ ...d, name: e.target.value }))} /></label>
      <button className={buttonClass}>Add department</button></form>
    <Query load={load}>{({ departments, faculty }) => <div className="space-y-4">
      <div className="table-wrap"><table className="w-full min-w-[480px]"><caption className="sr-only">Departments</caption><thead><tr><th scope="col" className="p-2">Code</th><th scope="col">Name</th><th scope="col">Students</th><th scope="col">Faculty</th><th scope="col">Status</th></tr></thead><tbody>{departments.map(d => <tr key={d.id} className="border-t"><td className="p-2 font-semibold">{d.code}</td><td>{d.name}</td><td>{d.students ?? '—'}</td><td>{d.faculty ?? '—'}</td><td><span className="flex flex-wrap items-center gap-2"><Badge status={d.is_active ? 'active' : 'deactivated'}>{d.is_active ? 'Active' : 'Inactive'}</Badge><button className="link-button !ml-0" onClick={async () => { try { await api(`/admin/departments/${d.id}`, json('PUT', { code: d.code, name: d.name, is_active: !d.is_active })); setRevision(n => n + 1); } catch (e) { setMessage(errorMessage(e)); } }}>{d.is_active ? 'Deactivate' : 'Activate'}</button></span></td></tr>)}</tbody></table></div>
      {!faculty.length ? <Empty>No faculty accounts yet.</Empty> : <div className="table-wrap"><table className="w-full min-w-[600px]"><caption className="sr-only">Faculty department access</caption><thead><tr><th scope="col" className="p-2">Faculty member</th><th scope="col">Departments</th><th scope="col"><span className="sr-only">Actions</span></th></tr></thead><tbody>{faculty.map(f => <FacultyRow key={f.id} member={f} departments={departments.filter(d => d.is_active)} onSaved={m => { setMessage(m); setRevision(n => n + 1); }} />)}</tbody></table></div>}
    </div>}</Query></Card>;
}

export function InstitutionSettings() {
  const load = useCallback(() => api<Institution>('/admin/institution'), []);
  return <Card title="Institution details"><Query load={load}>{data => <InstitutionForm initial={data} />}</Query></Card>;
}

export function StudentDepartment({ id, current }: { id: string; current: string | null }) {
  const load = useCallback(() => api<Department[]>('/admin/departments'), []);
  const [value, setValue] = useState(current ?? '');
  const [message, setMessage] = useState('');
  return <Query load={load}>{departments => <div className="flex flex-wrap items-end gap-2 text-sm"><label>Department<select className={inputClass} value={value} onChange={e => setValue(e.target.value)}><option value="">Not assigned</option>{departments.map(d => <option key={d.id} value={d.id}>{d.code} · {d.name}</option>)}</select></label><button className={buttonClass} onClick={async () => { setMessage(''); try { await api(`/admin/students/${id}/department`, json('PUT', { department_id: value || null })); setMessage('Department saved.'); } catch (e) { setMessage(errorMessage(e)); } }}>Save department</button><p role="status">{message}</p></div>}</Query>;
}

type Kiosk = { id: string; name: string; location: string | null; is_active: boolean; status: string; last_heartbeat_at: string | null; heartbeat_count: number; last_status: null | { app_version: string; session_active: boolean; language: string; speech_recognition: boolean; speech_synthesis: boolean; online: boolean; screen: string | null; errors_since_last: number; last_error_code: string | null; uptime_seconds: number | null } };
type KioskList = { devices: Kiosk[]; counts: Record<string, number>; thresholds: { online_seconds: number; stale_seconds: number } };
export function KioskHealth() {
  const [revision, setRevision] = useState(0);
  const [draft, setDraft] = useState({ name: '', location: '' });
  const [secret, setSecret] = useState('');
  const [message, setMessage] = useState('');
  const load = useCallback(() => { void revision; return api<KioskList>('/admin/kiosks'); }, [revision]);
  return <Card title="Campus kiosks" description="Each kiosk checks in every minute with basic health details such as its app version, screen size and any errors. No learner names, answers or audio are ever sent.">
    <form className="soft-panel flex flex-wrap items-end gap-3" onSubmit={async e => { e.preventDefault(); setMessage(''); setSecret(''); try { const r = await api<Kiosk & { device_token: string }>('/admin/kiosks', json('POST', { name: draft.name, location: draft.location || null })); setSecret(r.device_token); setDraft({ name: '', location: '' }); setRevision(n => n + 1); } catch (error) { setMessage(errorMessage(error)); } }}>
      <label>Kiosk name<input className={inputClass} required minLength={2} maxLength={100} value={draft.name} onChange={e => setDraft(d => ({ ...d, name: e.target.value }))} /></label>
      <label className="grow">Location<input className={inputClass} maxLength={200} value={draft.location} onChange={e => setDraft(d => ({ ...d, location: e.target.value }))} /></label>
      <button className={buttonClass}>Register kiosk</button></form>
    {secret && <div role="alert" className="secret-box"><KeyRound size={18} aria-hidden="true" /><div className="min-w-0 flex-1 text-sm"><p className="font-semibold">Kiosk setup link (shown once)</p><p>On the kiosk itself, open this address once. The kiosk then remembers it and hides it from the address bar.</p><code className="break-all">/kiosk#device={secret}</code></div></div>}
    <p role="status" className="meta">{message}</p>
    <div className="flex justify-end"><button className="button-secondary" onClick={() => setRevision(n => n + 1)}><RefreshCw size={15} aria-hidden="true" />Refresh status</button></div>
    <Query load={load}>{data => !data.devices.length ? <Empty>No kiosks yet. Add your first one above.</Empty> : <>
      <p className="meta">{Object.entries(data.counts).map(([k, v]) => `${v} ${label(k)}`).join(' · ')} · “Online” means it checked in within {data.thresholds.online_seconds / 60} min; “offline” after {data.thresholds.stale_seconds / 60} min.</p>
      <div className="table-wrap"><table className="w-full min-w-[760px]"><caption className="sr-only">Kiosk status</caption><thead><tr><th scope="col" className="p-2">Kiosk</th><th scope="col">Status</th><th scope="col">Last seen</th><th scope="col">Details</th><th scope="col"><span className="sr-only">Actions</span></th></tr></thead><tbody>{data.devices.map(k => <tr key={k.id} className="border-t align-top">
        <td className="p-2"><strong>{k.name}</strong><br /><span className="text-xs text-slate-500">{k.location ?? 'No location'}</span></td>
        <td className="p-2"><Badge status={k.status === 'degraded' ? 'stale' : k.status}>{label(k.status)}</Badge></td>
        <td className="p-2">{k.last_heartbeat_at ? new Date(k.last_heartbeat_at).toLocaleString() : 'Never'}</td>
        <td className="p-2 text-xs">{k.last_status ? <>Version {k.last_status.app_version} · {k.last_status.session_active ? 'in use' : 'idle'} · {k.last_status.language} · speech-to-text {k.last_status.speech_recognition ? 'available' : 'unavailable'} · {k.last_status.screen ?? 'screen unknown'}{k.last_status.errors_since_last ? ` · ${k.last_status.errors_since_last} errors (${k.last_status.last_error_code ?? 'unknown'})` : ''}{!k.last_status.online && ' · no internet connection'}</> : '—'}</td>
        <td className="space-x-2 p-2"><button className="link-button" onClick={async () => { try { await api(`/admin/kiosks/${k.id}`, json('PATCH', { is_active: !k.is_active })); setRevision(n => n + 1); } catch (e) { setMessage(errorMessage(e)); } }}>{k.is_active ? 'Deactivate' : 'Activate'}</button><button className="link-button" onClick={async () => { try { const r = await api<{ device_token: string }>(`/admin/kiosks/${k.id}/rotate-token`, { method: 'POST' }); setSecret(r.device_token); } catch (e) { setMessage(errorMessage(e)); } }}>New setup link</button></td>
      </tr>)}</tbody></table></div></>}</Query>
    <ReadinessStatus /></Card>;
}

type Ready = { status: string; checks: Record<string, string> };
function ReadinessStatus() {
  const load = useCallback(async () => {
    const base = (process.env.NEXT_PUBLIC_API_URL ?? '').replace(/\/$/, '');
    const response = await fetch(`${base}/health/ready`);
    return await response.json() as Ready;
  }, []);
  return <div className="mt-2 flex flex-wrap items-center gap-3 border-t border-[var(--ink-150)] pt-4 text-sm"><p className="font-semibold text-[var(--ink-900)]">System status</p><Query load={load}>{r => <><Badge status={r.status === 'ready' ? 'ready' : 'offline'}>{r.status === 'ready' ? 'All systems ready' : 'Needs attention'}</Badge><span className="meta">{Object.entries(r.checks).map(([k, v]) => `${label(k)}: ${label(v)}`).join(' · ')}</span></>}</Query></div>;
}

type Scope = { unrestricted: boolean; departments: { code: string; name: string }[]; note: string };
export function StaffScopeNote() {
  const load = useCallback(() => api<Scope>('/staff/me/scope'), []);
  return <Query load={load}>{s => <p className="inline-note">{s.unrestricted ? 'You can see every department.' : s.departments.length ? `Your departments: ${s.departments.map(d => `${d.code} (${d.name})`).join(', ')}.` : 'You are not assigned to a department yet; ask an administrator.'} {s.note}</p>}</Query>;
}

export function AssignToFaculty({ referralId, departmentId, onDone }: { referralId: string; departmentId: string | null; onDone: (message: string) => void }) {
  const load = useCallback(() => api<Faculty[]>('/admin/faculty'), []);
  const [value, setValue] = useState('');
  return <Query load={load}>{faculty => {
    const eligible = faculty.filter(f => f.is_active && departmentId && f.departments.some(d => d.id === departmentId));
    if (!departmentId) return <p className="meta">This learner has no department yet, so only an administrator can take the request.</p>;
    return <div className="flex flex-wrap items-end gap-2"><label>Assign to faculty<select className={inputClass} value={value} onChange={e => setValue(e.target.value)}><option value="">Choose…</option>{eligible.map(f => <option key={f.id} value={f.id}>{f.full_name}</option>)}</select></label><button className={secondaryButtonClass} disabled={!value} onClick={async () => { try { await api(`/staff/referrals/${referralId}`, json('PATCH', { assign_to: value, status: 'in_review' })); onDone('Assigned.'); } catch (e) { onDone(errorMessage(e)); } }}>Assign</button>{!eligible.length && <span className="meta">No faculty in this department.</span>}</div>;
  }}</Query>;
}
