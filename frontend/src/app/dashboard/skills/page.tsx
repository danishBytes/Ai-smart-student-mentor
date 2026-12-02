"use client";
import { withStudentAccess } from '@/components/student/access';
import { studentApi } from '@/lib/student-api';
import { Badge, Card, Heading, Query, Empty, label } from '@/components/student/ui';
import { GapSummary, CareerList } from '@/components/student/reports';
import { PracticalEvidence } from '@/components/student/PracticalEvidence';
// Plain-language names for how each assessment attempt is used (skill_gap_service dispositions).
const DISPOSITION: Record<string, string> = {
  selected: 'Latest attempt (used)', superseded: 'Earlier attempt', stale: 'Older than 180 days (not used)',
  insufficient_questions: 'Too few questions to measure', missing_evidence: 'No level recorded', invalid_provenance: 'Could not be verified',
};

function SkillsPage() {
  return <><Heading description="See how your skills compare with what your target career needs, and what to work on next.">Careers & skill gaps</Heading><div className="space-y-6"><Card title="Your skills vs. your career goal" description="Levels come from your quiz results and approved work, on a scale of 0 to 5."><Query load={studentApi.gaps}>{data => <><GapSummary data={data} />{!data.skills.length ? <Empty>No skill analysis available yet: {label(data.status)}.</Empty> : <div className="table-wrap"><table className="w-full text-left text-sm"><thead><tr>{['Skill', 'Your level (of 5)', 'Target level', 'Levels to improve', 'Your next step'].map(h => <th key={h} className="p-3">{h}</th>)}</tr></thead><tbody>{data.skills.map(s => <tr key={s.skill_id}><th className="p-3 text-[var(--ink-900)]">{s.skill_name}</th><td className="p-3">{s.measured_level ?? 'Not yet known'}{s.measured_level !== null && <div className="skill-meter w-24" aria-hidden="true"><i style={{ width: `${(s.measured_level / 5) * 100}%` }} /><b style={{ left: `${(s.required_level / 5) * 100}%` }} /></div>}</td><td className="p-3">{s.required_level}</td><td className="p-3">{s.gap ?? '—'}</td><td className="p-3"><Badge status={s.status} /><p className="mt-1 text-xs">{s.measured_level === null ? 'Take a quiz to find your starting level.' : s.gap && s.gap > 0 ? 'Practise this skill, then retake a quiz to check your progress.' : 'You meet the target level. Keep practicing to build confidence.'}</p>{s.evidence.map((e, i) => <p key={i} className="meta">{DISPOSITION[e.disposition] ?? label(e.disposition)} · {e.question_count} questions</p>)}</td></tr>)}</tbody></table></div>}</>}</Query></Card><Card id="careers" title="Career recommendations"><Query load={studentApi.careers}>{data => <CareerList data={data} />}</Query></Card><PracticalEvidence /></div></>;
}

export default withStudentAccess(SkillsPage);
