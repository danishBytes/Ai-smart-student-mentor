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

  if (failed) return <div role="alert" className="mx-auto max-w-7xl px-6 py-16 sm:px-8 lg:px-10"><div className="rounded-2xl border border-[#fecdca] bg-[#fef3f2] p-6"><p className="font-semibold text-[#b42318]">The resource catalog could not be loaded.</p><p className="mt-1 text-sm text-[#5b6578]">Check your connection and try again.</p><button className="button-quiet mt-4" onClick={() => setAttempt(n => n + 1)}>Try again</button></div></div>;
  if (!catalog) return <div role="status" className="mx-auto max-w-7xl px-6 py-16 sm:px-8 lg:px-10"><div className="grid gap-4 md:grid-cols-3">{[0, 1, 2].map(i => <div key={i} className="h-52 animate-pulse rounded-2xl bg-[#f1edfc]" />)}</div><span className="sr-only">Loading resources…</span></div>;

  return <>
    <section id="browse" className="scroll-mt-24 bg-white py-14 sm:py-20">
      <div className="mx-auto max-w-7xl px-6 sm:px-8 lg:px-10">
        <div className="flex flex-col gap-4 rounded-2xl border border-[#e3e7ef] bg-[#fafbfd] p-4 sm:p-5 lg:flex-row lg:items-end">
          <div className="flex-1"><label htmlFor="resource-search" className="form-label">Search resources</label><div className="relative"><Search size={17} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[#8a93a5]" aria-hidden="true" /><input id="resource-search" type="search" className="student-input !pl-10" placeholder="Try Python, SQL, fractions, interviews…" value={query} onChange={e => filter(() => setQuery(e.target.value))} /></div></div>
          <div className="grid grid-cols-2 gap-3 lg:w-[420px]">
            <div><label htmlFor="resource-category" className="form-label">Topic</label><select id="resource-category" className="student-input" value={category} onChange={e => filter(() => setCategory(e.target.value))}><option value="">All topics</option>{catalog.categories.map(c => <option key={c}>{c}</option>)}</select></div>
            <div><label htmlFor="resource-level" className="form-label">Level</label><select id="resource-level" className="student-input" value={level} onChange={e => filter(() => setLevel(e.target.value))}><option value="">All levels</option><option value="beginner">Beginner</option><option value="intermediate">Intermediate</option><option value="advanced">Advanced</option></select></div>
          </div>
        </div>
        <div className="mt-5 flex flex-wrap items-center gap-2" aria-label="Quick topic filters">
          <SlidersHorizontal size={15} className="text-[#8a93a5]" aria-hidden="true" />
          {['', ...catalog.categories].map(c => <button key={c || 'all'} type="button" aria-pressed={category === c} onClick={() => filter(() => setCategory(c))} className={`rounded-full border px-3 py-1 text-xs font-semibold transition ${category === c ? 'border-[#5b3cc4] bg-[#5b3cc4] text-white' : 'border-[#e3e7ef] bg-white text-[#344054] hover:border-[#ddd3f6]'}`}>{c || 'All'}</button>)}
        </div>
        <p role="status" className="mt-6 text-sm text-[#5b6578]">Showing {Math.min(shown, results.length)} of {results.length} matching resources ({catalog.resources.length} in total)</p>
        {results.length === 0 ? <div className="mt-4 rounded-2xl border border-dashed border-[#cfd5e1] p-10 text-center text-sm text-[#5b6578]">No resources match. <button className="font-semibold text-[#5b3cc4] underline" onClick={() => { setQuery(''); setCategory(''); setLevel(''); }}>Clear filters</button></div> :
        <ul className="mt-4 grid gap-4 md:grid-cols-2 lg:grid-cols-3">{results.slice(0, shown).map(r => <li key={r.id} className="flex flex-col rounded-2xl border border-[#e3e7ef] bg-white p-5 transition hover:-translate-y-0.5 hover:border-[#ddd3f6] hover:shadow-[0_18px_40px_-30px_rgba(30,22,70,.35)]">
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-semibold"><span className="rounded-full bg-[#f1edfc] px-2.5 py-0.5 text-[#46289f]">{TYPES[r.resource_type] ?? r.resource_type}</span><span className="rounded-full bg-[#f6f7fb] px-2.5 py-0.5 capitalize text-[#344054]">{r.difficulty}</span><span className={`rounded-full px-2.5 py-0.5 ${r.access === 'free' ? 'bg-[#ecfdf5] text-[#047857]' : 'bg-[#fffaeb] text-[#9a4a07]'}`}>{ACCESS[r.access] ?? r.access}</span></div>
          <h3 className="mt-4 font-semibold leading-snug text-[#1b2232]">{r.title}</h3>
          <p className="mt-2 flex-1 text-sm leading-6 text-[#5b6578]">{clean(r.description)}</p>
          {r.cost_information && <p className="mt-2 text-xs text-[#9a4a07]">{r.cost_information}</p>}
          <div className="mt-4 flex items-center justify-between gap-3 border-t border-[#eef0f5] pt-3 text-xs text-[#5b6578]"><span className="flex items-center gap-1.5"><Clock size={13} aria-hidden="true" />{duration(r.estimated_duration_minutes)} · {r.skills.join(', ')}</span>
            <a href={r.url} target="_blank" rel="noopener noreferrer" className="inline-flex shrink-0 items-center gap-1 font-semibold text-[#5b3cc4] hover:underline">Open<ArrowUpRight size={14} aria-hidden="true" /><span className="sr-only">{r.title} (opens in a new tab)</span></a></div>
        </li>)}</ul>}
        {results.length > shown && <div className="mt-6 text-center"><button className="button-quiet" onClick={() => setShown(n => n + PAGE)}>Show more resources ({results.length - shown} more)</button></div>}
        <p className="mt-6 text-xs text-[#8a93a5]">Resources are published by their owners; Trialshopy links to them and estimates study time. Links are checked periodically.</p>
      </div>
    </section>

    <section id="assessments" className="scroll-mt-24 border-t border-[#e3e7ef] bg-[#f7f5fe] py-14 sm:py-20">
      <div className="mx-auto max-w-7xl px-6 sm:px-8 lg:px-10">
        <div className="grid gap-6 lg:grid-cols-[1fr_.7fr] lg:items-end"><div><p className="eyebrow"><span aria-hidden="true" />Check what you know</p><h2 className="section-title mt-5 text-[clamp(2rem,4vw,3rem)]">Diagnostic <em>assessments.</em></h2></div><p className="max-w-lg text-sm leading-7 text-[#5b6578]">Short practice diagnostics with an explanation for every answer. Sign in to take them; your results shape your roadmap. They are not certifications.</p></div>
        <ul className="mt-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{(category ? catalog.assessments.filter(a => a.category === category) : catalog.assessments).map(a => <li key={a.id} className="flex items-start gap-3 rounded-2xl border border-[#e3e7ef] bg-white p-4"><span className="icon-chip shrink-0"><ClipboardCheck size={17} aria-hidden="true" /></span><div><p className="font-semibold text-[#1b2232]">{a.title.replace(/: diagnostic$/, '')}</p><p className="mt-1 text-xs text-[#5b6578]">{a.question_count} questions · <span className="capitalize">{a.difficulty}</span> · {a.category}</p></div></li>)}</ul>
        <Link href="/register" className="button-primary mt-8">Take a diagnostic <ArrowUpRight size={16} /></Link>
      </div>
    </section>
  </>;
}
