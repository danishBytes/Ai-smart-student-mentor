'use client';
import { useCallback, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Download, Plus, Trash2 } from 'lucide-react';
import { campusApi, downloadMyData, type CareerComparison, type DeclaredSkill, type Portfolio, type Project } from '@/lib/campus-api';
import { clearSession } from '@/lib/auth';
import { errorMessage } from '@/lib/student-api';
import { Card, Query, buttonClass, inputClass, label } from './ui';

const LEVELS = ['', 'beginner', 'intermediate', 'advanced'] as const;
const blankProject: Project = { title: '', description: null, role: null, url: null, skills: [] };
const splitList = (text: string) => text.split(',').map(v => v.trim()).filter(Boolean);

function PortfolioForm({ initial }: { initial: Portfolio }) {
  const [skills, setSkills] = useState<DeclaredSkill[]>(initial.technical_skills);
  const [projects, setProjects] = useState<Project[]>(initial.projects);
  const [links, setLinks] = useState(initial.portfolio_links);
  const [interests, setInterests] = useState(initial.learning_interests.join(', '));
  const [roles, setRoles] = useState(initial.target_roles.join(', '));
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [failure, setFailure] = useState('');
  async function save() {
    setBusy(true); setMessage(''); setFailure('');
    try {
      await campusApi.savePortfolio({
        technical_skills: skills.filter(s => s.name.trim()).map(s => ({ name: s.name.trim(), self_assessed_level: s.self_assessed_level || null })),
        projects: projects.filter(p => p.title.trim()).map(p => ({ ...p, title: p.title.trim(), description: p.description?.trim() || null, role: p.role?.trim() || null, url: p.url?.trim() || null })),
        portfolio_links: links.filter(l => l.url.trim()).map(l => ({ label: l.label.trim() || 'Link', url: l.url.trim() })),
        learning_interests: splitList(interests), target_roles: splitList(roles),
      });
      setMessage('Portfolio saved.');
    } catch (error) { setFailure(errorMessage(error)); } finally { setBusy(false); }
  }
  return <Card title="Skills, projects and portfolio">
    <p className="text-sm text-slate-600">Everything here is <strong>self-reported</strong>. It helps your mentor understand you, but measured skill levels come only from Trialshopy assessments.</p>
    <fieldset disabled={busy} className="space-y-6">
      <fieldset className="space-y-2"><legend className="font-semibold">Technical skills</legend>
        {skills.map((skill, i) => <div key={i} className="flex flex-wrap items-end gap-2">
          <label className="grow">Skill {i + 1}<input className={inputClass} maxLength={80} value={skill.name} onChange={e => setSkills(list => list.map((s, j) => j === i ? { ...s, name: e.target.value } : s))} /></label>
          <label>Your own estimate<select className={inputClass} value={skill.self_assessed_level ?? ''} onChange={e => setSkills(list => list.map((s, j) => j === i ? { ...s, self_assessed_level: (e.target.value || null) as DeclaredSkill['self_assessed_level'] } : s))}>{LEVELS.map(l => <option key={l} value={l}>{l ? label(l) : 'Not stated'}</option>)}</select></label>
          <button type="button" className="student-icon-button" aria-label={`Remove skill ${i + 1}`} onClick={() => setSkills(list => list.filter((_, j) => j !== i))}><Trash2 size={18} /></button>
        </div>)}
        {skills.length < 50 && <button type="button" className={buttonClass} onClick={() => setSkills(list => [...list, { name: '', self_assessed_level: null }])}><Plus size={16} aria-hidden="true" /> Add skill</button>}
      </fieldset>
      <fieldset className="space-y-3"><legend className="font-semibold">Projects</legend>
        {projects.map((project, i) => <div key={i} className="grid gap-2 rounded-xl border border-purple-100 p-3 sm:grid-cols-2">
          <label>Title<input className={inputClass} maxLength={120} value={project.title} onChange={e => setProjects(list => list.map((p, j) => j === i ? { ...p, title: e.target.value } : p))} /></label>
          <label>Your role<input className={inputClass} maxLength={80} value={project.role ?? ''} onChange={e => setProjects(list => list.map((p, j) => j === i ? { ...p, role: e.target.value } : p))} /></label>
          <label className="sm:col-span-2">Description<textarea className={inputClass} rows={2} maxLength={1000} value={project.description ?? ''} onChange={e => setProjects(list => list.map((p, j) => j === i ? { ...p, description: e.target.value } : p))} /></label>
          <label>Link (https://…)<input className={inputClass} type="url" maxLength={2048} value={project.url ?? ''} onChange={e => setProjects(list => list.map((p, j) => j === i ? { ...p, url: e.target.value } : p))} /></label>
          <label>Skills used (comma separated)<input className={inputClass} value={project.skills.join(', ')} onChange={e => setProjects(list => list.map((p, j) => j === i ? { ...p, skills: splitList(e.target.value) } : p))} /></label>
          <button type="button" className="underline justify-self-start" onClick={() => setProjects(list => list.filter((_, j) => j !== i))}>Remove project</button>
        </div>)}
        {projects.length < 20 && <button type="button" className={buttonClass} onClick={() => setProjects(list => [...list, { ...blankProject }])}><Plus size={16} aria-hidden="true" /> Add project</button>}
      </fieldset>
      <fieldset className="space-y-2"><legend className="font-semibold">Portfolio links</legend>
        {links.map((link, i) => <div key={i} className="flex flex-wrap items-end gap-2">
          <label>Label<input className={inputClass} maxLength={60} value={link.label} onChange={e => setLinks(list => list.map((l, j) => j === i ? { ...l, label: e.target.value } : l))} /></label>
          <label className="grow">Address<input className={inputClass} type="url" maxLength={2048} value={link.url} onChange={e => setLinks(list => list.map((l, j) => j === i ? { ...l, url: e.target.value } : l))} /></label>
          <button type="button" className="student-icon-button" aria-label={`Remove link ${i + 1}`} onClick={() => setLinks(list => list.filter((_, j) => j !== i))}><Trash2 size={18} /></button>
        </div>)}
        {links.length < 10 && <button type="button" className={buttonClass} onClick={() => setLinks(list => [...list, { label: '', url: '' }])}><Plus size={16} aria-hidden="true" /> Add link</button>}
      </fieldset>
      <label className="block">Learning interests (comma separated)<input className={inputClass} value={interests} onChange={e => setInterests(e.target.value)} /></label>
      <label className="block">Secondary career goal first, then other interests (comma separated, up to 5)<input className={inputClass} value={roles} onChange={e => setRoles(e.target.value)} /><span className="text-xs text-slate-600">Your main target role stays in “Your information” above. The first role is your secondary career goal and contributes 8 ranking points when it matches. Other roles appear in the comparison.</span></label>
    </fieldset>
    {failure && <p role="alert" className="text-red-700">{failure}</p>}<p role="status">{message}</p>
    <button className={buttonClass} disabled={busy} onClick={save}>{busy ? 'Saving…' : 'Save portfolio'}</button>
  </Card>;
}

export function PortfolioEditor() {
  return <Query load={campusApi.portfolio}>{data => <PortfolioForm initial={data} />}</Query>;
}

const statusText: Record<string, string> = {
  requirement_met: 'Met (assessed)', skill_gap: 'Gap (assessed)', no_assessment_evidence: 'Not assessed yet', insufficient_evidence: 'Not enough evidence',
};
function ComparisonTable({ data }: { data: CareerComparison }) {
  if (!data.roles.length) return <p className="text-sm">No catalog role matches your target roles yet{data.unmatched_target_roles.length ? ` (${data.unmatched_target_roles.join(', ')} not found in the catalog)` : ''}. Choose a role from the career catalog to compare.</p>;
  return <div className="space-y-4">
    <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-left text-sm"><caption className="sr-only">Required skills met, gaps and unassessed skills per role</caption>
      <thead><tr className="text-slate-500"><th scope="col" className="py-1">Role</th><th scope="col">Required skills</th><th scope="col">Met</th><th scope="col">Measured gap</th><th scope="col">Not assessed</th></tr></thead>
      <tbody>{data.roles.map(r => <tr key={r.career_id} className="border-t border-slate-100"><th scope="row" className="py-2 font-semibold">{r.name}</th><td>{r.summary.total_skills}</td><td>{r.summary.requirement_met}</td><td>{r.summary.skill_gap}</td><td>{r.summary.no_assessment_evidence + r.summary.insufficient_evidence}</td></tr>)}</tbody></table></div>
    {data.roles.map(r => <details key={r.career_id} className="rounded-xl border border-purple-100 p-3 text-sm"><summary className="cursor-pointer font-semibold">{r.name}: skill by skill</summary>
      <ul className="mt-2 space-y-1">{r.explanation.map(e => <li key={e}>{e}</li>)}</ul>
      <div className="overflow-x-auto"><table className="mt-2 w-full min-w-[520px] text-left"><thead><tr className="text-slate-500"><th scope="col">Skill</th><th scope="col">Required</th><th scope="col">Measured</th><th scope="col">Status</th><th scope="col">You listed it</th></tr></thead>
        <tbody>{r.skills.map(s => <tr key={s.skill_id} className="border-t border-slate-100"><td className="py-1">{s.skill}</td><td>{s.required_level}</td><td>{s.measured_level ?? '—'}</td><td>{statusText[s.status] ?? label(s.status)}</td><td>{s.declared_by_student ? `Yes${s.self_assessed_level ? ` (${s.self_assessed_level}, self-reported)` : ''}` : '—'}</td></tr>)}</tbody></table></div>
    </details>)}
    {data.shared_skills.length > 0 && <p className="text-sm">Skills needed by every compared role: {data.shared_skills.join(', ')}.</p>}
    {data.unmatched_target_roles.length > 0 && <p className="text-xs text-slate-600">Not in the career catalog: {data.unmatched_target_roles.join(', ')}.</p>}
    <p className="text-xs text-slate-600">{data.note}</p>
  </div>;
}
export function CareerComparisonCard() {
  const load = useCallback(() => campusApi.careerComparison(), []);
  return <Card title="Compare your target roles"><Query load={load}>{data => <ComparisonTable data={data} />}</Query></Card>;
}

export function DataRights() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [confirm, setConfirm] = useState('');
  const [password, setPassword] = useState('');
  const [open, setOpen] = useState(false);
  async function exportData() {
    setBusy(true); setMessage('');
    try { await downloadMyData(); setMessage('Your data was downloaded as a JSON file.'); }
    catch (error) { setMessage(errorMessage(error)); } finally { setBusy(false); }
  }
  async function remove() {
    setBusy(true); setMessage('');
    try { await campusApi.deleteAccount(confirm, password || null); clearSession(); router.replace('/'); }
    catch (error) { setMessage(errorMessage(error)); setBusy(false); }
  }
  return <Card title="Your data">
    <p className="text-sm">Download a copy of everything Trialshopy stores about you: profile, consents, academic records, assessments, roadmaps, Mentor conversations, support requests and the log of who accessed your data.</p>
    <button className={buttonClass} disabled={busy} onClick={exportData}><Download size={16} aria-hidden="true" /> Download my data</button>
    <details open={open} onToggle={e => setOpen(e.currentTarget.open)} className="text-sm"><summary className="cursor-pointer font-semibold text-red-800">Delete my account</summary>
      <div className="mt-3 space-y-3"><p>This permanently deletes your account and all of your data in Trialshopy. It cannot be undone. Records held by your institution&apos;s own systems are not affected.</p>
        <label className="block">Type <strong>DELETE MY ACCOUNT</strong> to confirm<input className={inputClass} value={confirm} onChange={e => setConfirm(e.target.value)} autoComplete="off" /></label>
        <label className="block">Password (leave blank if you sign in with Google)<input className={inputClass} type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" /></label>
        <button className="student-button bg-red-700" disabled={busy || confirm !== 'DELETE MY ACCOUNT'} onClick={remove}>Delete my account permanently</button></div></details>
    <p role="status" className="text-sm">{message}</p>
  </Card>;
}
