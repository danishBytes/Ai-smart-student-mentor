"use client";
import { withStudentAccess } from '@/components/student/access';
import { studentApi } from '@/lib/student-api';
import { Card, Heading, Query, Empty, label } from '@/components/student/ui';
import { GapSummary, CareerList } from '@/components/student/reports';
import { PracticalEvidence } from '@/components/student/PracticalEvidence';
// Plain-language names for how each assessment attempt is used (skill_gap_service dispositions).
const DISPOSITION: Record<string, string> = {
  selected: 'Latest attempt (used)', superseded: 'Earlier attempt', stale: 'Older than 180 days (not used)',
  insufficient_questions: 'Too few questions to measure', missing_evidence: 'No level recorded', invalid_provenance: 'Could not be verified',
};

function SkillsPage() {
  return <><Heading description="Explore career directions and compare your measured skills with the requirements of your target role.">Careers & skill gaps</Heading><div className="space-y-6"><Card title="Measured skills and career requirements"><Query load={studentApi.gaps}>{data => <><GapSummary data={data} />{!data.skills.length ? <Empty>No skill analysis available yet: {label(data.status)}.</Empty> : <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr>{['Skill', 'Your level (of 5)', 'Target level', 'Levels to improve', 'Your next step'].map(h => <th key={h} className="p-3">{h}</th>)}</tr></thead><tbody>{data.skills.map(s => <tr key={s.skill_id} className="border-t border-purple-100"><th className="p-3">{s.skill_name}</th><td className="p-3">{s.measured_level ?? 'Unknown'}</td><td className="p-3">{s.required_level}</td><td className="p-3">{s.gap ?? 'Unknown'}</td><td className="p-3"><p>{label(s.status)}</p><p className="text-xs">{s.measured_level === null ? 'Take an assessment to find your starting level.' : s.gap && s.gap > 0 ? 'Practice this skill, then take another assessment to check your progress.' : 'You meet the target level. Keep practicing to build confidence.'}</p>{s.evidence.map((e, i) => <p key={i} className="text-xs">{DISPOSITION[e.disposition] ?? label(e.disposition)} · {e.question_count} questions</p>)}</td></tr>)}</tbody></table></div>}</>}</Query></Card><Card id="careers" title="Career recommendations"><Query load={studentApi.careers}>{data => <CareerList data={data} />}</Query></Card><PracticalEvidence /></div></>;
}

export default withStudentAccess(SkillsPage);
