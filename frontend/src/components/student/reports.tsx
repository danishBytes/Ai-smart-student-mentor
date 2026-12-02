"use client";
import Link from 'next/link';
import type { Gaps, Careers, Resources, Attempt, Summary } from '@/lib/student-types';
import { Badge, Empty, ExternalLink, Lines, label } from './ui';

export function GapSummary({ data }: { data: Gaps }) {
  return <div className="space-y-3"><p className="text-sm">Target career: <strong>{data.target_role ?? 'Not set'}</strong></p>{data.status !== 'ready' && <p className="meta">{label(data.status)}</p>}<dl className="grid grid-cols-2 gap-3 md:grid-cols-4">{Object.entries(data.summary).map(([key, value]) => <div key={key} className="status-tile"><dt className="text-xs font-medium text-[var(--ink-500)]">{label(key)}</dt><dd className="mt-1 text-2xl font-semibold text-[var(--ink-900)]">{value}</dd></div>)}</dl></div>;
}
const careerKey = (value: string | null | undefined) => (value ?? '').trim().toLowerCase().replace(/[\s_-]+/g, '-');

/** Student guidance; ranking diagnostics remain available internally through the API. */
export function CareerList({ data, compact = false, limit }: { data: Careers; compact?: boolean; limit?: number }) {
  const target = careerKey(data.target_role);
  const items = data.recommendations.slice(0, limit ?? data.recommendations.length);
  return <div className="space-y-4">
    {!data.recommendations.length && <Empty>No career suggestions yet ({label(data.status).toLowerCase()}). Take a quiz to discover your strengths.<Link href="/dashboard/assessments">Take a quiz</Link></Empty>}
    {items.map(item => {
      const isTarget = !!target && (careerKey(item.career_name) === target || item.career_slug === target);
      const met = item.skills_meeting_requirements?.length ?? 0, gaps = item.skills_with_gaps?.length ?? 0;
      const unknown = item.skills_with_insufficient_or_missing_evidence?.length ?? 0;
      return <article className="space-y-2 item-card" key={item.career_id}>
        <div className="flex flex-wrap items-center gap-2"><h3 className="item-title">{item.career_name}</h3>{isTarget && <Badge status="active">Your target</Badge>}</div>
        {met + gaps + unknown > 0 && <p className="meta-row"><span className="text-[var(--ts-success)]">{met} met</span><span>{gaps} to improve</span><span>{unknown} not tried yet</span></p>}
        <Lines items={compact ? item.recommended_next_actions.slice(0, 2) : item.recommended_next_actions} />
      </article>;
    })}
  </div>;
}
export function ResourceList({ data, limit }: { data: Resources; limit?: number }) {
  return <div className="space-y-4">{data.guidance.length > 0 && <details className="soft-panel text-sm"><summary className="cursor-pointer font-semibold">How we pick these</summary><Lines items={data.guidance} /></details>}{!data.recommendations.length && <Empty>No suggestions yet ({label(data.status).toLowerCase()}). Take a quiz and we’ll find resources for your next step.<Link href="/dashboard/assessments">Take a quiz</Link></Empty>}{data.recommendations.slice(0, limit ?? data.recommendations.length).map(({ resource, skill_coverage, explanations }) => <article key={resource.id} className="space-y-2 item-card"><h3><ExternalLink url={resource.url}>{resource.title}</ExternalLink></h3><p className="text-sm">{resource.description}</p><p className="meta-row capitalize"><span>{resource.difficulty}</span><span>{resource.estimated_duration_minutes} min</span><span>{resource.resource_type}</span><span>{resource.access}</span></p>{resource.cost_information && <p className="text-sm">{resource.cost_information}</p>}<div className="flex flex-wrap gap-1">{skill_coverage.map(s => <span key={s.skill_name} className="tag is-brand">{s.skill_name}</span>)}</div>{explanations.length > 0 && <details className="text-sm"><summary className="cursor-pointer font-semibold text-[var(--brand-700)]">Why this is suggested</summary><Lines items={explanations} /></details>}</article>)}</div>;
}
export function AttemptList({ data, names = {} }: { data: Attempt[]; names?: Record<string, string> }) {
  if (!data.length) return <Empty>Your first quiz will show your starting point.<Link href="/dashboard/assessments">Browse quizzes</Link></Empty>;
  return <ul className="space-y-2">{data.map(attempt => <li key={attempt.id} className="item-card flex items-center justify-between gap-3 !p-3"><div className="min-w-0"><Link className="item-title block truncate" href={`/dashboard/assessments/attempts/${attempt.id}${attempt.status === 'completed' ? '/result' : ''}`}>{names[attempt.assessment_id] ?? 'Quiz attempt'} · {attempt.status === 'completed' ? 'View result' : 'Continue attempt'}</Link><p className="meta">{new Date(attempt.started_at).toLocaleString()}</p></div>{attempt.status === 'completed' ? <Badge status="completed">{attempt.score} / {attempt.max_score}</Badge> : <Badge status={attempt.status} />}</li>)}</ul>;
}
export function ProgressSummary({ data }: { data: Summary }) {
  return <div className="space-y-3">{data.active_roadmap ? <><div className="flex flex-wrap items-baseline justify-between gap-2"><p className="item-title">{data.active_roadmap.title}</p><p className="text-2xl font-semibold text-[var(--ink-900)]">{data.active_completion_percent.toFixed(0)}%</p></div><progress aria-label="Active roadmap completion" value={data.active_completion_percent} max={100} className="w-full accent-purple-700" /><p className="meta">{data.active_completed_milestones} of {data.active_total_milestones} milestones done</p></> : <Empty>No roadmap yet. Create one below to start tracking your learning.</Empty>}<p className="meta-row"><span>{data.completed_resources} resources finished</span><span>{data.total_reported_learning_hours.toFixed(1)} hours of learning</span></p><p className="meta">You record your learning. Quizzes show how your skills are improving.</p></div>;
}
