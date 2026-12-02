'use client';
import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { ArrowUpRight, ClipboardCheck, Clock, Search, SlidersHorizontal } from 'lucide-react';
import { request } from '@/lib/http';

export interface PublicResource {
  id: string; title: string; description: string | null; url: string; resource_type: string; difficulty: string;
  estimated_duration_minutes: number; access: string; cost_information: string | null; skills: string[]; categories: string[];
}
export interface PublicAssessment { id: string; title: string; description: string | null; category: string; difficulty: string; question_count: number; skill: string | null }
export interface PublicCatalog { categories: string[]; resources: PublicResource[]; assessments: PublicAssessment[] }

const TYPES: Record<string, string> = { course: 'Course', documentation: 'Documentation', book: 'Book', exercise: 'Practice', video: 'Video', article: 'Article', project: 'Project' };
const ACCESS: Record<string, string> = { free: 'Free', freemium: 'Free to audit', paid: 'Paid', subscription: 'Subscription', unknown: 'Check cost' };
export const duration = (minutes: number) => minutes < 60 ? `${minutes} min` : minutes < 600 ? `${Math.round(minutes / 60)} h` : `${Math.round(minutes / 60)}+ h`;
/** Strip the internal "link checked" note from public descriptions. */
const clean = (text: string | null) => (text ?? '').replace(/\s*Duration is a Trialshopy study estimate;.*$/, '');

const PAGE = 12;
export function filterResources(resources: PublicResource[], query: string, category: string, level: string) {
  const q = query.trim().toLowerCase();
  return resources.filter(r => (!category || r.categories.includes(category)) && (!level || r.difficulty === level) &&
    (!q || [r.title, r.description ?? '', ...r.skills].some(text => text.toLowerCase().includes(q))));
}

