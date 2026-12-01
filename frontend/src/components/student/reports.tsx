"use client";
import Link from 'next/link';
import type { Gaps, Careers, Resources, Attempt, Summary } from '@/lib/student-types';
import { Badge, Empty, ExternalLink, Lines, label } from './ui';

export function GapSummary({ data }: { data: Gaps }) {
  return <div className="space-y-3"><p>Target career: {data.target_role ?? 'Not set'}</p>{data.status !== 'ready' && <p className="text-sm">{label(data.status)}</p>}<dl className="grid grid-cols-2 gap-3">{Object.entries(data.summary).map(([key, value]) => <div key={key} className="rounded-xl bg-purple-50 p-3"><dt className="text-sm capitalize">{label(key)}</dt><dd className="text-xl font-bold">{value}</dd></div>)}</dl></div>;
}
const careerKey = (value: string | null | undefined) => (value ?? '').trim().toLowerCase().replace(/[\s_-]+/g, '-');

/** Student guidance; ranking diagnostics remain available internally through the API. */
export function CareerList({ data, compact = false, limit }: { data: Careers; compact?: boolean; limit?: number }) {
  const target = careerKey(data.target_role);
  const items = data.recommendations.slice(0, limit ?? data.recommendations.length);
  return <div className="space-y-4">
    {!data.recommendations.length && <Empty>No career recommendations available: {label(data.status)}. Take an assessment to discover your strengths.<Link href="/dashboard/assessments">Explore assessments</Link></Empty>}
    {items.map(item => {
      const isTarget = !!target && (careerKey(item.career_name) === target || item.career_slug === target);
      const met = item.skills_meeting_requirements?.length ?? 0, gaps = item.skills_with_gaps?.length ?? 0;
      const unknown = item.skills_with_insufficient_or_missing_evidence?.length ?? 0;
      return <article className="space-y-2 rounded-xl border border-purple-100 p-4" key={item.career_id}>
        <div className="flex flex-wrap items-center gap-2"><h3 className="font-bold">{item.career_name}</h3>{isTarget && <Badge status="active">Your target</Badge>}</div>
        {met + gaps + unknown > 0 && <p className="text-sm text-gray-700">{met} requirement{met === 1 ? '' : 's'} met · {gaps} to improve · {unknown} not assessed yet</p>}
        <Lines items={compact ? item.recommended_next_actions.slice(0, 2) : item.recommended_next_actions} />
      </article>;
    })}
  </div>;
}
export function ResourceList({ data, limit }: { data: Resources; limit?: number }) {
  return <div className="space-y-4">{data.guidance.length > 0 && <details className="rounded-xl bg-purple-50 p-3 text-sm"><summary className="cursor-pointer font-semibold">How resources are recommended</summary><Lines items={data.guidance} /></details>}{!data.recommendations.length && <Empty>No recommendations available: {label(data.status)}. Take an assessment to find resources for your next step.<Link href="/dashboard/assessments">Explore assessments</Link></Empty>}{data.recommendations.slice(0, limit ?? data.recommendations.length).map(({ resource, skill_coverage, explanations }) => <article key={resource.id} className="space-y-2 rounded-xl border border-purple-100 p-4"><h3><ExternalLink url={resource.url}>{resource.title}</ExternalLink></h3><p className="text-sm">{resource.description}</p><p className="text-sm">{resource.difficulty} · {resource.estimated_duration_minutes} minutes · {resource.resource_type} · {resource.access}</p>{resource.cost_information && <p className="text-sm">{resource.cost_information}</p>}<p className="text-sm">Skills: {skill_coverage.map(s => s.skill_name).join(', ')}</p>{explanations.length > 0 && <details className="text-sm"><summary className="cursor-pointer text-purple-700">Why this is recommended</summary><Lines items={explanations} /></details>}</article>)}</div>;
}
export function AttemptList({ data, names = {} }: { data: Attempt[]; names?: Record<string, string> }) {
  if (!data.length) return <Empty>Your first assessment will establish your starting point.<Link href="/dashboard/assessments">Explore available assessments</Link></Empty>;
  return <ul className="space-y-3">{data.map(attempt => <li key={attempt.id} className="rounded-xl border border-purple-100 p-3"><Link className="font-semibold text-purple-700 underline" href={`/dashboard/assessments/attempts/${attempt.id}${attempt.status === 'completed' ? '/result' : ''}`}>{names[attempt.assessment_id] ?? 'Assessment attempt'} · {attempt.status === 'completed' ? 'View result' : 'Continue attempt'}</Link><p className="text-sm">{new Date(attempt.started_at).toLocaleString()} · {label(attempt.status)}{attempt.status === 'completed' && ` · ${attempt.score} / ${attempt.max_score} points`}</p></li>)}</ul>;
}
export function ProgressSummary({ data }: { data: Summary }) {
  return <div className="space-y-3">{data.active_roadmap ? <><p className="font-bold">{data.active_roadmap.title}</p><p>{data.active_completion_percent.toFixed(1)}% of active milestones completed</p><progress aria-label="Active roadmap completion" value={data.active_completion_percent} max={100} className="w-full accent-purple-700" /><p>{data.active_completed_milestones} completed / {data.active_total_milestones} total milestones</p></> : <Empty>No active roadmap yet. Generate a plan below to begin tracking your learning.</Empty>}<p>{data.completed_resources} completed resources · {data.total_reported_learning_hours.toFixed(1)} reported learning hours</p><p className="text-xs text-gray-600">You record your learning activity. Assessments show how your skills are improving.</p><Link className="text-purple-700 underline" href="/dashboard/roadmap">Open learning roadmap</Link>{data.active_roadmap?.milestones.map(m => <p key={m.id} className="text-sm">{m.position}. {m.title} — {label(m.status)}</p>)}</div>;
}
