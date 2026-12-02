'use client';
import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { AlertTriangle, BadgeCheck, Bot, Building2, ClipboardCheck, Compass, FileText, Gauge, GraduationCap, Library, LifeBuoy, LogOut, Mail, Menu, MonitorSmartphone, Plus, ScrollText, ShieldCheck, Sparkles, UserCog, UserRound, Users, X } from 'lucide-react';
import { useRouter } from 'next/navigation';
import { apiRequest } from '@/lib/api';
import { watchSession, logout, isStaff, type AuthUser } from '@/lib/auth';
import { errorMessage } from '@/lib/student-api';
import { Badge, Card, Empty, Heading, Query, buttonClass, inputClass } from '@/components/student/ui';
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
type FieldMeta = { label: string; hint?: string; options?: [string, string][] };
const LEVELS: [string, string][] = [['beginner', 'Beginner'], ['intermediate', 'Intermediate'], ['advanced', 'Advanced']];
/** Friendly labels and choices for catalog fields; values sent to the API are unchanged. */
const FIELDS: Record<string, FieldMeta> = {
  name: { label: 'Name' }, title: { label: 'Title' },
  slug: { label: 'Short web name', hint: 'Lowercase words joined by hyphens, for example data-analyst.' },
  category: { label: 'Category', hint: 'Used to group items, for example Programming.' },
  description: { label: 'Description' },
  is_active: { label: 'Visible to learners' },
  difficulty: { label: 'Level', options: LEVELS },
  url: { label: 'Link', hint: 'The full web address, starting with https://' },
  resource_type: { label: 'Format', options: [['course', 'Course'], ['documentation', 'Documentation'], ['book', 'Book'], ['exercise', 'Practice'], ['video', 'Video'], ['article', 'Article'], ['project', 'Project']] },
  estimated_duration_minutes: { label: 'Study time (minutes)' },
  language: { label: 'Language code', hint: 'For example en for English or hi for Hindi.' },
  access: { label: 'Cost', options: [['free', 'Free'], ['freemium', 'Free to audit'], ['paid', 'Paid'], ['subscription', 'Subscription'], ['unknown', 'Not sure']] },
  cost_information: { label: 'Cost details (optional)' },
  origin: { label: 'Source', hint: 'Where this text comes from, for example a department handbook.' },
  content: { label: 'Document text' },
  document_type: { label: 'Text format', options: [['text', 'Plain text'], ['markdown', 'Markdown'], ['html', 'HTML']] },
};
const fieldLabel = (key: string) => FIELDS[key]?.label ?? key.replaceAll('_', ' ');
const rowSummary = (row: Row) => [row.category, row.difficulty, row.slug].filter(Boolean).map(String).join(' · ');

