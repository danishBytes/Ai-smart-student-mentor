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
  return <><Heading>Assessment details</Heading><Query load={load}>{a => <Card title={a.title}><p>{a.description}</p><p>{a.category} · {a.difficulty} · {a.questions.length} questions</p><p>Answer every question before submitting. Answers are graded by the server.</p>{!!error && <Failure error={error} />}<button className={buttonClass} disabled={busy || !a.questions.length} onClick={start}>{busy ? 'Starting…' : 'Start a new attempt'}</button>{!a.questions.length && <Empty>This assessment has no questions yet.</Empty>}</Card>}</Query></>;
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
  if (closed) return <Card title="Assessment submitted"><Link className="text-purple-700 underline" href={`/dashboard/assessments/attempts/${attempt.id}/result`}>View your result</Link></Card>;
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
  }}><p className="text-sm">Save a draft before leaving or reloading. Saved answers are restored when you resume this attempt.</p>{attempt.questions.map((q, i) => <fieldset key={q.id} disabled={busy} className="space-y-3 rounded-2xl border border-purple-100 bg-white p-5"><legend className="px-2 font-bold">{i + 1}. {q.question_text} ({q.points} points)</legend>{(q.question_type === 'true_false' ? [true, false] : q.options ?? []).map((option, index) => <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-purple-100 p-3" key={index}><input required type="radio" name={q.id} checked={answers[q.id] === option} onChange={() => { setAnswers(prev => ({ ...prev, [q.id]: option })); setSaved('Unsaved changes.'); }} /><span>{typeof option === 'boolean' ? option ? 'True' : 'False' : option}</span></label>)}</fieldset>)}<p role="status">{saved}</p>{!!error && <Failure error={error} />}<button type="button" className={buttonClass} disabled={busy} onClick={saveDraft}>Save draft</button> <button className={buttonClass} disabled={busy || !attempt.questions.length || attempt.questions.some(q => answers[q.id] === undefined)}>{busy ? 'Submitting…' : 'Submit assessment'}</button></form>;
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
        <p className="text-3xl font-bold">{result.score} / {result.max_score}</p>
        <p>{correct} of {total} questions correct{result.completed_at && <> · {new Date(result.completed_at).toLocaleString()}</>}</p>
        <div className="mt-3 flex flex-wrap gap-3"><Link className={buttonClass} href={`/dashboard/assessments/${result.assessment_id}`}>Retake this assessment</Link><Link className="self-center text-purple-700 underline" href="/dashboard/assessments">All assessments</Link></div>
      </Card>
      <Card title="Question review">
        {review.length ? <ol className="space-y-4">{review.map((r, index) => <li key={r.question_id} className="rounded-xl border border-purple-100 p-4">
          <div className="flex flex-wrap items-start justify-between gap-2"><h3 className="font-bold">{index + 1}. {r.question_text}</h3><Badge status={r.is_correct ? 'completed' : 'failed'}>{r.is_correct ? 'Correct' : 'Incorrect'}</Badge></div>
          <p className="text-sm text-[var(--ts-subtle)]">{r.skill_name}</p>
          <p className="mt-2">Your answer: <strong>{answerText(r.submitted_answer)}</strong></p>
          {!r.is_correct && <p>Correct answer: <strong>{answerText(r.correct_answer)}</strong></p>}
          {r.explanation && <p className="mt-2 rounded-lg bg-purple-50 p-3 text-sm"><span className="font-semibold">Why: </span>{r.explanation}</p>}
        </li>)}</ol> : result.responses.map(r => <article key={r.id} className="border-b border-purple-100 py-3"><h3 className="font-bold">{execution.questions.find(q => q.id === r.question_id)?.question_text ?? 'Question'}</h3><p>Your answer: {String(r.submitted_answer)}</p><p>{r.is_correct ? 'Correct' : 'Incorrect'} · {r.awarded_points} points</p></article>)}
      </Card>
      <Card title="Your skill results">
        {!result.evidence.length && <Empty>This assessment did not have enough questions to measure a skill level. Try another assessment.</Empty>}
        {result.evidence.map(e => <p key={e.id}><strong>{names[e.skill_id] ?? 'Skill'}</strong>: measured level {e.measured_level} of 5 (from this assessment)</p>)}
        <Link className="text-purple-700 underline" href="/dashboard/skills">View skill analysis</Link>
      </Card>
    </div>;
  }}</Query></>;
}
