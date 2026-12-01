"use client";
import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { ArrowUp, Info, Loader2, Mic, MicOff, Sparkles, Volume2, VolumeX, X } from 'lucide-react';
import { studentApi, type MentorDataProcessing } from '@/lib/student-api';
import { useSpeechInput, useSpeechOutput, type MentorLanguage, voiceOf } from '@/lib/voice';
import { Failure, Loading, ExternalLink, useQuery } from './ui';
import { MentorText } from './MentorText';
import { AiDataNotice } from './AiDataNotice';

export const voiceText = {
  en: { message: 'Message your mentor', placeholder: 'What should I focus on learning next?', send: 'Send message', sending: 'Sending…', speak: 'Speak', stop: 'Stop listening', listening: 'Microphone on — listening', micOff: 'Microphone off', readAloud: 'Read answers aloud', listen: 'Listen', stopAudio: 'Stop audio', preparing: 'Your mentor is preparing a response…', empty: 'Ask your mentor a question to begin.', you: 'You', mentor: 'AI Mentor', sources: 'Sources', retry: 'If a request fails, check the refreshed history before sending again.', privacy: 'Voice input uses your browser’s speech-to-text. Browsers such as Chrome and Edge send your speech to the browser maker’s online service (for example Google or Microsoft), so voice input may not work offline. Trialshopy never receives or stores audio, only the text you send. Read-aloud uses your browser’s voices, and some of them are online services too. To keep your voice private, type instead.', noVoice: 'Voice input is not available in this browser — please type.', progressNote: 'Your chats are saved so you can continue later. Chat practice is advice only: it is not graded and does not count as course completion or measured skill. Assessments and reviewed evidence measure skills.', about: 'Privacy and how the Mentor works', aboutShort: 'Privacy', close: 'Close', voiceTitle: 'Voice', chatsTitle: 'Your chats' },
  hi: { message: 'अपने मेंटर को संदेश लिखें', placeholder: 'मुझे आगे क्या सीखना चाहिए?', send: 'संदेश भेजें', sending: 'भेजा जा रहा है…', speak: 'बोलें', stop: 'सुनना बंद करें', listening: 'माइक्रोफ़ोन चालू — सुन रहा है', micOff: 'माइक्रोफ़ोन बंद', readAloud: 'उत्तर पढ़कर सुनाएँ', listen: 'सुनें', stopAudio: 'आवाज़ बंद करें', preparing: 'आपका मेंटर उत्तर तैयार कर रहा है…', empty: 'शुरू करने के लिए अपने मेंटर से एक प्रश्न पूछें।', you: 'आप', mentor: 'AI मेंटर', sources: 'स्रोत', retry: 'अगर अनुरोध विफल हो, तो दोबारा भेजने से पहले इतिहास देखें।', privacy: 'वॉइस इनपुट आपके ब्राउज़र की speech-to-text सुविधा से चलता है। Chrome और Edge जैसे ब्राउज़र आपकी आवाज़ ब्राउज़र कंपनी (जैसे Google या Microsoft) की ऑनलाइन सेवा को भेजते हैं, इसलिए बिना इंटरनेट के वॉइस इनपुट शायद काम न करे। Trialshopy कोई ऑडियो प्राप्त या संग्रहीत नहीं करता, केवल आपका भेजा गया टेक्स्ट। उत्तर पढ़कर सुनाने के लिए ब्राउज़र की आवाज़ें इस्तेमाल होती हैं, और इनमें से कुछ भी ऑनलाइन सेवाएँ हैं। अपनी आवाज़ निजी रखने के लिए टाइप करें।', noVoice: 'इस ब्राउज़र में वॉइस इनपुट उपलब्ध नहीं है — कृपया टाइप करें।', progressNote: 'आपकी बातचीत सहेजी जाती है ताकि आप बाद में जारी रख सकें। चैट में किया गया अभ्यास केवल सलाह है: इसे grade नहीं किया जाता और यह course पूरा होने या मापी गई skill में नहीं गिना जाता। Skills assessments और जाँचे गए प्रमाण से मापी जाती हैं।', about: 'गोपनीयता और मेंटर कैसे काम करता है', aboutShort: 'गोपनीयता', close: 'बंद करें', voiceTitle: 'आवाज़', chatsTitle: 'आपकी बातचीत' },
};

/**
 * The Mentor's data-processing, voice and progress disclosures, behind a compact header button.
 * The wording is unchanged from the inline notes it replaces; only the placement moved.
 */
