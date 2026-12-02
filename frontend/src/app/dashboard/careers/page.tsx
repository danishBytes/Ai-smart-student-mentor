"use client";
import { useCallback, useState } from 'react';
import Link from 'next/link';
import { CareerComparisonCard } from '@/components/student/Portfolio';
import { withStudentAccess } from '@/components/student/access';
import { studentApi, targetValue } from '@/lib/student-api';
import type { CatalogCareer, CatalogSkill } from '@/lib/student-types';
import { Badge, Card, Heading, Empty, Failure, Loading, Query, buttonClass, inputClass, useQuery } from '@/components/student/ui';
import { Compass, Target } from 'lucide-react';

// Browse the active career catalog. Requirement levels and weights are shown exactly as
// configured by administrators; personal comparisons stay on the skill-gap page.
const load = async () => {
  const [careers, skills, gaps] = await Promise.all([studentApi.careerCatalog(), studentApi.skillCatalog(), studentApi.gaps()]);
  return { careers, skills: Object.fromEntries(skills.map(s => [s.id, s])) as Record<string, CatalogSkill>, gaps };
};

function CareerRequirements({ career, skills, isTarget, onTargetSet }: { career: CatalogCareer; skills: Record<string, CatalogSkill>; isTarget: boolean; onTargetSet: () => void }) {
  const loadDetail = useCallback(() => studentApi.career(career.id), [career.id]);
  const detail = useQuery(loadDetail);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  async function setTarget() {
    setBusy(true); setError(undefined);
    try { await studentApi.setTargetRole(targetValue(career)); onTargetSet(); }
    catch (e) { setError(e); }
    finally { setBusy(false); }
  }
  return <Card title={career.name}>
    {career.description ? <p className="text-sm leading-relaxed text-[var(--ink-600)]">{career.description}</p> : <p className="text-sm text-[var(--ink-500)]">No description yet.</p>}
    {isTarget
      ? <p role="status" className="inline-note" data-tone="success"><Target size={16} aria-hidden="true" /><span><strong>This is your target career.</strong> <Link className="inline-link" href="/dashboard/skills">See your skill gaps</Link></span></p>
      : <div className="space-y-2"><button className={buttonClass} disabled={busy} onClick={setTarget}>{busy ? 'Saving…' : 'Set as my target career'}</button><p className="meta">Your skill gaps, suggestions and new roadmaps will be based on this career.</p></div>}
    {!!error && <Failure error={error} />}
    <h3 className="section-label">Skills this career needs</h3>
    {detail.loading ? <Loading /> : detail.error ? <Failure error={detail.error} retry={detail.reload} /> : !detail.data?.requirements.length ? <Empty>No skill requirements have been published for this career yet.</Empty> :
      <div className="table-wrap"><table className="w-full text-left text-sm"><thead><tr>{['Skill', 'Category', 'Level needed', 'How important'].map(h => <th key={h} className="p-3">{h}</th>)}</tr></thead>
        <tbody>{[...detail.data.requirements].sort((a, b) => Number(b.importance_weight) - Number(a.importance_weight)).map(r => {
          const skill = skills[r.skill_id];
          return <tr key={r.id}><th className="p-3 text-[var(--ink-900)]">{skill?.name ?? 'Inactive skill'}</th><td className="p-3">{skill?.category ?? '—'}</td><td className="p-3">{r.required_level} of 5</td><td className="p-3"><Badge status={Number(r.importance_weight) >= 0.7 ? 'active' : undefined}>{Number(r.importance_weight) >= 0.7 ? 'Essential' : Number(r.importance_weight) >= 0.4 ? 'Important' : 'Helpful'}</Badge></td></tr>;
        })}</tbody></table></div>}
  </Card>;
}

function CareersPage() {
  const [revision, setRevision] = useState(0);
  const loader = useCallback(() => { void revision; return load(); }, [revision]);
  const [selected, setSelected] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  return <><Heading description="Browse career paths, see the skills each one requires, and choose the career you want to work towards.">Career explorer</Heading>
    <Query load={loader}>{({ careers, skills, gaps }) => {
      const term = search.trim().toLowerCase();
      const visible = careers.filter(c => !term || c.name.toLowerCase().includes(term) || (c.description ?? '').toLowerCase().includes(term));
      const targetId = gaps.career?.id;
      const current = careers.find(c => c.id === (selected ?? targetId)) ?? null;
      return <div className="space-y-6">
        {gaps.status === 'unmapped_career' && <p role="status" className="inline-note !block" data-tone="warning">Your target role “{gaps.target_role}” doesn’t match a career we know yet, so we can’t work out your skill gaps. Pick a career below to fix this.</p>}
        {gaps.status === 'missing_target_role' && <p role="status" className="inline-note !block" data-tone="warning">You haven’t picked a target career yet. Choose one below to see your skill gaps.</p>}
        <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
          <Card title="Careers" icon={<Compass size={17} />}>
            <label className="sr-only" htmlFor="career-search">Search careers</label>
            <input id="career-search" className={inputClass} placeholder="Search careers…" value={search} onChange={e => setSearch(e.target.value)} />
            {!careers.length ? <Empty>No careers are currently published.</Empty> : !visible.length ? <Empty>No careers match your search.</Empty> :
              <nav aria-label="Careers" className="catalog-list">{visible.map(c => <button key={c.id} onClick={() => setSelected(c.id)} aria-pressed={c.id === current?.id} className="catalog-row !my-1 break-words text-sm">{c.name}{c.id === targetId && <span className="tag is-brand ml-2">Your target</span>}</button>)}</nav>}
          </Card>
          {current ? <CareerRequirements key={current.id} career={current} skills={skills} isTarget={current.id === targetId} onTargetSet={() => setRevision(n => n + 1)} /> : <Card title="Career details"><Empty>Select a career to see its required skills.</Empty></Card>}
        </div>
        <CareerComparisonCard key={`compare-${targetId ?? 'none'}`} />
      </div>;
    }}</Query></>;
}

export default withStudentAccess(CareersPage);
