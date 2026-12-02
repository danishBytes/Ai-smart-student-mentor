"use client";
import { useCallback, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { studentApi } from '@/lib/student-api';
import type { Execution } from '@/lib/student-types';
import { Badge, Card, Empty, Failure, Heading, Query, buttonClass } from './ui';

export function AssessmentDetails({ id }: { id: string }) {
  const load = useCallback(() => studentApi.assessment(id), [id]);
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  async function start() {
    setBusy(true); setError(undefined);
    try { const attempt = await studentApi.start(id); router.push(`/dashboard/assessments/attempts/${attempt.id}`); }
    catch (e) { setError(e); setBusy(false); }
  }
  return <><Heading>Assessment details</Heading><Query load={load}>{a => <Card title={a.title}><p className="leading-relaxed">{a.description}</p><div className="status-tiles"><div className="status-tile"><p className="tile-label">Questions</p><p className="!mt-1 text-xl font-semibold text-[var(--ink-900)]">{a.questions.length}</p></div><div className="status-tile"><p className="tile-label">Level</p><p className="!mt-1 text-xl font-semibold capitalize text-[var(--ink-900)]">{a.difficulty}</p></div><div className="status-tile"><p className="tile-label">Topic</p><p className="!mt-1 text-xl font-semibold text-[var(--ink-900)]">{a.category}</p></div></div><p className="meta">Answer every question, then submit. You’ll see your score and an explanation for each answer straight away. You can save and come back later.</p>{!!error && <Failure error={error} />}<button className={buttonClass} disabled={busy || !a.questions.length} onClick={start}>{busy ? 'Starting…' : 'Start a new attempt'}</button>{!a.questions.length && <Empty>This assessment has no questions yet.</Empty>}</Card>}</Query></>;
}
function AnswerForm({ attempt }: { attempt: Execution }) {
  const router = useRouter();
  const [answers, setAnswers] = useState<Record<string, string | boolean>>(() => Object.fromEntries((attempt.draft_answers ?? []).map(a => [a.question_id, a.submitted_answer])));
  const [revision, setRevision] = useState(attempt.draft_revision ?? 0);
  const [saved, setSaved] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [closed, setClosed] = useState(attempt.status !== 'in_progress');
  async function saveDraft() {
    if (busy) return;
    setBusy(true); setError(undefined); setSaved('');
    try {
      const result = await studentApi.saveAnswers(attempt.id, Object.entries(answers).map(([question_id, submitted_answer]) => ({ question_id, submitted_answer })), revision);
      setRevision(result.draft_revision); setSaved('Draft saved. You can leave and resume this attempt later.');
    } catch (error) { setError(error); } finally { setBusy(false); }
  }
  if (closed) return <Card title="Assessment submitted"><Link className="inline-link" href={`/dashboard/assessments/attempts/${attempt.id}/result`}>View your result</Link></Card>;
  return <form className="space-y-5" onSubmit={async event => {
    event.preventDefault(); if (busy) return; setBusy(true); setError(undefined);
    try {
      await studentApi.submit(attempt.id, attempt.questions.map(q => ({ question_id: q.id, submitted_answer: answers[q.id] })));
      setClosed(true); router.push(`/dashboard/assessments/attempts/${attempt.id}/result`);
    } catch (e) {
      // A response can be lost after commit; reconcile without posting the attempt twice.
      try { const latest = await studentApi.attempt(attempt.id); if (latest.status === 'completed') { setClosed(true); return; } } catch { /* Preserve the original submission error. */ }
      setError(e);
    } finally { setBusy(false); }
  }}><p className="inline-note">Leaving before you finish? Press “Save draft” and your answers will be waiting when you come back.</p>{attempt.questions.map((q, i) => <fieldset key={q.id} disabled={busy} className="item-card space-y-3 !p-5"><legend className="float-left mb-3 w-full font-semibold text-[var(--ink-900)]"><span className="mr-2 text-[var(--brand-600)]">{i + 1}.</span>{q.question_text} <span className="meta font-normal">· {q.points} {q.points === 1 ? 'point' : 'points'}</span></legend>{(q.question_type === 'true_false' ? [true, false] : q.options ?? []).map((option, index) => <label className="option-row clear-left" key={index}><input required type="radio" name={q.id} checked={answers[q.id] === option} onChange={() => { setAnswers(prev => ({ ...prev, [q.id]: option })); setSaved('Unsaved changes.'); }} /><span>{typeof option === 'boolean' ? option ? 'True' : 'False' : option}</span></label>)}</fieldset>)}<p role="status" className="meta">{saved}</p>{!!error && <Failure error={error} />}<div className="button-row"><button type="button" className="button-secondary" disabled={busy} onClick={saveDraft}>Save draft</button><button className={buttonClass} disabled={busy || !attempt.questions.length || attempt.questions.some(q => answers[q.id] === undefined)}>{busy ? 'Submitting…' : 'Submit assessment'}</button></div></form>;
}
export function AssessmentAttempt({ id }: { id: string }) {
  const load = useCallback(() => studentApi.attempt(id), [id]);
  return <><Heading>Assessment attempt</Heading><Query load={load}>{attempt => <AnswerForm key={attempt.id} attempt={attempt} />}</Query></>;
}
const answerText = (value: string | boolean | null) => value === null ? 'Not answered' : value === true ? 'True' : value === false ? 'False' : value;

export function AssessmentResult({ id }: { id: string }) {
  const load = useCallback(async () => { const [result, execution] = await Promise.all([studentApi.result(id), studentApi.attempt(id)]); return { result, execution }; }, [id]);
  return <><Heading>Assessment result</Heading><Query load={load}>{({ result, execution }) => {
    const names = result.skill_names ?? {};
    const review = result.review ?? [];
    const correct = review.length ? review.filter(r => r.is_correct).length : result.responses.filter(r => r.is_correct).length;
    const total = review.length || result.responses.length;
    return <div className="space-y-5">
      <Card title="Your score">
        <div className="flex flex-wrap items-center gap-5"><span className="progress-ring !mb-0 !bg-[conic-gradient(var(--brand-500)_calc(var(--p)*1%),var(--ink-100)_0)] before:!bg-white" style={{ ['--p' as string]: result.max_score ? Math.round(result.score / result.max_score * 100) : 0 }} aria-hidden="true"><span className="!text-[var(--ink-900)]">{result.max_score ? Math.round(result.score / result.max_score * 100) : 0}%</span></span><div><p className="text-3xl font-semibold tracking-tight text-[var(--ink-900)]">{result.score} / {result.max_score}</p>
        <p className="meta">{correct} of {total} questions correct{result.completed_at && <> · {new Date(result.completed_at).toLocaleString()}</>}</p></div></div>
        <div className="mt-3 flex flex-wrap gap-3"><Link className={buttonClass} href={`/dashboard/assessments/${result.assessment_id}`}>Retake this assessment</Link><Link className="button-secondary" href="/dashboard/assessments">All quizzes</Link></div>
      </Card>
      <Card title="Question review">
        {review.length ? <ol className="space-y-4">{review.map((r, index) => <li key={r.question_id} className="item-card">
          <div className="flex flex-wrap items-start justify-between gap-2"><h3 className="item-title">{index + 1}. {r.question_text}</h3><Badge status={r.is_correct ? 'completed' : 'failed'}>{r.is_correct ? 'Correct' : 'Incorrect'}</Badge></div>
          <p className="text-sm text-[var(--ts-subtle)]">{r.skill_name}</p>
          <p className="mt-2">Your answer: <strong>{answerText(r.submitted_answer)}</strong></p>
          {!r.is_correct && <p>Correct answer: <strong>{answerText(r.correct_answer)}</strong></p>}
          {r.explanation && <p className="soft-panel is-brand mt-3 text-sm"><span className="font-semibold text-[var(--brand-800)]">Why: </span>{r.explanation}</p>}
        </li>)}</ol> : result.responses.map(r => <article key={r.id} className="border-b border-[var(--ink-150)] py-3"><h3 className="font-bold">{execution.questions.find(q => q.id === r.question_id)?.question_text ?? 'Question'}</h3><p>Your answer: {String(r.submitted_answer)}</p><p>{r.is_correct ? 'Correct' : 'Incorrect'} · {r.awarded_points} points</p></article>)}
      </Card>
      <Card title="Your skill results">
        {!result.evidence.length && <Empty>This quiz didn’t have enough questions to measure a skill level. Try another quiz.</Empty>}
        {result.evidence.map(e => <div key={e.id} className="item-card flex items-center justify-between gap-3 !p-3"><strong>{names[e.skill_id] ?? 'Skill'}</strong><Badge status="completed">Level {e.measured_level} of 5</Badge></div>)}
        <Link className="inline-link" href="/dashboard/skills">See all your skills</Link>
      </Card>
    </div>;
  }}</Query></>;
}