export function MentorInfo({ info, language, extra }: { info?: MentorDataProcessing; language: 'en' | 'hi'; extra?: string }) {
  const t = voiceText[language];
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const panelId = useId();
  useEffect(() => {
    if (!open) return;
    function outside(event: PointerEvent) { if (!root.current?.contains(event.target as Node)) setOpen(false); }
    function key(event: KeyboardEvent) { if (event.key === 'Escape') { setOpen(false); button.current?.focus(); } }
    document.addEventListener('pointerdown', outside);
    document.addEventListener('keydown', key);
    return () => { document.removeEventListener('pointerdown', outside); document.removeEventListener('keydown', key); };
  }, [open]);
  return <div ref={root} className="mentor-info">
    <button ref={button} type="button" className="mentor-ghost-button" aria-label={t.about} title={t.about} aria-expanded={open} aria-controls={panelId} onClick={() => setOpen(v => !v)}>
      <Info size={17} aria-hidden="true" /><span className="max-sm:hidden">{t.aboutShort}</span>
    </button>
    <div id={panelId} role="dialog" aria-label={t.about} hidden={!open} className="mentor-info-panel">
      <div className="mb-3 flex items-center justify-between gap-3"><h2 className="text-sm font-semibold">{t.about}</h2><button type="button" className="mentor-icon-button is-small" aria-label={t.close} onClick={() => { setOpen(false); button.current?.focus(); }}><X size={16} aria-hidden="true" /></button></div>
      <div className="space-y-3 text-[0.8125rem] leading-relaxed text-[var(--ts-muted)]">
        <AiDataNotice info={info} language={language} variant="plain" />
        <section><h3 className="mentor-info-heading">{t.voiceTitle}</h3><p>{t.privacy}</p></section>
        <section><h3 className="mentor-info-heading">{t.chatsTitle}</h3><p>{t.progressNote} {t.retry}</p>{extra && <p className="mt-2">{extra}</p>}</section>
      </div>
    </div>
  </div>;
}

const noStatus = () => Promise.resolve(undefined);

