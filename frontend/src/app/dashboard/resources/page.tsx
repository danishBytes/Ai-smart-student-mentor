"use client";
import { withStudentAccess } from '@/components/student/access';
import { studentApi } from '@/lib/student-api';
import { Card, Heading, Query, ExternalLink, Empty, inputClass, label, secondaryButtonClass } from '@/components/student/ui';
import { useMemo, useState } from 'react';
import type { CatalogResource } from '@/lib/student-types';
import { ResourceList } from '@/components/student/reports';

const PAGE = 12;
const DIFFICULTY_ORDER = ['beginner', 'intermediate', 'advanced'];

function Select({ id, text, value, options, onChange }: { id: string; text: string; value: string; options: string[]; onChange: (v: string) => void }) {
  return <div><label htmlFor={id} className="text-sm font-semibold">{text}</label>
    <select id={id} className={inputClass} value={value} onChange={e => onChange(e.target.value)}>
      <option value="">All</option>{options.map(o => <option key={o} value={o}>{label(o)}</option>)}
    </select></div>;
}

/** The full catalog with search and filters. Progress is tracked on roadmap milestones, so this
 * view links to the resource and explains where to record learning. */
function Catalog({ resources }: { resources: CatalogResource[] }) {
  const [search, setSearch] = useState('');
  const [skill, setSkill] = useState('');
  const [difficulty, setDifficulty] = useState('');
  const [kind, setKind] = useState('');
  const [shown, setShown] = useState(PAGE);
  const options = useMemo(() => ({
    skills: [...new Set(resources.flatMap(r => r.skills))].sort(),
    difficulties: [...new Set(resources.map(r => r.difficulty))].sort((a, b) => DIFFICULTY_ORDER.indexOf(a) - DIFFICULTY_ORDER.indexOf(b)),
    kinds: [...new Set(resources.map(r => r.resource_type))].sort(),
  }), [resources]);
  const term = search.trim().toLowerCase();
  const matches = resources.filter(r => (!skill || r.skills.includes(skill)) && (!difficulty || r.difficulty === difficulty)
    && (!kind || r.resource_type === kind)
    && (!term || `${r.title} ${r.description ?? ''} ${r.skills.join(' ')} ${r.categories.join(' ')}`.toLowerCase().includes(term)));
  const reset = (apply: () => void) => { apply(); setShown(PAGE); };
  return <>
    <div className="grid gap-3 md:grid-cols-4">
      <div><label htmlFor="resource-search" className="text-sm font-semibold">Search resources</label>
        <input id="resource-search" className={inputClass} value={search} placeholder="For example: SQL, FastAPI" onChange={e => reset(() => setSearch(e.target.value))} /></div>
      <Select id="resource-skill" text="Skill" value={skill} options={options.skills} onChange={v => reset(() => setSkill(v))} />
      <Select id="resource-difficulty" text="Difficulty" value={difficulty} options={options.difficulties} onChange={v => reset(() => setDifficulty(v))} />
      <Select id="resource-type" text="Type" value={kind} options={options.kinds} onChange={v => reset(() => setKind(v))} />
    </div>
    <p role="status" className="mt-3 text-sm text-slate-600">{matches.length} of {resources.length} resources. Record your progress on the matching step of your <a className="text-purple-700 underline" href="/dashboard/roadmap">roadmap</a>.</p>
    {!matches.length && <Empty>No resources match these filters. Try clearing one of them.</Empty>}
    <div className="grid gap-4 py-4 md:grid-cols-2">{matches.slice(0, shown).map(r => <article key={r.id} className="space-y-2 rounded-xl border border-purple-100 p-4">
      <h3 className="font-bold"><ExternalLink url={r.url}>{r.title}</ExternalLink></h3>
      {r.description && <p className="text-sm">{r.description}</p>}
      <p className="text-sm text-slate-600">{label(r.difficulty)} · {label(r.resource_type)} · {label(r.access)} · about {Math.round(r.estimated_duration_minutes / 60 * 10) / 10} hours</p>
      {r.cost_information && <p className="text-xs text-slate-600">{r.cost_information}</p>}
      <div className="flex flex-wrap gap-1">{r.skills.map(s => <span key={s} className="rounded-full bg-purple-50 px-2 py-0.5 text-xs text-purple-800">{s}</span>)}</div>
    </article>)}</div>
    {shown < matches.length && <button type="button" className={secondaryButtonClass} onClick={() => setShown(n => n + PAGE)}>Show more ({matches.length - shown} left)</button>}
  </>;
}

function ResourcesPage() {
  return <><Heading description="Build the skills that matter with resources selected for your learning needs. Track your work in your roadmap.">Learning resources</Heading>
    <div className="space-y-6">
      <Card title="Recommended for your skill gaps"><Query load={studentApi.resources}>{data => <ResourceList data={data} limit={6} />}</Query></Card>
      <Card title="Browse the learning catalog"><Query load={studentApi.publicCatalog}>{data => <Catalog resources={data.resources} />}</Query></Card>
    </div></>;
}

export default withStudentAccess(ResourcesPage);
