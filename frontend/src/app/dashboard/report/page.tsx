"use client";
import { withStudentAccess } from '@/components/student/access';
import { useState } from 'react';
import Link from 'next/link';
import { Download } from 'lucide-react';
import { campusApi, downloadReport, type BriefMilestone, type ProgressReport } from '@/lib/campus-api';
import { Badge, Card, Heading, Empty, Failure, Loading, buttonClass, label, useQuery } from '@/components/student/ui';

function Category({ kind }: { kind: 'verified' | 'assessment' | 'self' | 'ai' }) {
  const text = { verified: 'Verified academic record', assessment: 'Assessment results', self: 'Reported by you', ai: 'Suggested next steps' }[kind];
  return <span className={`evidence-tag is-${kind}`}>{text}</span>;
}
function Milestones({ title, rows }: { title: string; rows: BriefMilestone[] }) {
  return <div><h3 className="mb-2 font-semibold">{title} ({rows.length})</h3>{!rows.length ? <p className="text-sm text-slate-600">None.</p> : <ol className="space-y-2 text-sm">{rows.map(m => <li key={m.position}><strong>{m.position}. {m.title}</strong>{m.skills.length > 0 && <span className="text-slate-600"> · {m.skills.join(', ')}</span>}</li>)}</ol>}</div>;
}
function Report({ data }: { data: ProgressReport }) {
  const ref = data.reference;
  const academic = data.verified_academic;
  return <div className="space-y-6">
    <Card title="Student and plan reference"><dl className="profile-details">{[['Plan reference', ref.plan_reference], ['Plan', ref.plan_title], ['Version', ref.plan_version], ['Created', ref.plan_created_on], ['Review date', ref.review_on ?? 'Not agreed yet — set it on your roadmap'], ['Target role', ref.target_role], ['Programme / field', ref.programme]].map(([k, v]) => <div key={String(k)}><dt>{k}</dt><dd>{v ?? 'Not set'}</dd></div>)}</dl>{!ref.plan_reference && <Empty>No active roadmap yet.<Link href="/dashboard/roadmap">Generate your roadmap</Link></Empty>}</Card>
    <Card title="Academic records"><Category kind="verified" />{academic.summary.status !== 'ready' ? <p className="text-sm">{academic.summary.status === 'consent_required' ? <>Academic records are not used. <Link className="underline" href="/dashboard/academics">Allow them on Academic overview</Link>.</> : 'No academic records are available.'}</p> : <><div className="overflow-x-auto"><table className="w-full min-w-[520px] text-left text-sm"><thead><tr className="text-slate-500"><th className="py-1">Subject</th><th>Marks %</th><th>Trend</th><th>Attendance</th><th>Status</th></tr></thead><tbody>{academic.summary.subjects.map(s => <tr key={s.code} className="border-t border-slate-100"><td className="py-2">{s.name}</td><td>{s.percent ?? '—'}</td><td>{label(s.trend)}</td><td>{s.attendance_percent === null ? '—' : `${s.attendance_percent}%`}</td><td>{label(s.status)}</td></tr>)}</tbody></table></div><ul className="text-xs text-slate-600">{academic.summary.data_notes.map(n => <li key={n}>{n}</li>)}</ul></>}
      {academic.comparison && academic.comparison.subjects.length > 0 && <><h3 className="font-semibold">Before and after the plan started ({academic.comparison.baseline_on})</h3><div className="overflow-x-auto"><table className="w-full min-w-[480px] text-left text-sm"><thead><tr className="text-slate-500"><th className="py-1">Subject</th><th>Baseline</th><th>Review</th><th>Change</th><th>Status</th></tr></thead><tbody>{academic.comparison.subjects.map(s => <tr key={s.code} className="border-t border-slate-100"><td className="py-2">{s.name}</td><td>{s.baseline_percent ?? '—'}</td><td>{s.review_percent ?? '—'}</td><td>{s.change_points === null ? '—' : `${s.change_points > 0 ? '+' : ''}${s.change_points}`}</td><td>{label(s.status)}</td></tr>)}</tbody></table></div><p className="text-xs text-slate-600">{academic.comparison.note}</p></>}
    </Card>
    <Card title="Your assessed skills"><Category kind="assessment" />{!data.assessment_evidence.skills.length ? <p className="text-sm">No skill analysis yet ({label(data.assessment_evidence.status)}).</p> : <ul className="skill-preview">{data.assessment_evidence.skills.map(s => <li key={s.skill}><div><strong>{s.skill}</strong><Badge status={s.status} /></div><p>{s.measured_level === null ? `Not assessed yet · target level ${s.required_level}` : `Your level: ${s.measured_level} of 5; target: ${s.required_level}`}</p></li>)}</ul>}</Card>
    <div className="dashboard-columns"><Card title="Roadmap completion"><Category kind="self" /><Milestones title="Completed" rows={data.completion.completed} /><Milestones title="In progress" rows={data.completion.partially_completed} /><Milestones title="Pending" rows={data.completion.pending} /></Card>
      <Card title="Learning activity you reported"><Category kind="self" /><p className="text-sm">{data.self_reported.completed_resources} resources completed · {data.self_reported.resources_in_progress} in progress · {(data.self_reported.reported_minutes / 60).toFixed(1)} hours</p><p className="text-xs text-slate-600">{data.self_reported.note}</p></Card></div>
    <div className="dashboard-columns"><Card title="Strengths and remaining gaps"><h3 className="font-semibold">Strengths</h3>{data.strengths.length ? <ul className="list-disc pl-5 text-sm">{data.strengths.map(s => <li key={s}>{s}</li>)}</ul> : <p className="text-sm text-slate-600">None identified yet.</p>}<h3 className="font-semibold">Remaining gaps</h3>{data.remaining_gaps.length ? <ul className="list-disc pl-5 text-sm">{data.remaining_gaps.map(s => <li key={s}>{s}</li>)}</ul> : <p className="text-sm text-slate-600">None identified.</p>}</Card>
      <Card title="Next actions"><Category kind="ai" /><ul className="list-disc pl-5 text-sm">{data.recommendations.next_actions.map(s => <li key={s}>{s}</li>)}</ul><p className="text-xs text-slate-600">{data.recommendations.note}</p></Card></div>
    <p className="text-xs text-slate-600">{data.sharing} Generated {new Date(data.generated_at).toLocaleString()} · {data.report_version}</p>
  </div>;
}
function ReportPage() {
  const query = useQuery(campusApi.report);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  return <><Heading description="Your starting point, progress and next steps in one place. Each section shows where the information comes from.">Progress report</Heading>
    <div className="mb-6 flex flex-wrap items-center gap-3"><button className={buttonClass + ' inline-flex items-center gap-2'} disabled={busy} onClick={async () => { setBusy(true); setError(undefined); try { await downloadReport(); } catch (e) { setError(e); } finally { setBusy(false); } }}><Download size={18} aria-hidden="true" />{busy ? 'Preparing PDF…' : 'Download PDF report'}</button><Link className="student-text-link" href="/dashboard/roadmap#share">Share your roadmap by QR code</Link></div>
    {!!error && <Failure error={error} />}
    {query.loading ? <Loading /> : query.error ? <Failure error={query.error} retry={query.reload} /> : <Report data={query.data!} />}</>;
}

export default withStudentAccess(ReportPage);
