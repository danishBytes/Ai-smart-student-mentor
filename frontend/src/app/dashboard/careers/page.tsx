"use client";
import { useCallback, useState } from 'react';
import Link from 'next/link';
import { CareerComparisonCard } from '@/components/student/Portfolio';
import { withStudentAccess } from '@/components/student/access';
import { studentApi, targetValue } from '@/lib/student-api';
import type { CatalogCareer, CatalogSkill } from '@/lib/student-types';
import { Card, Heading, Empty, Failure, Loading, Query, buttonClass, inputClass, useQuery } from '@/components/student/ui';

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
    {career.description ? <p className="text-sm text-[#655873]">{career.description}</p> : <p className="text-sm text-[#655873]">No description provided.</p>}
    {isTarget
      ? <p role="status" className="rounded-xl bg-purple-50 p-3 text-sm font-semibold">This is your target career. <Link className="text-purple-700 underline" href="/dashboard/skills">View your skill gaps</Link></p>
      : <div className="space-y-2"><button className={buttonClass} disabled={busy} onClick={setTarget}>{busy ? 'Saving…' : 'Set as my target career'}</button><p className="text-xs text-gray-600">Updates the target role in your profile. Skill gaps, recommendations and new roadmaps will use this career.</p></div>}
    {!!error && <Failure error={error} />}
    <h3 className="font-semibold">Required skills</h3>
    {detail.loading ? <Loading /> : detail.error ? <Failure error={detail.error} retry={detail.reload} /> : !detail.data?.requirements.length ? <Empty>No skill requirements have been published for this career yet.</Empty> :
      <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr>{['Skill', 'Category', 'Required level (0–5)', 'Importance weight'].map(h => <th key={h} className="p-3">{h}</th>)}</tr></thead>
        <tbody>{[...detail.data.requirements].sort((a, b) => Number(b.importance_weight) - Number(a.importance_weight)).map(r => {
          const skill = skills[r.skill_id];
          return <tr key={r.id} className="border-t border-purple-100"><th className="p-3">{skill?.name ?? 'Inactive skill'}</th><td className="p-3">{skill?.category ?? '—'}</td><td className="p-3">{r.required_level}</td><td className="p-3">{Number(r.importance_weight).toFixed(2)}</td></tr>;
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
        {gaps.status === 'unmapped_career' && <p role="status" className="rounded-xl bg-amber-50 p-4">Your target role “{gaps.target_role}” does not match a career in the catalog, so skill gaps cannot be calculated. Choose a career below to fix this.</p>}
        {gaps.status === 'missing_target_role' && <p role="status" className="rounded-xl bg-amber-50 p-4">You have not chosen a target career yet. Choose one below to unlock skill-gap analysis.</p>}
        <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
          <Card title="Careers">
            <label className="block text-sm" htmlFor="career-search">Search careers</label>
            <input id="career-search" className={inputClass} value={search} onChange={e => setSearch(e.target.value)} />
            {!careers.length ? <Empty>No careers are currently published.</Empty> : !visible.length ? <Empty>No careers match your search.</Empty> :
              <nav aria-label="Careers" className="space-y-2">{visible.map(c => <button key={c.id} onClick={() => setSelected(c.id)} aria-pressed={c.id === current?.id} className="block w-full break-words rounded-lg border border-purple-100 p-3 text-left text-sm hover:bg-purple-50 aria-pressed:bg-purple-100">{c.name}{c.id === targetId && <span className="ml-2 rounded bg-purple-700 px-2 py-0.5 text-xs text-white">Target</span>}</button>)}</nav>}
          </Card>
          {current ? <CareerRequirements key={current.id} career={current} skills={skills} isTarget={current.id === targetId} onTargetSet={() => setRevision(n => n + 1)} /> : <Card title="Career details"><Empty>Select a career to see its required skills.</Empty></Card>}
        </div>
        <CareerComparisonCard key={`compare-${targetId ?? 'none'}`} />
      </div>;
    }}</Query></>;
}

export default withStudentAccess(CareersPage);