function Editor({ name }: { name: Catalog }) {
  const config = catalogs[name];
  const [revision, setRevision] = useState(0);
  const [selected, setSelected] = useState<string>();
  const [values, setValues] = useState<Record<string, unknown>>({ ...config.template });
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState('');
  const load = useCallback(() => { void revision; return list(config.path); }, [config.path, revision]);
  const singular = name === 'Mentor documents' ? 'document' : name.toLowerCase().replace(/s$/, '');
  return <div className="grid gap-6 lg:grid-cols-[minmax(0,.9fr)_minmax(0,1.1fr)]"><Card title={name} actions={<button className={buttonClass} onClick={() => { setSelected(undefined); setValues({ ...config.template }); setMessage(''); }}><Plus size={16} aria-hidden="true" />New {singular}</button>}><Query load={load}>{rows => { const term = filter.trim().toLowerCase(); const shown = rows.filter(row => !term || String(row.name ?? row.title).toLowerCase().includes(term)); return <>
    <label className="sr-only" htmlFor={`catalog-filter-${name}`}>Filter {name.toLowerCase()}</label><input id={`catalog-filter-${name}`} className={inputClass} placeholder={`Filter ${rows.length} ${name.toLowerCase()}…`} value={filter} onChange={e => setFilter(e.target.value)} />
    <div className="catalog-list">{!shown.length ? <Empty>Nothing matches that filter.</Empty> : shown.map(row => <button key={row.id} className="catalog-row" aria-current={selected === row.id ? true : undefined} onClick={() => { setSelected(row.id); setValues(Object.fromEntries(Object.keys(config.template).map(k => [k, row[k] ?? '']))); setMessage(''); }}>{String(row.name ?? row.title)}{row.is_active === false ? ' (hidden)' : ''}{rowSummary(row) && <span className="block text-xs text-[var(--ink-500)]">{rowSummary(row)}</span>}</button>)}</div></>; }}</Query></Card><div className="space-y-6"><Card title={selected ? `Edit ${singular}` : `New ${singular}`} description={selected ? 'Changes are saved for everyone straight away.' : 'Fill in the details, then save.'}><form className="space-y-4" onSubmit={async e => {
    e.preventDefault(); if (busy) return; setBusy(true); setMessage('');
    try {
      const payload = Object.fromEntries(Object.entries(values).map(([k, v]) => [k, v === '' && ['description', 'cost_information'].includes(k) ? null : v]));
      await apiRequest('/api/v1' + config.path + (selected ? '/' + selected : ''), { method: selected ? 'PUT' : 'POST', body: JSON.stringify(payload) });
      setMessage('Saved.'); setRevision(n => n + 1);
    } catch (error) { setMessage(errorMessage(error)); } finally { setBusy(false); }
  }}><fieldset disabled={busy} className="grid gap-4 sm:grid-cols-2">{Object.entries(values).map(([key, value]) => { const meta = FIELDS[key]; const wide = ['description', 'content', 'title', 'name', 'url'].includes(key); return typeof value === 'boolean'
    ? <label key={key} className="check-row sm:col-span-2"><input type="checkbox" checked={value} onChange={e => setValues(v => ({ ...v, [key]: e.target.checked }))} /><span>{fieldLabel(key)}<span className="field-hint">Hidden items stay saved but learners can’t see them.</span></span></label>
    : <label key={key} className={`block ${wide ? 'sm:col-span-2' : ''}`}>{fieldLabel(key)}
      {meta?.options ? <select className={inputClass} value={String(value)} onChange={e => setValues(v => ({ ...v, [key]: e.target.value }))}>{meta.options.map(([optionValue, text]) => <option key={optionValue} value={optionValue}>{text}</option>)}</select>
        : ['description', 'content'].includes(key) ? <textarea className={inputClass} rows={key === 'content' ? 10 : 3} value={String(value)} onChange={e => setValues(v => ({ ...v, [key]: e.target.value }))} />
        : <input className={inputClass} type={typeof value === 'number' ? 'number' : 'text'} value={String(value)} onChange={e => setValues(v => ({ ...v, [key]: typeof value === 'number' ? Number(e.target.value) : e.target.value }))} />}
      {meta?.hint && <span className="field-hint">{meta.hint}</span>}</label>; })}</fieldset><div className="button-row"><button disabled={busy} className={buttonClass}>{busy ? 'Saving…' : 'Save record'}</button><p role="status" className={message === 'Saved.' ? 'status-ok' : 'status-error'}>{message}</p></div></form></Card>{selected && ['Careers', 'Assessments', 'Resources'].includes(name) && <Relations key={selected} name={name} id={selected} />}</div></div>;
}

type SkillOption = { id: string; name: string };
type Requirement = { id: string; skill_id: string; required_level: number; importance_weight: string | number };
type AdminQuestion = { id: string; skill_id: string; question_text: string; question_type: 'single_choice' | 'true_false'; options: string[] | null; correct_answer: string | boolean; points: number; explanation: string | null };
const blankQuestion = { skill_id: '', question_text: '', question_type: 'true_false' as 'single_choice' | 'true_false', options: '', correct_answer: 'true', points: 1, explanation: '' };

