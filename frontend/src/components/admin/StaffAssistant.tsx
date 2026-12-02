'use client';
import { useEffect, useRef, useState } from 'react';
import { apiRequest } from '@/lib/api';
import { errorMessage } from '@/lib/student-api';
import { Card, buttonClass, inputClass, secondaryButtonClass } from '@/components/student/ui';
import { ArrowUp, Bot, CheckCircle2, ShieldAlert, TriangleAlert } from 'lucide-react';

type Check = { check: string; ok: boolean; detail: string };
type Item = { id: string; kind: 'document' | 'institution'; title: string; document_type?: string; student_name: string; waiting_days?: number; enrollment_number?: string | null; checks: Check[]; actions: string[] };
type Area = { area?: string; code?: string; name?: string; students: number | null; mean_percent: number | null; suppressed: boolean };
type Citation = { label: string; title: string; origin: string };
export type AssistantReply = {
  tool: string; language: string; answer: string; note: string | null; citations: Citation[];
  data: { metrics?: Record<string, number | null>; assessment_areas?: Area[]; weakest_areas?: Area[]; academic_subjects?: Area[]; items?: Item[]; steps?: string[]; needs_other_role?: number };
};
type Capabilities = { role: string; tools: string[]; actions: string[]; privacy: string };
type Prepared = { kind: string; summary: string; reason: string | null; confirm_token: string; expires_at: string };
type Turn = { question: string; reply?: AssistantReply; error?: string };

const SUGGESTIONS: Record<string, string> = {
  analytics: 'Give me an overview of student activity',
  performance: 'Which assessment areas are students weakest in?',
  documents: 'Show the pending verification queue',
  knowledge: 'What skills does the data analyst career need?',
  help: 'How do I assign faculty to a department?',
};
const ACTION_LABELS: Record<string, string> = {
  'document.verify': 'Verify', 'document.reject': 'Reject', 'institution.verify': 'Verify', 'institution.reject': 'Reject',
};
export const metricLabel = (key: string) => key.replaceAll('_', ' ').replace(/^./, c => c.toUpperCase());

function Reply({ reply, actions, onAction }: { reply: AssistantReply; actions: string[]; onAction: (kind: string, item: Item) => void }) {
  const d = reply.data;
  const areas = (d.assessment_areas ?? []).filter(a => !a.suppressed);
  const subjects = (d.academic_subjects ?? []).filter(a => !a.suppressed);
  return <div className="space-y-3">
    <p className="whitespace-pre-wrap">{reply.answer}</p>
    {d.metrics && <dl className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{Object.entries(d.metrics).map(([k, v]) => <div key={k} className="status-tile"><dt className="text-xs text-[var(--ink-500)]">{metricLabel(k)}</dt><dd className="mt-1 text-xl font-semibold text-[var(--ink-900)]">{v === null ? <span className="text-sm font-medium text-[var(--ink-500)]" title="Hidden: group too small">Hidden</span> : v}</dd></div>)}</dl>}
    {d.assessment_areas && <div><p className="section-label mb-2">Quiz areas</p>{areas.length ? <ul className="text-sm">{areas.map(a => <li key={a.area}>{a.area}: average {a.mean_percent}% across {a.students} learners</li>)}</ul> : <p className="text-sm">No area has enough learners to report without identifying individuals.</p>}</div>}
    {d.academic_subjects && subjects.length > 0 && <div><p className="section-label mb-2">Academic subjects</p><ul className="text-sm">{subjects.map(s => <li key={s.code}>{s.code} {s.name}: average {s.mean_percent}% ({s.students} learners)</li>)}</ul></div>}
    {d.items && d.items.length > 0 && <ul className="space-y-3">{d.items.map(item => <li key={item.kind + item.id} className="item-card">
      <p className="item-title">{item.title} <span className="text-xs font-normal text-[var(--ink-500)]">{item.kind === 'document' ? item.document_type?.replaceAll('_', ' ') : 'institution confirmation'}</span></p>
      <p className="meta">{item.student_name}{item.enrollment_number ? ` · ${item.enrollment_number}` : ''}{item.waiting_days !== undefined ? ` · waiting ${item.waiting_days} day(s)` : ''}</p>
      <ul className="mt-2 space-y-1 text-sm">{item.checks.map(c => <li key={c.check} className="flex items-start gap-2">{c.ok ? <CheckCircle2 size={15} className="mt-0.5 shrink-0 text-[var(--ts-success-dot)]" aria-hidden="true" /> : <TriangleAlert size={15} className="mt-0.5 shrink-0 text-[var(--ts-warning-dot)]" aria-hidden="true" />}<span><span className="sr-only">{c.ok ? 'Passed:' : 'Needs attention:'}</span> {c.check} — <span className="text-[var(--ink-600)]">{c.detail}</span></span></li>)}</ul>
      <div className="mt-3 flex gap-2">{item.actions.filter(a => actions.includes(a)).map(a => <button key={a} type="button" className={a.endsWith('.verify') ? buttonClass : secondaryButtonClass} onClick={() => onAction(a, item)}>{ACTION_LABELS[a]}</button>)}</div>
    </li>)}</ul>}
    {d.steps && (d.steps.length ? <ol className="list-decimal pl-5 text-sm">{d.steps.map(s => <li key={s}>{s}</li>)}</ol> : null)}
    {reply.citations.length > 0 && <div className="text-sm"><p className="section-label mb-1">Sources</p><ul className="space-y-1">{reply.citations.map(c => <li key={c.label}><span className="mr-1 rounded bg-[var(--ink-100)] px-1.5 text-xs font-semibold">{c.label}</span>{c.title} <span className="text-xs text-[var(--ink-500)]">{c.origin}</span></li>)}</ul></div>}
    {reply.note && <p className="meta">{reply.note}</p>}
  </div>;
}

