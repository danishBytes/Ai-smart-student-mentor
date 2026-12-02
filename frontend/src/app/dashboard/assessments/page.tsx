"use client";
import { withStudentAccess } from '@/components/student/access';
import Link from 'next/link';
import { studentApi } from '@/lib/student-api';
import { Badge, Card, Heading, Query, Empty, label } from '@/components/student/ui';
import { AttemptList } from '@/components/student/reports';
import type { Attempt } from '@/lib/student-types';
import { ClipboardCheck, History } from 'lucide-react';

const DIFFICULTY = ['beginner', 'intermediate', 'advanced'];
const load = async () => { const [assessments, attempts] = await Promise.all([studentApi.assessments(), studentApi.attempts()]); return { assessments, attempts }; };

/** The student's most recent completed attempt for each assessment, plus how many they completed. */
function latestCompleted(attempts: Attempt[]) {
  const out: Record<string, { latest: Attempt; count: number }> = {};
  for (const a of attempts) {
    if (a.status !== 'completed') continue;
    const seen = out[a.assessment_id];
    if (!seen) out[a.assessment_id] = { latest: a, count: 1 };
    else {
      seen.count += 1;
      if ((a.completed_at ?? '') > (seen.latest.completed_at ?? '')) seen.latest = a;
    }
  }
  return out;
}

function AssessmentsPage() {
  return <><Heading description="Short quizzes that show your strengths and what to practise next. Every answer is explained.">Assessments</Heading><Query load={load}>{({ assessments, attempts }) => {
    const done = latestCompleted(attempts);
    const sorted = [...assessments].sort((a, b) => a.category.localeCompare(b.category)
      || DIFFICULTY.indexOf(a.difficulty) - DIFFICULTY.indexOf(b.difficulty) || a.title.localeCompare(b.title));
    return <div className="space-y-6"><Card title="Available quizzes" icon={<ClipboardCheck size={17} />}>{!assessments.length && <Empty>No quizzes are available right now.</Empty>}
      <div className="grid gap-4 sm:grid-cols-2">{sorted.map(a => {
        const record = done[a.id];
        return <article key={a.id} className="item-card flex flex-col gap-2">
          <div className="flex flex-wrap items-start justify-between gap-2"><Link className="item-title" href={`/dashboard/assessments/${a.id}`}>{a.title}</Link>
            {record ? <Badge status="completed">Last score {record.latest.score} / {record.latest.max_score}</Badge> : <Badge status="not_started">Not taken yet</Badge>}</div>
          <p className="flex-1 text-sm leading-relaxed text-[var(--ink-600)]">{a.description}</p>
          <p className="meta-row capitalize"><span>{a.category}</span><span>{label(a.difficulty)}</span>{record && <span>{record.count} attempt{record.count === 1 ? '' : 's'}</span>}</p>
        </article>;
      })}</div></Card>
      <Card title="Your attempts" icon={<History size={17} />}><AttemptList data={attempts} names={Object.fromEntries(assessments.map(a => [a.id, a.title]))} /></Card></div>;
  }}</Query></>;
}

export default withStudentAccess(AssessmentsPage);
