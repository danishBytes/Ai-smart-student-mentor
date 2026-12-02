"use client";
import { withStudentAccess } from '@/components/student/access';
import { useEffect, useRef, useState } from 'react';
import { History, MessageSquarePlus, Plus, Sparkles, X } from 'lucide-react';
import { studentApi } from '@/lib/student-api';
import { Empty, Failure, Loading, inputClass, useQuery } from '@/components/student/ui';
import { MentorChat, MentorInfo } from '@/components/student/MentorChat';
import { mentorLanguageName, voiceOf, type MentorLanguage } from '@/lib/voice';
import { friendlyMentorMessage } from '@/lib/plain-language';

const languageNote = 'Hindi and Hinglish answers may be a little less accurate than English.';

function MentorPage() {
  const status = useQuery(studentApi.mentorStatus);
  const query = useQuery(studentApi.conversations);
  const [selected, setSelected] = useState<string | null>(null);
  const [title, setTitle] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [language, setLanguage] = useState<MentorLanguage>('en');
  const [historyOpen, setHistoryOpen] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  // Start in the learner's preferred language; they can switch per conversation. A choice made
  // before the profile arrives wins, so a slow profile response never overrides the student.
  const chosen = useRef(false);
  useEffect(() => { let active = true; studentApi.profile().then(p => { if (active && !chosen.current && p?.preferred_language) setLanguage(p.preferred_language); }, () => undefined); return () => { active = false; }; }, []);
  const [readAloud, setReadAloud] = useState(false);
  // Until the student picks one, show the most recent conversation (the list is newest first).
  const active = selected ?? query.data?.[0]?.id ?? null;
  const activeTitle = query.data?.find(c => c.id === active)?.title;

  // History drawer: focus moves in on open, Tab stays inside, Escape closes and focus returns.
  useEffect(() => {
    if (!historyOpen) return;
    const drawer = document.getElementById('mentor-history');
    const controls = () => Array.from(drawer?.querySelectorAll<HTMLElement>('a, button:not(:disabled), input:not(:disabled)') ?? []);
    controls()[0]?.focus();
    const button = toggle.current;
    function key(event: KeyboardEvent) {
      if (event.key === 'Escape') setHistoryOpen(false);
      const list = controls();
      if (event.key === 'Tab' && list.length) {
        const first = list[0], last = list[list.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      }
    }
    document.addEventListener('keydown', key);
    return () => { document.removeEventListener('keydown', key); button?.focus(); };
  }, [historyOpen]);

  async function create(name: string) {
    setBusy(true); setError(undefined);
    try { const conversation = await studentApi.newConversation(name || 'Learning conversation'); setTitle(''); setSelected(conversation.id); setHistoryOpen(false); query.reload(); }
    catch (e) { setError(e); }
    finally { setBusy(false); }
  }
  const cold = status.data && (!status.data.ready || status.data.model_state === 'cold' || status.data.model_state === 'loading');

  return <div className="mentor-page">
    <header className="mentor-header">
      <div className="flex min-w-0 items-center gap-1.5">
        <button ref={toggle} type="button" className="mentor-icon-button" aria-label="Chat history" title="Chat history" aria-expanded={historyOpen} aria-controls="mentor-history" onClick={() => setHistoryOpen(v => !v)}><History size={19} aria-hidden="true" /></button>
        <div className="min-w-0 pl-1"><h1 className="mentor-title">AI Mentor</h1>{activeTitle && <p className="mentor-subtitle" title={activeTitle}>{activeTitle}</p>}</div>
      </div>
      <div className="flex shrink-0 items-center gap-1.5">
        <button type="button" className="mentor-icon-button" aria-label="New chat" title="New chat" disabled={busy} onClick={() => void create('')}><MessageSquarePlus size={19} aria-hidden="true" /></button>
        <MentorInfo info={status.data?.data_processing} language={voiceOf(language)} extra={languageNote} />
        <label className="sr-only" htmlFor="mentor-language">Language for voice and answers</label>
        <select id="mentor-language" className="mentor-select" title={languageNote} value={language} onChange={e => { chosen.current = true; setLanguage(e.target.value as MentorLanguage); }}>{(Object.keys(mentorLanguageName) as MentorLanguage[]).map(code => <option key={code} value={code}>{mentorLanguageName[code]}</option>)}</select>
      </div>
    </header>

    {cold && <div className="mentor-thread w-full pt-3"><div role="status" data-model-state={status.data!.model_state ?? undefined} className="mentor-banner"><p>{friendlyMentorMessage(status.data!.message)}</p><button type="button" className="button-secondary" onClick={status.reload}>Check again</button></div></div>}
    {!!error && !historyOpen && <div className="mentor-thread w-full pt-3"><Failure error={error} /></div>}

    <div className="mentor-body">
      {busy ? <div className="mentor-thread w-full pt-6"><Loading text="Creating your conversation…" /></div>
        : active ? <MentorChat key={active} id={active} language={language} readAloud={readAloud} onReadAloudChange={setReadAloud} />
        : query.loading ? <div className="mentor-thread w-full pt-6"><Loading /></div>
        : <div className="mentor-start"><span className="mentor-mark" aria-hidden="true"><Sparkles size={24} /></span><h2>How can I help you learn today?</h2><p>Start a new conversation, or pick up an earlier one from your chat history.</p><button type="button" className="student-button" onClick={() => void create('')}><Plus size={17} aria-hidden="true" />Start a conversation</button></div>}
    </div>

    <div className={`mentor-scrim ${historyOpen ? 'is-open' : ''}`} aria-hidden="true" onClick={() => setHistoryOpen(false)} />
    <aside id="mentor-history" className={`mentor-drawer ${historyOpen ? 'is-open' : ''}`} aria-label="Chat history" inert={!historyOpen}>
      <div className="flex items-center justify-between gap-2 px-4 pt-4"><h2 className="text-sm font-semibold">Chat history</h2><button type="button" className="mentor-icon-button" aria-label="Close chat history" onClick={() => setHistoryOpen(false)}><X size={18} aria-hidden="true" /></button></div>
      <form className="space-y-2 border-b border-[var(--ts-border)] px-4 pb-4 pt-3" onSubmit={event => { event.preventDefault(); void create(title.trim()); }}>
        <label className="text-xs font-medium text-[var(--ts-muted)]" htmlFor="conversation-title">New conversation title <span className="text-slate-500">(optional)</span></label>
        <input id="conversation-title" className={inputClass + ' mentor-drawer-input'} value={title} maxLength={200} placeholder="For example: Python decorators" onChange={e => setTitle(e.target.value)} />
        <button className="mentor-new-button" disabled={busy}><Plus size={16} aria-hidden="true" />{busy ? 'Creating…' : 'New conversation'}</button>
      </form>
      {!!error && historyOpen && <div className="px-4 pt-3"><Failure error={error} /></div>}
      <div className="min-h-0 flex-1 overflow-y-auto px-2 py-3">
        {query.loading ? <Loading /> : query.error ? <Failure error={query.error} retry={query.reload} /> : <nav aria-label="Conversations" className="space-y-0.5">
          {!query.data?.length && <Empty>No conversations yet.</Empty>}
          {query.data?.map(c => <button key={c.id} type="button" title={c.title} onClick={() => { setSelected(c.id); setHistoryOpen(false); }} aria-pressed={c.id === active} className="mentor-history-item">{c.title}</button>)}
        </nav>}
      </div>
    </aside>
  </div>;
}

export default withStudentAccess(MentorPage);
