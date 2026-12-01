"use client";
import { withStudentAccess } from '@/components/student/access';
import { useState } from 'react';
import Link from 'next/link';
import { ShieldCheck, TrendingDown, TrendingUp, Minus, Database } from 'lucide-react';
import { campusApi, type AcademicSubject, type AcademicSummary } from '@/lib/campus-api';
import { Badge, Card, Heading, Empty, Failure, Loading, buttonClass, label, useQuery } from '@/components/student/ui';
import { DOCUMENT_TYPES, learnerApi } from '@/lib/learner-api';
import { studentApi } from '@/lib/student-api';

const statusText: Record<AcademicSubject['status'], string> = {
  needs_attention: 'Needs attention', strength: 'Strength', on_track: 'On track',
  insufficient_evidence: 'Not enough evidence yet', no_assessment_records: 'No marks recorded',
};
function Trend({ subject }: { subject: AcademicSubject }) {
  if (subject.trend === 'insufficient_evidence') return <span className="text-slate-500">Trend: needs 2+ assessments</span>;
  const Icon = subject.trend === 'improving' ? TrendingUp : subject.trend === 'declining' ? TrendingDown : Minus;
  return <span className="inline-flex items-center gap-1"><Icon size={16} aria-hidden="true" />Trend: {subject.trend} ({subject.trend_change_points! > 0 ? '+' : ''}{subject.trend_change_points} points)</span>;
}
function SubjectCard({ subject }: { subject: AcademicSubject }) {
  return <article className={`academic-subject is-${subject.status}`}>
    <div className="flex flex-wrap items-start justify-between gap-2"><div><p className="text-xs font-semibold tracking-wide text-slate-500">{subject.code}{subject.semester ? ` · Semester ${subject.semester}` : ''}</p><h3 className="text-base font-semibold">{subject.name}</h3></div><span className="status-badge">{statusText[subject.status]}</span></div>
    {subject.percent !== null ? <><div className="mt-3 flex items-baseline gap-2"><strong className="text-2xl">{subject.percent}%</strong><span className="text-sm text-slate-500">marks-weighted across {subject.assessment_count} assessment{subject.assessment_count === 1 ? '' : 's'}</span></div><progress aria-label={`${subject.name} marks percentage`} value={subject.percent} max={100} /></> : <p className="mt-3 text-sm text-slate-600">Not scored: no marks are recorded.</p>}
    <p className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm"><Trend subject={subject} /><span>Attendance: {subject.attendance_percent === null ? 'no records' : `${subject.attendance_percent}%`}{subject.attendance_status === 'low' && <span className="ml-2 rounded bg-amber-100 px-2 py-0.5 text-xs text-amber-900">Below 75% · context only, does not change the score</span>}</span>{subject.enrolled_terms?.length > 0 && <span>Enrolled: {subject.enrolled_terms.join(', ')}</span>}</p>
    <ul className="mt-3 space-y-1 text-sm text-[#655873]">{subject.evidence.map((e, i) => <li key={i}>{e}</li>)}</ul>
    {subject.assessments.length > 0 && <details className="mt-3 text-sm"><summary className="cursor-pointer font-semibold text-purple-800">Assessment records</summary><div className="overflow-x-auto"><table className="mt-2 w-full min-w-[420px] text-left"><thead><tr className="text-slate-500"><th className="py-1">Assessment</th><th>Type</th><th>Marks</th><th>%</th><th>Date</th></tr></thead><tbody>{subject.assessments.map(a => <tr key={a.name + a.assessed_on} className="border-t border-slate-100"><td className="py-1">{a.name}</td><td>{a.type}</td><td>{a.score} / {a.max_score}</td><td>{a.percent}</td><td>{a.assessed_on}</td></tr>)}</tbody></table></div></details>}
  </article>;
}
function Consent({ onChange }: { onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  return <Card title="Allow use of your academic records"><p className="text-sm">With your permission, Trialshopy reads only these fields from approved records: subjects, assessment marks and attendance. They are used for this analysis, your roadmap and your AI Mentor answers. You can withdraw at any time; withdrawing hides them everywhere in Trialshopy.</p>{!!error && <Failure error={error} />}<button className={buttonClass} disabled={busy} onClick={async () => { setBusy(true); setError(undefined); try { await campusApi.setConsent('academic_records', true); onChange(); } catch (e) { setError(e); } finally { setBusy(false); } }}>{busy ? 'Saving…' : 'Allow academic records'}</button></Card>;
}
function Summary({ data, reload }: { data: AcademicSummary; reload: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  async function run(action: () => Promise<unknown>) { setBusy(true); setError(undefined); try { await action(); reload(); } catch (e) { setError(e); } finally { setBusy(false); } }
  if (data.status === 'consent_required') return <Consent onChange={reload} />;
  return <div className="space-y-6">
    {!!error && <Failure error={error} />}
    {data.status === 'no_records' ? <Card title="No academic records yet"><Empty>No records have been received from your institution yet. Nothing is assumed or scored as zero.{data.synthetic_data_available && <button className={buttonClass} disabled={busy} onClick={() => run(campusApi.loadDemoRecords)}>{busy ? 'Loading…' : 'Load synthetic demo records'}</button>}</Empty>{data.synthetic_data_available && <p className="text-xs text-slate-600">Demo records are generated test data, clearly labelled as synthetic. They are not your real marks.</p>}</Card> : <>
      {data.data_notes.length > 0 && <div role="note" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"><ul className="space-y-1">{data.data_notes.map(n => <li key={n}>{n}</li>)}</ul></div>}
      <div className="dashboard-stats"><div className="stat-card"><div><span>Average across subjects</span></div><strong>{data.overall_percent === null ? '—' : `${data.overall_percent}%`}</strong><p>Unweighted mean of {data.overall_subject_count ?? 'the'} subject percentages (each subject counts equally; subjects without marks are excluded). Not a CGPA.</p></div><div className="stat-card"><div><span>Needs attention</span></div><strong>{data.needs_attention.length}</strong><p>{data.needs_attention.join(', ') || 'No subject flagged'}</p></div><div className="stat-card"><div><span>Strengths</span></div><strong>{data.strengths.length}</strong><p>{data.strengths.join(', ') || 'None yet'}</p></div><div className="stat-card"><div><span>Subjects</span></div><strong>{data.subjects.length}</strong><p>With marks, attendance or enrolment</p></div></div>
      <div className="academic-grid">{data.subjects.map(s => <SubjectCard key={s.subject_id} subject={s} />)}</div>
      <div className="dashboard-columns"><Card title="Where this data comes from"><ul className="space-y-3 text-sm">{data.provenance.map(p => <li key={p.source} className="flex gap-3"><Database size={18} className="mt-1 shrink-0 text-purple-700" aria-hidden="true" /><div><strong>{p.label}</strong><p>{p.records} records · last synchronized {new Date(p.last_synced_at).toLocaleString()}{p.references.length ? ` · reference ${p.references.join(', ')}` : ''}</p></div></li>)}</ul><p className="text-xs text-slate-600">If a record looks wrong, ask your department to correct it at the source, or raise a request in <Link className="underline" href="/dashboard/support">Human support</Link>.</p></Card>
      <Card title="How these indicators are calculated"><dl className="space-y-2 text-sm">{Object.entries(data.rules).filter(([k]) => k !== 'version').map(([k, v]) => <div key={k}><dt className="font-semibold capitalize">{label(k)}</dt><dd className="text-[#655873]">{v}</dd></div>)}</dl><p className="text-xs text-slate-500">Rule version {data.rules.version}. Calculated by Trialshopy, not by the AI model.</p></Card></div>
    </>}
    <p className="flex items-center gap-2 text-sm"><ShieldCheck size={18} className="text-emerald-700" aria-hidden="true" />You have allowed academic records to be used.<button className="underline" disabled={busy} onClick={() => run(() => campusApi.setConsent('academic_records', false))}>Withdraw permission</button></p>
  </div>;
}
const VERIFICATION: Record<string, string> = {
  not_submitted: 'Not submitted', pending: 'Awaiting staff review', verified: 'Verified by staff', rejected: 'Not accepted',
};
const loadEvidence = async () => { const [profile, documents] = await Promise.all([studentApi.profile(), learnerApi.documents()]); return { profile, documents }; };

/** Self-reported details and submitted documents, kept visibly separate from verified institution records. */
function AcademicEvidence() {
  const query = useQuery(loadEvidence);
  if (query.loading) return <Loading />;
  if (query.error) return <Failure error={query.error} retry={query.reload} />;
  const { profile, documents } = query.data!;
  if (!profile || profile.learner_type !== 'college') return null;
  const association = profile.institution_status ?? 'not_submitted';
  const year = profile.current_year ? (/^\d+$/.test(profile.current_year) ? `Year ${profile.current_year}` : profile.current_year) : null;
  const rows: [string, string | null][] = [['Institution', profile.institution], ['Course', [profile.qualification, profile.field_of_study].filter(Boolean).join(' · ') || null],
    ['Year and semester', [year, profile.semester && `Semester ${profile.semester}`].filter(Boolean).join(', ') || null], ['Enrolment number', profile.enrollment_number ?? null]];
  return <Card title="Academic details and verification">
    <p className="text-sm text-slate-600">Only records sent by your institution, or documents verified by staff, count as verified. Everything else here is what you told us.</p>
    <div className="mt-4 grid gap-6 lg:grid-cols-2">
      <section aria-labelledby="self-reported"><div className="flex flex-wrap items-center gap-2"><h3 id="self-reported" className="font-semibold">Your course details</h3><Badge status="self_reported">Self-reported</Badge></div>
        <dl className="mt-2 space-y-1 text-sm">{rows.map(([k, v]) => <div key={k} className="flex gap-2"><dt className="w-36 shrink-0 text-slate-500">{k}</dt><dd>{v || 'Not provided'}</dd></div>)}</dl>
        <p className="mt-3 text-sm">Institution association: <Badge status={association}>{VERIFICATION[association] ?? label(association)}</Badge></p>
        {profile.institution_status_reason && <p className="text-sm text-slate-600">{profile.institution_status_reason}</p>}</section>
      <section aria-labelledby="documents"><h3 id="documents" className="font-semibold">Submitted documents</h3>
        {!documents.length ? <Empty>No documents submitted yet.</Empty> : <ul className="mt-2 space-y-2">{documents.map(d => <li key={d.id} className="rounded-lg border border-purple-100 p-3 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2"><span className="font-semibold">{d.title}</span><Badge status={d.status}>{VERIFICATION[d.status] ?? label(d.status)}</Badge></div>
          <p className="text-slate-600">{DOCUMENT_TYPES[d.document_type] ?? label(d.document_type)} · uploaded {new Date(d.created_at).toLocaleDateString()}</p>
          {d.review_reason && <p className="text-slate-600">Reviewer note: {d.review_reason}</p>}</li>)}</ul>}
        <Link className="mt-3 inline-block text-sm text-purple-700 underline" href="/dashboard/profile">Upload or manage documents</Link></section>
    </div>
  </Card>;
}

function AcademicsPage() {
  const query = useQuery(campusApi.academic);
  return <><Heading description="Subject-wise performance from your institution's records, with the evidence behind every indicator.">Academic overview</Heading><div className="space-y-6">{query.loading ? <Loading /> : query.error ? <Failure error={query.error} retry={query.reload} /> : <Summary data={query.data!} reload={query.reload} />}<AcademicEvidence /></div></>;
}

export default withStudentAccess(AcademicsPage);