/** Career requirements, assessment questions and resource skills, edited with forms (same API payloads as before). */
function Relations({ name, id }: { name: Catalog; id: string }) {
  const [revision, setRevision] = useState(0);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [recordId, setRecordId] = useState('');
  const [requirement, setRequirement] = useState({ skill_id: '', required_level: 4, importance_weight: 0.5 });
  const [question, setQuestion] = useState(blankQuestion);
  const [linked, setLinked] = useState<string[] | null>(null);
  const load = useCallback(async () => {
    void revision;
    const skills = await list('/admin/skills') as unknown as SkillOption[];
    if (name === 'Careers') return { skills, rows: ((await apiRequest<{ requirements: Requirement[] }>(`/api/v1/admin/careers/${id}`)).requirements ?? []) as (Requirement | AdminQuestion)[], links: [] as string[] };
    if (name === 'Assessments') return { skills, rows: await apiRequest<AdminQuestion[]>(`/api/v1/admin/assessments/${id}/questions`) as (Requirement | AdminQuestion)[], links: [] as string[] };
    return { skills, rows: [] as (Requirement | AdminQuestion)[], links: (await apiRequest<{ skill_ids: string[] }>(`/api/v1/admin/learning-resources/${id}/skills`)).skill_ids };
  }, [name, id, revision]);
  async function save(path: string, method: string, body: unknown, done: string) {
    setBusy(true); setMessage('');
    try { await apiRequest('/api/v1' + path, { method, body: JSON.stringify(body) }); setMessage(done); setRecordId(''); setRevision(n => n + 1); }
    catch (e) { setMessage(errorMessage(e)); } finally { setBusy(false); }
  }
  const title = name === 'Careers' ? 'Skills this career needs' : name === 'Assessments' ? 'Questions' : 'Skills this resource teaches';
  const description = name === 'Careers' ? 'Set the level (0–5) each skill must reach, and how much it matters (0–1).' : name === 'Assessments' ? 'Questions are locked once a learner has answered them.' : 'Tick every skill this resource helps with.';
  return <Card title={title} description={description}><Query load={load}>{({ skills, rows, links }) => {
    const skillName = (skillId: string) => skills.find(sk => sk.id === skillId)?.name ?? 'Unknown skill';
    const skillSelect = (value: string, onChange: (v: string) => void) => <select required className={inputClass} value={value} onChange={e => onChange(e.target.value)}><option value="">Choose a skill</option>{skills.map(sk => <option key={sk.id} value={sk.id}>{sk.name}</option>)}</select>;
    if (name === 'Resources') {
      const chosen = linked ?? links;
      return <form className="space-y-4" onSubmit={e => { e.preventDefault(); void save(`/admin/learning-resources/${id}/skills`, 'PUT', { skill_ids: chosen }, 'Skills saved.'); }}>
        <fieldset disabled={busy} className="grid gap-2 sm:grid-cols-2">{skills.map(sk => <label key={sk.id} className="option-row !py-2.5"><input type="checkbox" checked={chosen.includes(sk.id)} onChange={e => setLinked(e.target.checked ? [...chosen, sk.id] : chosen.filter(x => x !== sk.id))} />{sk.name}</label>)}</fieldset>
        <div className="button-row"><button className={buttonClass} disabled={busy}>Save skills</button><p role="status" className="meta">{message}</p></div></form>;
    }
    if (name === 'Careers') return <div className="space-y-4">
      {!rows.length ? <Empty>No skills added yet.</Empty> : <div className="table-wrap"><table className="!min-w-0"><thead><tr><th>Skill</th><th>Level needed</th><th>Importance</th><th><span className="sr-only">Actions</span></th></tr></thead><tbody>{(rows as Requirement[]).map(r => <tr key={r.id}><td className="font-medium text-[var(--ink-900)]">{skillName(r.skill_id)}</td><td>{r.required_level} of 5</td><td>{Number(r.importance_weight).toFixed(2)}</td><td><button type="button" className="link-button" onClick={() => { setRecordId(r.id); setRequirement({ skill_id: r.skill_id, required_level: r.required_level, importance_weight: Number(r.importance_weight) }); }}>Edit</button></td></tr>)}</tbody></table></div>}
      <form className="soft-panel space-y-3" onSubmit={e => { e.preventDefault(); void save(`/admin/careers/${id}/requirements${recordId ? '/' + recordId : ''}`, recordId ? 'PUT' : 'POST', requirement, recordId ? 'Skill requirement updated.' : 'Skill requirement added.'); }}>
        <p className="section-label">{recordId ? 'Edit skill requirement' : 'Add a skill'}</p>
        <fieldset disabled={busy} className="grid gap-3 sm:grid-cols-3"><label className="block sm:col-span-3">Skill{skillSelect(requirement.skill_id, v => setRequirement(r => ({ ...r, skill_id: v })))}</label>
          <label className="block">Level needed (0–5)<input className={inputClass} type="number" min={0} max={5} step={1} value={requirement.required_level} onChange={e => setRequirement(r => ({ ...r, required_level: e.target.valueAsNumber }))} /></label>
          <label className="block sm:col-span-2">Importance (0–1)<input className={inputClass} type="number" min={0.01} max={1} step={0.01} value={requirement.importance_weight} onChange={e => setRequirement(r => ({ ...r, importance_weight: e.target.valueAsNumber }))} /></label></fieldset>
        <div className="button-row"><button className={buttonClass} disabled={busy}>{recordId ? 'Update skill' : 'Add skill'}</button>{recordId && <button type="button" className="button-secondary" onClick={() => { setRecordId(''); setRequirement({ skill_id: '', required_level: 4, importance_weight: 0.5 }); }}>Cancel</button>}<p role="status" className="meta">{message}</p></div></form></div>;
    const choices = question.options.split('\n').map(o => o.trim()).filter(Boolean);
    const body = () => ({ skill_id: question.skill_id, question_text: question.question_text, question_type: question.question_type, options: question.question_type === 'single_choice' ? choices : null, correct_answer: question.question_type === 'true_false' ? question.correct_answer === 'true' : question.correct_answer, points: Number(question.points), explanation: question.explanation.trim() || null });
    return <div className="space-y-4">
      {!rows.length ? <Empty>No questions yet.</Empty> : <ol className="space-y-2">{(rows as AdminQuestion[]).map((q, i) => <li key={q.id} className="item-card flex items-start justify-between gap-3"><div className="min-w-0"><p className="item-title">{i + 1}. {q.question_text}</p><p className="meta">{skillName(q.skill_id)} · {q.question_type === 'true_false' ? 'True or false' : `${q.options?.length ?? 0} options`} · {q.points} {q.points === 1 ? 'point' : 'points'}</p></div><button type="button" className="link-button shrink-0" onClick={() => { setRecordId(q.id); setQuestion({ skill_id: q.skill_id, question_text: q.question_text, question_type: q.question_type, options: (q.options ?? []).join('\n'), correct_answer: String(q.correct_answer), points: q.points, explanation: q.explanation ?? '' }); }}>Edit</button></li>)}</ol>}
      <form className="soft-panel space-y-3" onSubmit={e => { e.preventDefault(); void save(`/admin/assessments/${id}/questions${recordId ? '/' + recordId : ''}`, recordId ? 'PUT' : 'POST', body(), recordId ? 'Question updated.' : 'Question added.'); }}>
        <p className="section-label">{recordId ? 'Edit question' : 'Add a question'}</p>
        <fieldset disabled={busy} className="grid gap-3 sm:grid-cols-2">
          <label className="block sm:col-span-2">Question<textarea required className={inputClass} rows={2} value={question.question_text} onChange={e => setQuestion(q => ({ ...q, question_text: e.target.value }))} /></label>
          <label className="block">Skill it checks{skillSelect(question.skill_id, v => setQuestion(q => ({ ...q, skill_id: v })))}</label>
          <label className="block">Answer type<select className={inputClass} value={question.question_type} onChange={e => setQuestion(q => ({ ...q, question_type: e.target.value as 'single_choice' | 'true_false', correct_answer: e.target.value === 'true_false' ? 'true' : '' }))}><option value="true_false">True or false</option><option value="single_choice">Multiple choice</option></select></label>
          {question.question_type === 'single_choice' && <label className="block sm:col-span-2">Options (one per line)<textarea required className={inputClass} rows={4} value={question.options} onChange={e => setQuestion(q => ({ ...q, options: e.target.value }))} /></label>}
          <label className="block">Correct answer{question.question_type === 'true_false' ? <select className={inputClass} value={question.correct_answer} onChange={e => setQuestion(q => ({ ...q, correct_answer: e.target.value }))}><option value="true">True</option><option value="false">False</option></select> : <select required className={inputClass} value={question.correct_answer} onChange={e => setQuestion(q => ({ ...q, correct_answer: e.target.value }))}><option value="">Choose the right option</option>{choices.map(o => <option key={o} value={o}>{o}</option>)}</select>}</label>
          <label className="block">Points<input className={inputClass} type="number" min={1} max={10000} value={question.points} onChange={e => setQuestion(q => ({ ...q, points: e.target.valueAsNumber }))} /></label>
          <label className="block sm:col-span-2">Explanation shown after answering (optional)<textarea className={inputClass} rows={2} value={question.explanation} onChange={e => setQuestion(q => ({ ...q, explanation: e.target.value }))} /></label>
        </fieldset>
        <div className="button-row"><button className={buttonClass} disabled={busy}>{recordId ? 'Update question' : 'Add question'}</button>{recordId && <button type="button" className="button-secondary" onClick={() => { setRecordId(''); setQuestion(blankQuestion); }}>Cancel</button>}<p role="status" className="meta">{message}</p></div></form></div>;
  }}</Query></Card>;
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
    try { await apiRequest('/api/v1/admin/users/' + account.id, { method: 'PATCH', body: JSON.stringify(change) }); setMessage(`Updated ${account.email ?? account.full_name}. They have been signed out everywhere.`); setRevision(n => n + 1); }
    catch (error) { setMessage(errorMessage(error)); }
    finally { setBusy(undefined); }
  }
  return <Card title="Learner accounts" description={`Staff accounts are managed in Staff accounts${superAdmin ? '' : ' by a super administrator'}. Turning access off signs the person out everywhere.`}>
    <form className="flex flex-wrap gap-3" onSubmit={e => { e.preventDefault(); setTerm(search.trim()); }}><label className="sr-only" htmlFor="account-search">Search by name or email</label><input id="account-search" className={inputClass + ' max-w-md'} placeholder="Search by name or email" value={search} maxLength={200} onChange={e => setSearch(e.target.value)} /><button className={buttonClass}>Search</button></form>
    <p role="status" className="meta">{message}</p>
    <Query load={load}>{rows => !rows.length ? <Empty>No matching accounts.</Empty> : <div className="table-wrap"><table className="w-full"><thead><tr>{['Name', 'Email', 'Role', 'Verified', 'Status', 'Actions'].map(h => <th key={h} className="p-2">{h}</th>)}</tr></thead><tbody>{rows.map(a => <tr key={a.id} className="border-t">
      <td className="p-2 font-medium text-[var(--ink-900)]">{a.full_name}</td><td className="p-2 break-all">{a.email ?? '—'}</td><td className="p-2 capitalize">{a.role.replace('_', ' ')}</td><td className="p-2">{a.is_verified ? 'Yes' : 'No'}</td><td className="p-2"><Badge status={a.is_active ? 'active' : 'deactivated'}>{a.is_active ? 'Active' : 'Deactivated'}</Badge></td>
      <td className="space-x-2 p-2">{a.role === 'student' && <button className="link-button" onClick={() => setViewing(a.id)}>Overview</button>}{a.role === 'student' && <button className="link-button" disabled={busy === a.id} onClick={() => update(a, { is_active: !a.is_active })}>{a.is_active ? 'Deactivate' : 'Activate'}</button>}{a.role !== 'student' && <span className="meta">Managed in Staff accounts</span>}</td>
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
  return <div className="space-y-3 border-t border-[var(--ink-150)] pt-4"><div><p className="font-semibold text-[var(--ink-900)]">Update from the catalog</p><p className="meta">Turns the careers and resources in your catalog into reading the mentor can use. Documents you wrote here are not changed.</p></div><div className="button-row"><button className="button-secondary" disabled={busy} onClick={() => run(true)}>Preview catalog sync</button><button className={buttonClass} disabled={busy} onClick={() => run(false)}>Sync catalog to Mentor</button></div>{busy && <p role="status" className="meta">Working…</p>}{result && <p role="status" className="status-ok">{result}</p>}{failure && <p role="alert" className="status-error">{failure}</p>}</div>;
}
function MentorStatus() {
  const [revision, setRevision] = useState(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(() => apiRequest<MentorReadiness>('/api/v1/mentor/admin/status'), [revision]);
  return <Card title="AI Mentor status" icon={<Sparkles size={17} />}><Query load={load}>{s => <div className="space-y-4 text-sm">
    <div className="status-tiles"><div className="status-tile"><p className="tile-label">Status<Badge status={s.ready ? 'ready' : 'offline'}>{s.ready ? 'Ready' : 'Not ready'}</Badge></p><p>{s.message}</p></div>
      <div className="status-tile"><p className="tile-label">AI service connected</p><p>AI service connected: {s.configured ? 'yes' : 'no'}</p></div>
      <div className="status-tile"><p className="tile-label">Documents</p><p>Approved documents: {s.active_documents} · ready to use: {s.indexed_documents}</p></div></div>
    {s.configured && s.indexed_documents < s.active_documents && <p className="inline-note" data-tone="warning"><AlertTriangle size={16} aria-hidden="true" />Some older documents need refreshing. Open each one and save it again.</p>}
    <p className="meta">Connection settings are managed on the server and are never shown here.</p></div>}</Query><CatalogSync onDone={() => setRevision(r => r + 1)} /></Card>;
}
type Section = Catalog | 'AI assistant' | 'Assigned learners' | 'Practical evidence' | 'Platform overview' | 'Accounts' | 'Staff accounts' | 'Verification' | 'Support queue' | 'Contact messages' | 'Academic data' | 'Audit log' | 'Institution' | 'Kiosks' | 'My account';
const sectionIcons: Record<Section, typeof LifeBuoy> = {
  'AI assistant': Bot, 'Assigned learners': GraduationCap, 'Practical evidence': ClipboardCheck,
  'Platform overview': Gauge, 'Staff accounts': UserCog, Verification: BadgeCheck, 'Contact messages': Mail, 'My account': UserRound,
  'Support queue': LifeBuoy, 'Academic data': GraduationCap, 'Audit log': ScrollText, Accounts: Users, Institution: Building2,
  Kiosks: MonitorSmartphone, Skills: Sparkles, Careers: Compass, Assessments: ClipboardCheck, Resources: Library, 'Mentor documents': FileText,
};
const sectionDescriptions: Record<Section, string> = {
  'AI assistant': 'Ask about your learners, cohorts, pending reviews or how the portal works. It only uses information your role can already see.',
  'Assigned learners': 'Learners in your departments, the progress reports they chose to share, and your recent activity.',
  'Practical evidence': 'Review projects and grade coding exercises that learners submit to show their skills.',
  'Platform overview': 'Health, pending work and sign-in activity across Trialshopy at a glance.',
  'Staff accounts': 'Create faculty and administrator accounts, choose what each person can do, and reset passwords.',
  Verification: 'Review academic documents and institution requests. Only staff decisions change a learner’s verification status.',
  'Contact messages': 'Messages sent through the public contact page.',
  'My account': 'Your username, role, access and password.',
  'Support queue': 'Learners who asked a person for help. Wellbeing requests are clearly marked.',
  'Academic data': 'Cohort-level analytics for your learners (small groups are hidden to protect privacy), and the academic records upload.',
  'Audit log': 'A record of who viewed or changed learner information, newest first. Message contents are never stored.',
  Accounts: 'Find learner accounts, see an overview, and turn access on or off.',
  Institution: 'Your institution’s details, departments, and which departments each faculty mentor looks after.',
  Kiosks: 'Campus kiosks and whether each one is online.',
  Skills: 'The skills used by quizzes, career requirements and resources.',
  Careers: 'Career paths and the skill levels each one needs.',
  Assessments: 'Quizzes and their questions. Questions are locked once a learner has answered them.',
  Resources: 'Learning resources suggested in roadmaps, and the skills each one teaches.',
  'Mentor documents': 'Approved reading the AI Mentor can quote from, plus a one-click update from the catalog.',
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
  if (access !== 'allowed' || !user) return <main className="staff-app page-status">{access === 'loading' ? <div role="status" className="flex flex-col items-center gap-4"><span className="brand-mark animate-pulse" aria-hidden="true"><Sparkles size={18} /></span>Checking your access…</div> : <div className="max-w-md space-y-4"><span className="empty-icon mx-auto !h-12 !w-12" aria-hidden="true"><ShieldCheck size={22} /></span><h1 className="text-2xl font-semibold">Staff access required.</h1><p>This area is for faculty mentors and administrators. Students can find everything on their own dashboard.</p><Link className={buttonClass} href="/dashboard">Go to my workspace</Link></div>}</main>;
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
      <Link href="/" className="student-brand" title="Trialshopy home"><span className="brand-mark"><Sparkles size={18} /></span><span className="nav-label">Trialshopy<span className="brand-caption">{faculty ? 'Faculty portal' : 'Administration'}</span></span></Link>
      <button className="mobile-close student-icon-button" aria-label="Close navigation" onClick={() => setOpen(false)}><X size={20} /></button>
      <nav aria-label="Administration sections">{groups.map(group => <div className="nav-group" key={group.title}><p className="nav-group-title">{group.title}</p>{group.items.map(item => { const Icon = sectionIcons[item]; return <button key={item} type="button" className="student-nav-link" aria-current={section === item ? 'page' : undefined} onClick={() => { setSection(item); setOpen(false); }}><Icon size={18} aria-hidden="true" /><span className="nav-label">{item}</span></button>; })}</div>)}</nav>
      <div className="sidebar-bottom"><div className="mentor-note nav-label"><ShieldCheck size={18} aria-hidden="true" /><strong>Privacy by design</strong><p>Mentor conversations and detailed marks are never shown here, and every look at learner data is recorded.</p></div>
        <div className="sidebar-user"><span className="student-avatar" aria-hidden="true">{(name || '?').slice(0, 1).toUpperCase()}</span><span><strong>{name}</strong><small>{user.username ? '@' + user.username : roleLabel}</small></span></div></div>
    </aside>
    {open && <button tabIndex={-1} aria-label="Close navigation overlay" onClick={() => setOpen(false)} className="student-overlay" />}
    <div className="student-workspace" inert={open ? true : undefined}>
      <header className="student-topbar"><div className="flex min-w-0 items-center gap-2"><button aria-label="Open navigation" aria-controls="staff-sidebar" aria-expanded={open} onClick={() => setOpen(true)} className="student-icon-button mobile-menu"><Menu size={20} /></button><span className="topbar-context staff-context"><span className="crumb-parent">{faculty ? 'Faculty portal' : 'Administration'} <span>/</span> </span><strong>{section}</strong></span></div>
        <div className="staff-actions"><span className="staff-role">{roleLabel}</span><Link href="/">View site</Link><button className="button-secondary" disabled={leaving} onClick={signOut}><LogOut size={16} aria-hidden="true" />{leaving ? 'Logging out…' : 'Log out'}</button></div></header>
      <main id="staff-main" tabIndex={-1} className="student-main space-y-6">
        <Heading kicker={faculty ? 'Faculty mentor portal' : roleLabel} description={sectionDescriptions[section]}>{section}</Heading>
        {section === 'AI assistant' ? <StaffAssistant /> : section === 'Assigned learners' ? <AssignedStudents /> : section === 'Practical evidence' ? <PracticalEvidence staff /> : section === 'Platform overview' ? <PlatformOverview /> : section === 'Staff accounts' ? <StaffAccounts superAdmin={superAdmin} myId={user.id} /> : section === 'Verification' ? <VerificationReview /> : section === 'Contact messages' ? <ContactMessages /> : section === 'My account' ? <MyStaffAccount username={user.username} role={role} permissions={user.permissions ?? []} /> : section === 'Support queue' ? <ReferralQueue admin={!faculty} /> : section === 'Institution' ? <div className="space-y-6"><InstitutionSettings /><DepartmentsAndFaculty /></div> : section === 'Kiosks' ? <KioskHealth /> : section === 'Academic data' ? <div className="space-y-6"><AcademicInsights />{(user.permissions ?? []).includes('academic.import') && <AcademicImport />}</div> : section === 'Audit log' ? <AuditLog /> : section === 'Accounts' ? <Accounts superAdmin={superAdmin} /> : <>{section === 'Mentor documents' && <MentorStatus />}<Editor key={section} name={section} /></>}
      </main>
      <footer className="student-footer">© Trialshopy <span>Signed in as {roleLabel.toLowerCase()}</span></footer>
    </div>
  </div>;
}
