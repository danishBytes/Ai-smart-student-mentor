'use client';
import { useEffect, useRef, useState } from 'react';
import { apiRequest } from '@/lib/api';
import { errorMessage } from '@/lib/student-api';
import { Card, buttonClass, inputClass, secondaryButtonClass } from '@/components/student/ui';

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
    {d.metrics && <dl className="grid gap-2 sm:grid-cols-2">{Object.entries(d.metrics).map(([k, v]) => <div key={k} className="rounded border border-slate-200 p-2"><dt className="text-xs text-slate-500">{metricLabel(k)}</dt><dd className="text-lg font-semibold">{v === null ? <span title="Hidden: group too small">hidden</span> : v}</dd></div>)}</dl>}
    {d.assessment_areas && <div><p className="font-semibold">Assessment areas</p>{areas.length ? <ul className="text-sm">{areas.map(a => <li key={a.area}>{a.area}: average {a.mean_percent}% across {a.students} learners</li>)}</ul> : <p className="text-sm">No area has enough learners to report without identifying individuals.</p>}</div>}
    {d.academic_subjects && subjects.length > 0 && <div><p className="font-semibold">Academic subjects</p><ul className="text-sm">{subjects.map(s => <li key={s.code}>{s.code} {s.name}: average {s.mean_percent}% ({s.students} learners)</li>)}</ul></div>}
    {d.items && d.items.length > 0 && <ul className="space-y-3">{d.items.map(item => <li key={item.kind + item.id} className="rounded border border-slate-200 p-3">
      <p className="font-semibold">{item.title} <span className="text-xs font-normal text-slate-500">{item.kind === 'document' ? item.document_type?.replaceAll('_', ' ') : 'institution association'}</span></p>
      <p className="text-sm">{item.student_name}{item.enrollment_number ? ` · ${item.enrollment_number}` : ''}{item.waiting_days !== undefined ? ` · waiting ${item.waiting_days} day(s)` : ''}</p>
      <ul className="mt-1 text-sm">{item.checks.map(c => <li key={c.check}><span aria-hidden="true">{c.ok ? '✓' : '⚠'}</span> <span className="sr-only">{c.ok ? 'Passed:' : 'Needs attention:'}</span> {c.check} — {c.detail}</li>)}</ul>
      <div className="mt-2 flex gap-2">{item.actions.filter(a => actions.includes(a)).map(a => <button key={a} type="button" className={a.endsWith('.verify') ? buttonClass : secondaryButtonClass} onClick={() => onAction(a, item)}>{ACTION_LABELS[a]}</button>)}</div>
    </li>)}</ul>}
    {d.steps && (d.steps.length ? <ol className="list-decimal pl-5 text-sm">{d.steps.map(s => <li key={s}>{s}</li>)}</ol> : null)}
    {reply.citations.length > 0 && <div className="text-sm"><p className="font-semibold">Sources</p><ul>{reply.citations.map(c => <li key={c.label}>[{c.label}] {c.title} <span className="text-xs text-slate-500">{c.origin}</span></li>)}</ul></div>}
    {reply.note && <p className="text-xs text-slate-500">{reply.note}</p>}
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

  return <Card title="AI assistant" description="Ask about analytics, cohort performance, the verification queue, the knowledge base or how to do something in this portal. English, हिन्दी and Hinglish are supported.">
    <div className="space-y-4">
      {caps && <p className="text-xs text-slate-500">{caps.privacy} Sensitive actions always ask you to confirm and are recorded in the audit log.</p>}
      {caps && <div className="flex flex-wrap gap-2" aria-label="Suggested questions">{caps.tools.filter(t => SUGGESTIONS[t]).map(t => <button key={t} type="button" className={secondaryButtonClass} disabled={busy} onClick={() => send(SUGGESTIONS[t])}>{SUGGESTIONS[t]}</button>)}</div>}
      <ol className="space-y-4" aria-live="polite">{turns.map((turn, i) => <li key={i} className="space-y-2">
        <p className="rounded bg-purple-50 p-2 text-sm"><span className="sr-only">You asked: </span>{turn.question}</p>
        {turn.reply ? <Reply reply={turn.reply} actions={caps?.actions ?? []} onAction={(kind, item) => { setPending({ kind, item }); setPrepared(undefined); setReason(''); setStatus(''); }} /> : turn.error ? <p role="alert" className="text-red-700">{turn.error}</p> : <p role="status">Thinking…</p>}
      </li>)}</ol>
      {pending && <div role="alertdialog" aria-labelledby="assistant-confirm-title" className="space-y-2 rounded border-2 border-amber-400 bg-amber-50 p-3">
        <p id="assistant-confirm-title" className="font-semibold">{prepared ? prepared.summary : `${ACTION_LABELS[pending.kind]} "${pending.item.title}" for ${pending.item.student_name}?`}</p>
        {!prepared && pending.kind.endsWith('.reject') && <label className="block text-sm">Reason the learner will see (required)<textarea className={inputClass} rows={2} maxLength={1000} value={reason} onChange={e => setReason(e.target.value)} /></label>}
        {!prepared ? <div className="flex gap-2"><button type="button" className={buttonClass} disabled={pending.kind.endsWith('.reject') && !reason.trim()} onClick={prepare}>Continue</button><button type="button" className={secondaryButtonClass} onClick={cancel}>Cancel</button></div>
          : <div className="flex gap-2"><button ref={confirmRef} type="button" className={buttonClass} onClick={confirm}>Confirm</button><button type="button" className={secondaryButtonClass} onClick={cancel}>Cancel</button><span className="self-center text-xs text-slate-500">Expires in 5 minutes.</span></div>}
      </div>}
      {status && <p role="status">{status}</p>}
      <form className="flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); void send(question); }}>
        <label className="sr-only" htmlFor="assistant-question">Ask the assistant</label>
        <input id="assistant-question" className={inputClass + ' min-w-0 flex-1'} maxLength={1000} placeholder="Ask a question…" value={question} onChange={e => setQuestion(e.target.value)} />
        <label className="sr-only" htmlFor="assistant-language">Reply language</label>
        <select id="assistant-language" className={inputClass + ' w-auto'} value={language} onChange={e => setLanguage(e.target.value)}><option value="">Auto language</option><option value="en">English</option><option value="hi">हिन्दी</option><option value="hinglish">Hinglish</option></select>
        <button className={buttonClass} disabled={busy || question.trim().length < 2}>{busy ? 'Asking…' : 'Ask'}</button>
      </form>
    </div>
  </Card>;
}