export default function ResourceHub() {
  const [catalog, setCatalog] = useState<PublicCatalog | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [level, setLevel] = useState('');
  const [shown, setShown] = useState(PAGE);
  const filter = (apply: () => void) => { apply(); setShown(PAGE); };
  useEffect(() => {
    let active = true;
    request<PublicCatalog>('/api/v1/public/catalog').then(data => { if (active) { setCatalog(data); setFailed(false); } }, () => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [attempt]);
  const results = useMemo(() => catalog ? filterResources(catalog.resources, query, category, level) : [], [catalog, query, category, level]);

  if (failed) return <div role="alert" className="mk-container py-16"><div className="failure !p-6"><div><p className="font-semibold">We couldn’t load the resource library.</p><p className="mt-1 text-sm">Check your connection and try again.</p><button className="button-quiet mt-4" onClick={() => setAttempt(n => n + 1)}>Try again</button></div></div></div>;
  if (!catalog) return <div role="status" className="mk-container py-16"><div className="res-grid">{[0, 1, 2].map(i => <div key={i} className="res-card !min-h-52"><span className="skeleton !h-5 !w-24" /><span className="skeleton mt-6 !h-4 !w-3/4" /><span className="skeleton mt-3 !w-full" /><span className="skeleton mt-2 !w-2/3" /></div>)}</div><span className="sr-only">Loading resources…</span></div>;

  const clear = () => { setQuery(''); setCategory(''); setLevel(''); };
  return <>
    <section id="browse" className="mk-section is-tint is-tight scroll-mt-20">
      <div className="mk-container">
        <div className="mb-8 flex flex-col justify-between gap-3 sm:flex-row sm:items-end"><div><p className="mk-eyebrow"><span aria-hidden="true" />Library</p><h2 className="mk-h2 mt-4 !text-[clamp(1.75rem,3vw,2.5rem)]">Browse everything</h2></div><p className="text-sm text-[var(--ink-500)]">{catalog.resources.length} resources across {catalog.categories.length} topics</p></div>
        <div className="res-toolbar">
          <div><label htmlFor="resource-search" className="form-label">Search resources</label><div className="res-search"><Search size={17} aria-hidden="true" /><input id="resource-search" type="search" className="student-input" placeholder="Try Python, SQL, fractions, interviews…" value={query} onChange={e => filter(() => setQuery(e.target.value))} /></div></div>
          <div><label htmlFor="resource-category" className="form-label">Topic</label><select id="resource-category" className="student-input" value={category} onChange={e => filter(() => setCategory(e.target.value))}><option value="">All topics</option>{catalog.categories.map(c => <option key={c}>{c}</option>)}</select></div>
          <div><label htmlFor="resource-level" className="form-label">Level</label><select id="resource-level" className="student-input" value={level} onChange={e => filter(() => setLevel(e.target.value))}><option value="">All levels</option><option value="beginner">Beginner</option><option value="intermediate">Intermediate</option><option value="advanced">Advanced</option></select></div>
        </div>
        <div className="chip-row mt-5" aria-label="Quick topic filters">
          <SlidersHorizontal size={15} className="text-[var(--ink-400)]" aria-hidden="true" />
          {['', ...catalog.categories].map(c => <button key={c || 'all'} type="button" aria-pressed={category === c} onClick={() => filter(() => setCategory(c))} className="chip">{c || 'All'}</button>)}
        </div>
        <p role="status" className="mt-6 text-sm text-[var(--ink-500)]">Showing {Math.min(shown, results.length)} of {results.length} matching resources</p>
        {results.length === 0 ? <div className="student-empty mt-4 !items-center !p-10 text-center">No resources match those filters. <button className="inline-link" onClick={clear}>Clear filters</button></div> :
        <ul className="res-grid mt-4">{results.slice(0, shown).map(r => <li key={r.id} className="res-card">
          <div className="flex flex-wrap items-center gap-1.5"><span className="tag is-brand">{TYPES[r.resource_type] ?? r.resource_type}</span><span className="tag capitalize">{r.difficulty}</span><span className={`tag ${r.access === 'free' ? 'is-free' : 'is-cost'}`}>{ACCESS[r.access] ?? r.access}</span></div>
          <h3>{r.title}</h3>
          <p className="res-desc">{clean(r.description)}</p>
          {r.cost_information && <p className="mt-2 text-xs text-[var(--ts-warning)]">{r.cost_information}</p>}
          <footer><span className="flex min-w-0 items-center gap-1.5"><Clock size={13} aria-hidden="true" className="shrink-0" /><span className="truncate">{duration(r.estimated_duration_minutes)} · {r.skills.join(', ')}</span></span>
            <a href={r.url} target="_blank" rel="noopener noreferrer">Open<ArrowUpRight size={14} aria-hidden="true" /><span className="sr-only">{r.title} (opens in a new tab)</span></a></footer>
        </li>)}</ul>}
        {results.length > shown && <div className="mt-8 text-center"><button className="button-quiet" onClick={() => setShown(n => n + PAGE)}>Show more ({results.length - shown} more)</button></div>}
        <p className="mt-8 text-xs text-[var(--ink-400)]">Resources are published by their owners. Trialshopy links to them, estimates study time and checks links regularly.</p>
      </div>
    </section>

    <section id="assessments" className="mk-section is-tight scroll-mt-20">
      <div className="mk-container">
        <div className="mk-heading is-split"><div><p className="mk-eyebrow"><span aria-hidden="true" />Check what you know</p><h2 className="mk-h2">Skill <em className="mk-em">quizzes.</em></h2></div><p className="mk-lead">Short practice quizzes with an explanation for every answer. Sign in to take them — your results shape your roadmap. They are practice, not certificates.</p></div>
        <ul className="mt-10 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{(category ? catalog.assessments.filter(a => a.category === category) : catalog.assessments).map(a => <li key={a.id} className="mk-card !flex items-start gap-3 !p-5"><span className="mk-icon"><ClipboardCheck size={17} aria-hidden="true" /></span><div><p className="font-semibold text-[var(--ink-900)]">{a.title.replace(/: diagnostic$/, '')}</p><p className="mt-1 text-[13px] text-[var(--ink-500)]">{a.question_count} questions · <span className="capitalize">{a.difficulty}</span> · {a.category}</p></div></li>)}</ul>
        <Link href="/register" className="button-primary mt-10">Take a quiz <ArrowUpRight size={16} aria-hidden="true" /></Link>
      </div>
    </section>
  </>;
}
