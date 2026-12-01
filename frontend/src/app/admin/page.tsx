'use client';
import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { BadgeCheck, BookOpen, Bot, Building2, ClipboardCheck, Compass, FileText, Gauge, GraduationCap, Library, LifeBuoy, LogOut, Mail, Menu, MonitorSmartphone, ScrollText, ShieldCheck, Sparkles, UserCog, UserRound, Users, X } from 'lucide-react';
import { useRouter } from 'next/navigation';
import { apiRequest } from '@/lib/api';
import { watchSession, logout, isStaff, type AuthUser } from '@/lib/auth';
import { errorMessage } from '@/lib/student-api';
import { Card, Heading, Query, buttonClass, inputClass } from '@/components/student/ui';
import { AcademicImport, AcademicInsights, AuditLog, ReferralQueue, StudentOverview } from '@/components/admin/CampusAdmin';
import { DepartmentsAndFaculty, InstitutionSettings, KioskHealth } from '@/components/admin/Organization';
import { ContactMessages, MyStaffAccount, PlatformOverview, StaffAccounts, VerificationReview } from '@/components/admin/StaffPortal';
import { AssignedStudents } from '@/components/admin/AssignedStudents';
import { StaffAssistant } from '@/components/admin/StaffAssistant';
import { PracticalEvidence } from '@/components/student/PracticalEvidence';