export function MentorChat({ id, language, readAloud, onReadAloudChange, autoSendVoice = false, notices = false }: {
  id: string; language: MentorLanguage; readAloud: boolean; onReadAloudChange: (value: boolean) => void; autoSendVoice?: boolean;
  /** Show the privacy and progress notes inline under the composer (kiosk). The dashboard shows them in MentorInfo. */
  notices?: boolean;
}) {
  const voice = voiceOf(language);
  const t = voiceText[voice];
  const load = useCallback(() => studentApi.messages(id), [id]);
  const query = useQuery(load);
  const status = useQuery(notices ? studentApi.mentorStatus : noStatus);
  const [content, setContent] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const output = useSpeechOutput();
  const log = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const spoken = useRef<string | null>(null);

  const send = useCallback(async (text: string) => {
    const value = text.trim();
    if (!value) return;
    setBusy(true); setError(undefined); output.cancel();
    try { await studentApi.send(id, value, language); setContent(''); query.reload(); }
    catch (e) { setError(e); query.reload(); }
    finally { setBusy(false); }
  }, [id, language, output, query]);
  const onFinal = useCallback((text: string) => {
    if (autoSendVoice) void send(text);
    else setContent(current => (current ? current + ' ' : '') + text);
  }, [autoSendVoice, send]);
  const input = useSpeechInput(voice, onFinal);
  const value = content + (input.interim ? (content ? ' ' : '') + input.interim : '');

  const messages = query.data;
  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight });
    const last = messages?.[messages.length - 1];
    if (!last || last.role !== 'assistant') return;
    if (spoken.current === null) { spoken.current = last.id; return; } // Do not read history aloud on open.
    if (readAloud && spoken.current !== last.id) output.speak(last.content, voice);
    spoken.current = last.id;
  }, [messages, readAloud, voice, output]);
  useEffect(() => { // Grow the composer with its text, up to a few lines.
    const el = box.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = Math.min(el.scrollHeight, 220) + 'px';
  }, [value]);

  return <div className="mentor-chat">
    {query.loading ? <div className="mentor-messages"><div className="mentor-thread"><Loading /></div></div> : query.error ? <div className="mentor-messages"><div className="mentor-thread"><Failure error={query.error} retry={query.reload} /></div></div> :
      <div ref={log} className="mentor-messages" role="log" aria-live="polite" aria-label="Message history">
        <div className="mentor-thread">
          {!messages?.length && <div className="mentor-welcome"><span className="mentor-mark" aria-hidden="true"><Sparkles size={22} /></span><p>{t.empty}</p></div>}
          {messages?.map(message => <article data-role={message.role} key={message.id} className="mentor-message">
            <span className="sr-only">{message.role === 'user' ? t.you : t.mentor}</span>
            {message.role === 'user' ? <p className="mentor-bubble whitespace-pre-wrap break-words">{message.content}</p> : <MentorText text={message.content} />}
            {message.citations.length > 0 && <div className="mentor-sources"><h3>{t.sources}</h3>{message.citations.map(source => <details key={source.id}><summary>{source.label ? `[${source.label}] ` : ''}{source.title} · Version {source.version}</summary><div className="mentor-source-body"><ExternalLink url={source.origin}>{source.origin}</ExternalLink><p className="mt-2 whitespace-pre-wrap">{source.text}</p></div></details>)}</div>}
            {message.role === 'assistant' && output.supported && <div className="mentor-message-actions"><button type="button" className="mentor-action" onClick={() => output.speaking ? output.cancel() : output.speak(message.content, voice)}>{output.speaking ? <VolumeX size={15} aria-hidden="true" /> : <Volume2 size={15} aria-hidden="true" />}{output.speaking ? t.stopAudio : t.listen}</button></div>}
          </article>)}
        </div>
      </div>}
    <div className="mentor-dock">
      <div className="mentor-thread">
        {!!error && <div className="mb-3"><Failure error={error} /></div>}
        {busy && <p role="status" className="mentor-typing"><span className="mentor-dots" aria-hidden="true"><i /><i /><i /></span>{t.preparing}</p>}
        {notices && <div className="mb-3"><AiDataNotice info={status.data?.data_processing} language={voice} /></div>}
        <form className="mentor-composer" onSubmit={event => { event.preventDefault(); void send(content); }}>
          <label className="sr-only" htmlFor="mentor-message">{t.message}</label>
          <div className="mentor-input-box">
            <textarea ref={box} id="mentor-message" className="mentor-textarea" value={value} maxLength={4000} rows={1} placeholder={t.placeholder} required disabled={busy} lang={language === 'hi' ? 'hi' : 'en'} onChange={e => setContent(e.target.value)} />
            <div className="mentor-input-actions">
              <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                {input.supported
                  ? <button type="button" className={`voice-button mentor-chip ${input.listening ? 'is-listening' : ''}`} aria-pressed={input.listening} disabled={busy} onClick={() => input.listening ? input.stop() : input.start()}>{input.listening ? <MicOff size={16} aria-hidden="true" /> : <Mic size={16} aria-hidden="true" />}{input.listening ? t.stop : t.speak}</button>
                  : <span className="mentor-chip is-static" title={t.noVoice}><MicOff size={16} aria-hidden="true" /><span className="sr-only">{t.noVoice}</span></span>}
                {output.supported && <label className="mentor-chip mentor-toggle" title={t.readAloud}><input type="checkbox" className="sr-only" checked={readAloud} onChange={e => { onReadAloudChange(e.target.checked); if (!e.target.checked) output.cancel(); }} />{readAloud ? <Volume2 size={16} aria-hidden="true" /> : <VolumeX size={16} aria-hidden="true" />}<span className="max-sm:sr-only">{t.readAloud}</span></label>}
                <p className={`mic-status ${input.listening ? 'is-on' : 'sr-only'}`} role="status" aria-live="polite"><span aria-hidden="true" className="mic-dot" />{input.listening ? t.listening : t.micOff}</p>
              </div>
              <button className="mentor-send" aria-label={busy ? t.sending : t.send} title={busy ? t.sending : t.send} disabled={busy || query.loading || !!query.error || !content.trim()}>{busy ? <Loader2 size={18} className="animate-spin" aria-hidden="true" /> : <ArrowUp size={18} strokeWidth={2.4} aria-hidden="true" />}</button>
            </div>
          </div>
          {!!input.error && <p role="alert" className="mt-2 text-sm text-red-700">{input.error}</p>}
          {notices && <div className="mt-3 space-y-2 text-xs text-gray-600">{!input.supported && <p>{t.noVoice}</p>}<p>{t.privacy} {t.retry}</p><p>{t.progressNote}</p></div>}
        </form>
      </div>
    </div>
  </div>;
}