export function StaffAssistant() {
  const [caps, setCaps] = useState<Capabilities>();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState('');
  const [language, setLanguage] = useState('');
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState<{ kind: string; item: Item }>();
  const [reason, setReason] = useState('');
  const [prepared, setPrepared] = useState<Prepared>();
  const [status, setStatus] = useState('');
  const confirmRef = useRef<HTMLButtonElement>(null);
  useEffect(() => { apiRequest<Capabilities>('/api/v1/staff/assistant/capabilities').then(setCaps).catch(e => setStatus(errorMessage(e))); }, []);
  useEffect(() => { if (prepared) confirmRef.current?.focus(); }, [prepared]);

  async function send(text: string) {
    const q = text.trim();
    if (!q || busy) return;
    setBusy(true); setQuestion(''); setStatus('');
    setTurns(t => [...t, { question: q }]);
    try {
      const reply = await apiRequest<AssistantReply>('/api/v1/staff/assistant/ask', { method: 'POST', body: JSON.stringify({ question: q, language: language || null }) });
      setTurns(t => t.map((turn, i) => i === t.length - 1 ? { ...turn, reply } : turn));
    } catch (error) {
      setTurns(t => t.map((turn, i) => i === t.length - 1 ? { ...turn, error: errorMessage(error) } : turn));
    } finally { setBusy(false); }
  }
  async function prepare() {
    if (!pending) return;
    setStatus('');
    try {
      setPrepared(await apiRequest<Prepared>('/api/v1/staff/assistant/actions/prepare', { method: 'POST', body: JSON.stringify({ kind: pending.kind, target_id: pending.item.id, reason: reason.trim() || null }) }));
    } catch (error) { setStatus(errorMessage(error)); }
  }
  async function confirm() {
    if (!prepared) return;
    try {
      await apiRequest('/api/v1/staff/assistant/actions/confirm', { method: 'POST', body: JSON.stringify({ confirm_token: prepared.confirm_token, confirm: true }) });
      setStatus(`Done: ${prepared.summary.replace('You are about to ', '').replace(/\.$/, '')}.`);
      setTurns(t => t.map(turn => turn.reply?.data.items ? { ...turn, reply: { ...turn.reply, data: { ...turn.reply.data, items: turn.reply.data.items.filter(i => i.id !== pending?.item.id) } } } : turn));
    } catch (error) { setStatus(errorMessage(error)); }
    finally { setPrepared(undefined); setPending(undefined); setReason(''); }
  }
  function cancel() { setPrepared(undefined); setPending(undefined); setReason(''); setStatus('Cancelled. Nothing was changed.'); }

  return <Card title="Ask the assistant" icon={<Bot size={17} />} description="Ask about activity, how cohorts are doing, documents waiting for review, the knowledge base, or how to do something here. English, हिन्दी and Hinglish all work.">
    <div className="space-y-4">
      {caps && <p className="inline-note"><ShieldAlert size={16} aria-hidden="true" /><span>{caps.privacy} Anything that changes a record asks you to confirm first, and is recorded.</span></p>}
      {caps && <div className="flex flex-wrap gap-2" aria-label="Suggested questions">{caps.tools.filter(t => SUGGESTIONS[t]).map(t => <button key={t} type="button" className="chip" disabled={busy} onClick={() => send(SUGGESTIONS[t])}>{SUGGESTIONS[t]}</button>)}</div>}
      <ol className="space-y-6" aria-live="polite">{turns.map((turn, i) => <li key={i} className="space-y-3">
        <div className="flex justify-end"><p className="mentor-bubble text-sm"><span className="sr-only">You asked: </span>{turn.question}</p></div>
        <div className="flex items-start gap-3"><span className="mentor-mark !h-8 !w-8 !rounded-[10px] shrink-0" aria-hidden="true"><Bot size={15} /></span><div className="min-w-0 flex-1 text-sm leading-relaxed text-[var(--ink-800)]">{turn.reply ? <Reply reply={turn.reply} actions={caps?.actions ?? []} onAction={(kind, item) => { setPending({ kind, item }); setPrepared(undefined); setReason(''); setStatus(''); }} /> : turn.error ? <p role="alert" className="status-error">{turn.error}</p> : <p role="status" className="mentor-typing !m-0"><span className="mentor-dots" aria-hidden="true"><i /><i /><i /></span>Thinking…</p>}</div></div>
      </li>)}</ol>
      {pending && <div role="alertdialog" aria-labelledby="assistant-confirm-title" className="space-y-3 rounded-xl bg-[var(--ts-warning-soft)] p-4 shadow-[inset_0_0_0_1.5px_var(--ts-warning-dot)]">
        <p id="assistant-confirm-title" className="font-semibold">{prepared ? prepared.summary : `${ACTION_LABELS[pending.kind]} "${pending.item.title}" for ${pending.item.student_name}?`}</p>
        {!prepared && pending.kind.endsWith('.reject') && <label className="block text-sm">Reason the learner will see (required)<textarea className={inputClass} rows={2} maxLength={1000} value={reason} onChange={e => setReason(e.target.value)} /></label>}
        {!prepared ? <div className="flex gap-2"><button type="button" className={buttonClass} disabled={pending.kind.endsWith('.reject') && !reason.trim()} onClick={prepare}>Continue</button><button type="button" className={secondaryButtonClass} onClick={cancel}>Cancel</button></div>
          : <div className="flex gap-2"><button ref={confirmRef} type="button" className={buttonClass} onClick={confirm}>Confirm</button><button type="button" className={secondaryButtonClass} onClick={cancel}>Cancel</button><span className="meta self-center">This confirmation expires in 5 minutes.</span></div>}
      </div>}
      {status && <p role="status" className="meta">{status}</p>}
      <form className="mentor-input-box !flex-row flex-wrap items-center !gap-2 !p-2 !pl-4" onSubmit={e => { e.preventDefault(); void send(question); }}>
        <label className="sr-only" htmlFor="assistant-question">Ask the assistant</label>
        <input id="assistant-question" className="mentor-textarea min-w-0 flex-1 !min-h-0 focus:outline-none" maxLength={1000} placeholder="Ask a question…" value={question} onChange={e => setQuestion(e.target.value)} />
        <label className="sr-only" htmlFor="assistant-language">Reply language</label>
        <select id="assistant-language" className="mentor-select" value={language} onChange={e => setLanguage(e.target.value)}><option value="">Auto language</option><option value="en">English</option><option value="hi">हिन्दी</option><option value="hinglish">Hinglish</option></select>
        <button className="mentor-send" aria-label={busy ? 'Asking…' : 'Ask'} disabled={busy || question.trim().length < 2}><ArrowUp size={18} aria-hidden="true" /></button>
      </form>
    </div>
  </Card>;
}
