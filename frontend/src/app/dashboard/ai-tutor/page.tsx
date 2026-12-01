"use client";
import { withStudentAccess } from '@/components/student/access';
import { useEffect, useRef, useState } from 'react';
import { studentApi } from '@/lib/student-api';
import { Card, Heading, Empty, Failure, Loading, buttonClass, inputClass, useQuery } from '@/components/student/ui';
import { MentorChat } from '@/components/student/MentorChat';
import { mentorLanguageName, type MentorLanguage } from '@/lib/voice';

function MentorPage() {
  const status = useQuery(studentApi.mentorStatus);
  const query = useQuery(studentApi.conversations);
  const [selected, setSelected] = useState<string | null>(null);
  const [title, setTitle] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [language, setLanguage] = useState<MentorLanguage>('en');
  // Start in the learner's preferred language; they can switch per conversation. A choice made
  // before the profile arrives wins, so a slow profile response never overrides the student.
  const chosen = useRef(false);
  useEffect(() => { let active = true; studentApi.profile().then(p => { if (active && !chosen.current && p?.preferred_language) setLanguage(p.preferred_language); }, () => undefined); return () => { active = false; }; }, []);
  const [readAloud, setReadAloud] = useState(false);
  // Until the student picks one, show the most recent conversation (the list is newest first).
  const active = selected ?? query.data?.[0]?.id ?? null;
  return <><Heading description="Your personal tutor: ask about a concept, your code, a school subject or your career. Say “I didn’t understand” and it explains again more simply. Type or speak; answers that use Trialshopy material list their sources.">AI Mentor</Heading>{status.data && (!status.data.ready || status.data.model_state === 'cold' || status.data.model_state === 'loading') && <div role="status" data-model-state={status.data.model_state ?? undefined} className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-amber-50 p-4"><p>{status.data.message}</p><button type="button" className="button-secondary" onClick={status.reload}>Check again</button></div>}
    <div className="mb-5 flex flex-wrap items-center gap-3"><label className="text-sm font-semibold" htmlFor="mentor-language">Language for voice and answers</label><select id="mentor-language" className={inputClass + ' max-w-56'} value={language} onChange={e => { chosen.current = true; setLanguage(e.target.value as MentorLanguage); }}>{(Object.keys(mentorLanguageName) as MentorLanguage[]).map(code => <option key={code} value={code}>{mentorLanguageName[code]}</option>)}</select><span className="text-xs text-slate-600">Hindi and Hinglish answers depend on the configured AI model and may be less accurate than English.</span></div>
    <div className="grid gap-6 lg:grid-cols-[280px_1fr]"><Card title="Conversations"><form className="space-y-3" onSubmit={async event => { event.preventDefault(); setBusy(true); setError(undefined); try { const conversation = await studentApi.newConversation(title.trim() || 'Learning conversation'); setTitle(''); setSelected(conversation.id); query.reload(); } catch (e) { setError(e); } finally { setBusy(false); } }}><label className="text-sm" htmlFor="conversation-title">New conversation title <span className="text-slate-500">(optional)</span></label><input id="conversation-title" className={inputClass} value={title} maxLength={200} placeholder="For example: Python decorators" onChange={e => setTitle(e.target.value)} /><button className={buttonClass} disabled={busy}>{busy ? 'Creating…' : 'New conversation'}</button></form>{!!error && <Failure error={error} />}{query.loading ? <Loading /> : query.error ? <Failure error={query.error} retry={query.reload} /> : <nav aria-label="Conversations" className="max-h-64 space-y-2 overflow-y-auto pr-1 lg:max-h-[60vh]">{!query.data?.length && <Empty>No conversations yet.</Empty>}{query.data?.map(c => <button key={c.id} onClick={() => setSelected(c.id)} aria-pressed={c.id === active} className="block w-full break-words rounded-lg border border-purple-100 p-3 text-left text-sm hover:bg-purple-50 aria-pressed:bg-purple-100">{c.title}</button>)}</nav>}</Card><Card title="Your learning conversation">{busy ? <Loading text="Creating your conversation…" /> : active ? <MentorChat key={active} id={active} language={language} readAloud={readAloud} onReadAloudChange={setReadAloud} /> : <Empty>Select a conversation or create one to start.</Empty>}</Card></div></>;
}

export default withStudentAccess(MentorPage);