type Row = Record<string, unknown> & { id: string };
const catalogs = {
  Skills: { path: '/admin/skills', template: { name: '', slug: '', category: '', description: '', is_active: true } },
  Careers: { path: '/admin/careers', template: { name: '', slug: '', description: '', is_active: true } },
  Assessments: { path: '/admin/assessments', template: { title: '', description: '', category: '', difficulty: 'beginner', is_active: true } },
  Resources: { path: '/admin/learning-resources', template: { title: '', description: '', url: '', resource_type: 'documentation', difficulty: 'beginner', estimated_duration_minutes: 60, language: 'en', access: 'free', cost_information: '', is_active: true } },
  'Mentor documents': { path: '/mentor/admin/documents', template: { title: '', origin: '', content: '', document_type: 'text', is_active: false } },
};
type Catalog = keyof typeof catalogs;
async function list(path: string) {
  const rows: Row[] = [];
  for (let offset = 0; ; offset += 100) {
    const page = await apiRequest<Row[]>('/api/v1' + path + `?offset=${offset}&limit=100`);
    rows.push(...page);
    if (page.length < 100) return rows;
  }
}
function Editor({ name }: { name: Catalog }) {
  const config = catalogs[name];
  const [revision, setRevision] = useState(0);
  const [selected, setSelected] = useState<string>();
  const [values, setValues] = useState<Record<string, unknown>>({ ...config.template });
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => { void revision; return list(config.path); }, [config.path, revision]);
  return <div className="grid gap-6 lg:grid-cols-2"><Card title={name}><Query load={load}>{rows => <><button className={buttonClass} onClick={() => { setSelected(undefined); setValues({ ...config.template }); setMessage(''); }}>Create new</button>{rows.map(row => <button key={row.id} className="catalog-row" aria-current={selected === row.id ? true : undefined} onClick={() => { setSelected(row.id); setValues(Object.fromEntries(Object.keys(config.template).map(k => [k, row[k] ?? '']))); setMessage(''); }}>{String(row.name ?? row.title)}{row.is_active === false ? ' (inactive)' : ''}<span className="block text-xs text-slate-500">{row.id}</span></button>)}</>}</Query></Card><div className="space-y-5"><Card title={selected ? 'Edit selected record' : 'Create record'}><form className="space-y-3" onSubmit={async e => {
    e.preventDefault(); if (busy) return; setBusy(true); setMessage('');
    try {
      const payload = Object.fromEntries(Object.entries(values).map(([k, v]) => [k, v === '' && ['description', 'cost_information'].includes(k) ? null : v]));
      await apiRequest('/api/v1' + config.path + (selected ? '/' + selected : ''), { method: selected ? 'PUT' : 'POST', body: JSON.stringify(payload) });
      setMessage('Saved.'); setRevision(n => n + 1);
    } catch (error) { setMessage(errorMessage(error)); } finally { setBusy(false); }
  }}><fieldset disabled={busy} className="space-y-3">{Object.entries(values).map(([key, value]) => <label key={key} className="block text-sm capitalize">{key.replaceAll('_', ' ')}{typeof value === 'boolean' ? <input className="ml-3" type="checkbox" checked={value} onChange={e => setValues(v => ({ ...v, [key]: e.target.checked }))} /> : ['description', 'content'].includes(key) ? <textarea className={inputClass} rows={key === 'content' ? 10 : 3} value={String(value)} onChange={e => setValues(v => ({ ...v, [key]: e.target.value }))} /> : <input className={inputClass} type={typeof value === 'number' ? 'number' : 'text'} value={String(value)} onChange={e => setValues(v => ({ ...v, [key]: typeof value === 'number' ? Number(e.target.value) : e.target.value }))} />}</label>)}</fieldset><button disabled={busy} className={buttonClass}>{busy ? 'Saving…' : 'Save record'}</button><p role="status">{message}</p></form></Card>{selected && ['Careers', 'Assessments', 'Resources'].includes(name) && <Relations key={selected} name={name} id={selected} />}</div></div>;
}
function Relations({ name, id }: { name: Catalog; id: string }) {
  const path = name === 'Careers' ? `/admin/careers/${id}/requirements` : name === 'Assessments' ? `/admin/assessments/${id}/questions` : `/admin/learning-resources/${id}/skills`;
  const initial = name === 'Careers' ? { skill_id: '', required_level: 4, importance_weight: 0.5 } : name === 'Assessments' ? { skill_id: '', question_text: '', question_type: 'true_false', correct_answer: true, points: 1, explanation: '' } : { skill_ids: [] };
  const [payload, setPayload] = useState(JSON.stringify(initial, null, 2));
  const [recordId, setRecordId] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  return <Card title={name === 'Careers' ? 'Career skill requirements' : name === 'Assessments' ? 'Assessment questions' : 'Resource skill links'}><p className="text-sm">Use skill IDs from the Skills catalog. Questions become immutable after the first attempt. Resource links replace the full skill list.</p><button className={buttonClass} onClick={async () => { try { const data = await apiRequest('/api/v1' + (name === 'Careers' ? `/admin/careers/${id}` : path)); setMessage(JSON.stringify(data, null, 2)); } catch (e) { setMessage(errorMessage(e)); } }}>Load existing</button>{name !== 'Resources' && <label className="block">Existing record ID (blank to create)<input className={inputClass} value={recordId} onChange={e => setRecordId(e.target.value)} /></label>}<label className="block">Record fields (JSON)<textarea rows={10} className={inputClass} value={payload} onChange={e => setPayload(e.target.value)} /></label><button className={buttonClass} disabled={busy} onClick={async () => { setBusy(true); try { await apiRequest('/api/v1' + path + (recordId ? '/' + recordId.trim() : ''), { method: name === 'Resources' || recordId ? 'PUT' : 'POST', body: JSON.stringify(JSON.parse(payload)) }); setMessage('Saved.'); } catch (e) { setMessage(errorMessage(e)); } finally { setBusy(false); } }}>Save association</button><pre className="whitespace-pre-wrap break-words text-xs" role="status">{message}</pre></Card>;
}

type Account = { id: string; full_name: string; email: string | null; role: string; is_active: boolean; is_verified: boolean; created_at: string };
function Accounts({ superAdmin }: { superAdmin: boolean }) {
  const [viewing, setViewing] = useState<string>();
  const [search, setSearch] = useState('');
  const [term, setTerm] = useState('');
  const [revision, setRevision] = useState(0);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState<string>();
  const load = useCallback(async () => {
    void revision;
    const rows: Account[] = [];
    for (let offset = 0; ; offset += 100) {
      const page = await apiRequest<Account[]>(`/api/v1/admin/users?offset=${offset}&limit=100&search=${encodeURIComponent(term)}`);
      rows.push(...page);
      if (page.length < 100) return rows;
    }
  }, [term, revision]);
  async function update(account: Account, change: { is_active?: boolean }) {
    setBusy(account.id); setMessage('');
    try { await apiRequest('/api/v1/admin/users/' + account.id, { method: 'PATCH', body: JSON.stringify(change) }); setMessage(`Updated ${account.email ?? account.full_name}. Their active sessions were signed out.`); setRevision(n => n + 1); }
    catch (error) { setMessage(errorMessage(error)); }
    finally { setBusy(undefined); }
  }
  return <Card title="Accounts"><p className="text-sm">Find learner accounts, open an operational overview, and activate or deactivate access. Staff accounts are provisioned in Staff accounts{superAdmin ? '' : ' by a super administrator'}. Changes sign the account out of all sessions.</p>
    <form className="flex flex-wrap gap-3" onSubmit={e => { e.preventDefault(); setTerm(search.trim()); }}><label className="sr-only" htmlFor="account-search">Search by name or email</label><input id="account-search" className={inputClass + ' max-w-md'} placeholder="Search by name or email" value={search} maxLength={200} onChange={e => setSearch(e.target.value)} /><button className={buttonClass}>Search</button></form>
    <p role="status">{message}</p>
    <Query load={load}>{rows => !rows.length ? <p>No matching accounts.</p> : <div className="table-wrap"><table className="w-full"><thead><tr>{['Name', 'Email', 'Role', 'Verified', 'Status', 'Actions'].map(h => <th key={h} className="p-2">{h}</th>)}</tr></thead><tbody>{rows.map(a => <tr key={a.id} className="border-t">
      <td className="p-2">{a.full_name}</td><td className="p-2 break-all">{a.email ?? '—'}</td><td className="p-2">{a.role.replace('_', ' ')}</td><td className="p-2">{a.is_verified ? 'Yes' : 'No'}</td><td className="p-2">{a.is_active ? 'Active' : 'Deactivated'}</td>
      <td className="space-x-2 p-2">{a.role === 'student' && <button className="link-button" onClick={() => setViewing(a.id)}>Overview</button>}{a.role === 'student' && <button className="link-button" disabled={busy === a.id} onClick={() => update(a, { is_active: !a.is_active })}>{a.is_active ? 'Deactivate' : 'Activate'}</button>}{a.role !== 'student' && <span className="text-xs text-slate-500">Manage in Staff accounts</span>}</td>
    </tr>)}</tbody></table></div>}</Query>{viewing && <StudentOverview key={viewing} id={viewing} onClose={() => setViewing(undefined)} />}</Card>;
}
type MentorReadiness = { configured: boolean; ready: boolean; active_documents: number; indexed_documents: number; message: string };
type SyncResult = { dry_run: boolean; created: number; updated: number; unchanged: number; deactivated: number };
function CatalogSync({ onDone }: { onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState('');
  const [failure, setFailure] = useState('');
  async function run(dryRun: boolean) {
    setBusy(true); setResult(''); setFailure('');
    try {
      const r = await apiRequest<SyncResult>(`/api/v1/mentor/admin/knowledge/sync${dryRun ? '?dry_run=true' : ''}`, { method: 'POST' });
      setResult(`${r.dry_run ? 'Preview' : 'Synced'}: ${r.created} new, ${r.updated} updated, ${r.unchanged} unchanged, ${r.deactivated} deactivated.`);
      if (!r.dry_run) onDone();
    } catch (error) { setFailure(errorMessage(error)); } finally { setBusy(false); }
  }
  return <div className="mt-3 space-y-2 border-t border-purple-100 pt-3"><p>Index active careers and learning resources from the catalog as Mentor documents. Only catalog facts are used; documents written here are not changed.</p><div className="flex flex-wrap gap-2"><button className={buttonClass} disabled={busy} onClick={() => run(true)}>Preview catalog sync</button><button className={buttonClass} disabled={busy} onClick={() => run(false)}>Sync catalog to Mentor</button></div>{busy && <p role="status">Working…</p>}{result && <p role="status">{result}</p>}{failure && <p role="alert" className="text-red-700">{failure}</p>}</div>;
}
function MentorStatus() {
  const [revision, setRevision] = useState(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(() => apiRequest<MentorReadiness>('/api/v1/mentor/admin/status'), [revision]);
  return <Card title="AI Mentor readiness"><Query load={load}>{s => <div className="space-y-1 text-sm"><p className="font-semibold">{s.ready ? 'Ready' : 'Not ready'}</p><p>Provider configured: {s.configured ? 'yes' : 'no'}</p><p>Active documents: {s.active_documents} · Indexed with the current embedding model: {s.indexed_documents}</p><p>{s.message}</p>{s.configured && s.indexed_documents < s.active_documents && <p>Re-save older documents to re-index them with the current embedding model.</p>}<p className="text-xs text-slate-500">Provider credentials are set on the server (MENTOR_* environment variables) and are never shown here.</p></div>}</Query><CatalogSync onDone={() => setRevision(r => r + 1)} /></Card>;
}
type Section = Catalog | 'AI assistant' | 'Assigned learners' | 'Practical evidence' | 'Platform overview' | 'Accounts' | 'Staff accounts' | 'Verification' | 'Support queue' | 'Contact messages' | 'Academic data' | 'Audit log' | 'Institution' | 'Kiosks' | 'My account';
const sectionIcons: Record<Section, typeof LifeBuoy> = {
  'AI assistant': Bot, 'Assigned learners': GraduationCap, 'Practical evidence': ClipboardCheck,
  'Platform overview': Gauge, 'Staff accounts': UserCog, Verification: BadgeCheck, 'Contact messages': Mail, 'My account': UserRound,
  'Support queue': LifeBuoy, 'Academic data': GraduationCap, 'Audit log': ScrollText, Accounts: Users, Institution: Building2,
  Kiosks: MonitorSmartphone, Skills: Sparkles, Careers: Compass, Assessments: ClipboardCheck, Resources: Library, 'Mentor documents': FileText,
};
const sectionDescriptions: Record<Section, string> = {
  'AI assistant': 'Analytics, cohort insights, verification help, knowledge-base answers and portal guidance, limited to what your role may see.',
  'Assigned learners': 'Learners in your scope, shared progress reports and your activity history.',
  'Practical evidence': 'Review projects and grade coding exercises using verified test results.',
  'Platform overview': 'Platform health, pending work and security events across the whole deployment.',
  'Staff accounts': 'Provision faculty and administrator accounts, grant permissions and reset passwords.',
  Verification: 'Review academic evidence and institution association requests. Only staff decisions change verification status.',
  'Contact messages': 'Messages sent through the public contact form.',
  'My account': 'Your username, role, permissions and password.',
  'Support queue': 'Requests from students who asked a person for help. Wellbeing requests carry a crisis notice.',
  'Academic data': 'Cohort-level analytics with small-group suppression, and the validated academic record import.',
  'Audit log': 'Who accessed or changed student data, newest first. Tokens and message contents are never stored.',
  Accounts: 'Find learner accounts, open an operational overview, and manage access.',
  Institution: 'Institution settings, departments and the departments each faculty mentor can see.',
  Kiosks: 'Registered campus kiosks and their latest heartbeat.',
  Skills: 'The skills catalog used by assessments, career requirements and resources.',
  Careers: 'Career paths and the skill levels each one requires.',
  Assessments: 'Assessments and their questions. Questions become read-only after the first attempt.',
  Resources: 'Learning resources recommended in roadmaps, with their linked skills.',
  'Mentor documents': 'Approved documents the AI Mentor may cite, and the catalog sync.',
};
/** Navigation follows the backend permission model; the API enforces the same rules. */
export function staffSections(role: string, permissions: string[]): { title: string; items: Section[] }[] {
  const has = (permission: string) => role === 'super_admin' || permissions.includes(permission);
  if (role === 'faculty') return [{ title: 'Mentoring', items: ['Assigned learners', 'Support queue', 'Verification', 'Practical evidence', 'Academic data'] }, { title: 'Assistant', items: ['AI assistant'] }, { title: 'Account', items: ['My account'] }];
  const groups: { title: string; items: Section[] }[] = [
    { title: 'Overview', items: role === 'super_admin' ? ['Platform overview'] : [] },
    { title: 'Mentoring', items: [...(has('support.manage') ? ['Support queue'] as Section[] : []), ...(has('academic.verify') ? ['Verification', 'Practical evidence'] as Section[] : []), 'Academic data', ...(has('support.manage') ? ['Contact messages'] as Section[] : [])] },
    { title: 'Governance', items: [...(has('learners.manage') ? ['Accounts', 'Assigned learners'] as Section[] : []), ...(role === 'super_admin' || has('faculty.provision') ? ['Staff accounts'] as Section[] : []), ...(has('audit.view') ? ['Audit log'] as Section[] : []), ...(has('institution.manage') ? ['Institution', 'Kiosks'] as Section[] : [])] },
    { title: 'Content catalogs', items: has('content.manage') ? Object.keys(catalogs) as Catalog[] : [] },
    { title: 'Assistant', items: ['AI assistant'] },
    { title: 'Account', items: ['My account'] },
  ];
  return groups.filter(group => group.items.length);
}
export default function AdminPage() {
  const router = useRouter();
  const [access, setAccess] = useState('loading');
  const [user, setUser] = useState<AuthUser | null>(null);
  const [chosen, setSection] = useState<Section | null>(null);
  const [open, setOpen] = useState(false);
  const [leaving, setLeaving] = useState(false);
  useEffect(() => watchSession(session => {
    if (!session) { router.replace('/staff/login'); setAccess('denied'); return; }
    // A temporary password must be replaced before any staff work (the API enforces this too).
    if (isStaff(session.user) && session.user.must_change_password) { router.replace('/staff/change-password'); return; }
    setUser(session.user); setAccess(isStaff(session.user) ? 'allowed' : 'denied');
  }), [router]);
  useEffect(() => {
    if (!open) return;
    const key = (event: KeyboardEvent) => { if (event.key === 'Escape') setOpen(false); };
    document.addEventListener('keydown', key);
    return () => document.removeEventListener('keydown', key);
  }, [open]);
  if (access !== 'allowed' || !user) return <main className="staff-app page-status">{access === 'loading' ? <p role="status">Checking staff access…</p> : <div className="max-w-md space-y-4"><h1 className="text-2xl font-semibold">Staff access required.</h1><p className="text-[#5b6578]">This area is for faculty mentors and administrators. Students can find everything in their workspace.</p><Link className={buttonClass} href="/dashboard">Go to my workspace</Link></div>}</main>;
  const role = user.role ?? '';
  const name = user.full_name;
  const faculty = role === 'faculty';
  const superAdmin = role === 'super_admin';
  const groups = staffSections(role, user.permissions ?? []);
  const available = groups.flatMap(group => group.items);
  const section: Section = chosen && available.includes(chosen) ? chosen : available[0];
  const roleLabel = role === 'super_admin' ? 'Super administrator' : faculty ? 'Faculty mentor' : 'Administrator';
  async function signOut() { setLeaving(true); try { await logout(); router.replace('/'); } catch { setLeaving(false); } }
  return <div className="student-app staff-app">
    <a href="#staff-main" className="student-skip">Skip to content</a>
    <aside id="staff-sidebar" aria-label="Staff portal" className={`student-sidebar ${open ? 'is-open' : ''}`}>
      <Link href="/" className="student-brand" title="Trialshopy home"><span className="brand-mark"><BookOpen size={22} /></span><span className="nav-label">Trialshopy<span className="brand-caption">{faculty ? 'FACULTY PORTAL' : 'ADMINISTRATION'}</span></span></Link>
      <button className="mobile-close student-icon-button" aria-label="Close navigation" onClick={() => setOpen(false)}><X size={20} /></button>
      <nav aria-label="Administration sections">{groups.map(group => <div className="nav-group" key={group.title}><p className="nav-group-title">{group.title}</p>{group.items.map(item => { const Icon = sectionIcons[item]; return <button key={item} type="button" className="student-nav-link" aria-current={section === item ? 'page' : undefined} onClick={() => { setSection(item); setOpen(false); }}><Icon size={19} aria-hidden="true" /><span className="nav-label">{item}</span></button>; })}</div>)}</nav>
      <div className="sidebar-bottom"><div className="mentor-note nav-label"><ShieldCheck size={20} /><strong>Privacy by design</strong><p>Mentor conversations and detailed marks are never shown here. Every access to student data is audited.</p></div></div>
    </aside>
    {open && <button tabIndex={-1} aria-label="Close navigation overlay" onClick={() => setOpen(false)} className="student-overlay" />}
    <div className="student-workspace" inert={open ? true : undefined}>
      <header className="student-topbar"><div className="flex min-w-0 items-center gap-3"><button aria-label="Open navigation" aria-controls="staff-sidebar" aria-expanded={open} onClick={() => setOpen(true)} className="student-icon-button mobile-menu"><Menu size={21} /></button><span className="topbar-context staff-context"><span className="crumb-parent">{faculty ? 'Faculty portal' : 'Administration'} <span>/</span> </span><strong>{section}</strong></span></div>
        <div className="staff-actions"><span className="staff-role">{roleLabel}</span><Link href="/">Trialshopy home</Link><span className="student-avatar" aria-hidden="true">{(name || '?').slice(0, 1).toUpperCase()}</span><button className="button-secondary" disabled={leaving} onClick={signOut}><LogOut size={16} aria-hidden="true" />{leaving ? 'Logging out…' : 'Log out'}</button></div></header>
      <main id="staff-main" tabIndex={-1} className="student-main space-y-6">
        <Heading kicker={faculty ? 'FACULTY MENTOR PORTAL' : 'TRIALSHOPY ADMINISTRATION'} description={sectionDescriptions[section]}>{faculty ? 'Faculty mentor portal' : 'Administration'}</Heading>
        {section === 'AI assistant' ? <StaffAssistant /> : section === 'Assigned learners' ? <AssignedStudents /> : section === 'Practical evidence' ? <PracticalEvidence staff /> : section === 'Platform overview' ? <PlatformOverview /> : section === 'Staff accounts' ? <StaffAccounts superAdmin={superAdmin} myId={user.id} /> : section === 'Verification' ? <VerificationReview /> : section === 'Contact messages' ? <ContactMessages /> : section === 'My account' ? <MyStaffAccount username={user.username} role={role} permissions={user.permissions ?? []} /> : section === 'Support queue' ? <ReferralQueue admin={!faculty} /> : section === 'Institution' ? <div className="space-y-6"><InstitutionSettings /><DepartmentsAndFaculty /></div> : section === 'Kiosks' ? <KioskHealth /> : section === 'Academic data' ? <div className="space-y-6"><AcademicInsights />{(user.permissions ?? []).includes('academic.import') && <AcademicImport />}</div> : section === 'Audit log' ? <AuditLog /> : section === 'Accounts' ? <Accounts superAdmin={superAdmin} /> : <>{section === 'Mentor documents' && <MentorStatus />}<Editor key={section} name={section} /></>}
      </main>
      <footer className="student-footer">Trialshopy staff portal <span>Signed in as {roleLabel.toLowerCase()}</span></footer>
    </div>
  </div>;
}
