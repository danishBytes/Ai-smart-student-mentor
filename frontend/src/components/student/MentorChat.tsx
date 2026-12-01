"use client";
import { useCallback, useEffect, useRef, useState } from 'react';
import { Mic, MicOff, Volume2, VolumeX } from 'lucide-react';
import { studentApi } from '@/lib/student-api';
import { useSpeechInput, useSpeechOutput, type MentorLanguage, voiceOf } from '@/lib/voice';
import { Empty, Failure, Loading, ExternalLink, buttonClass, inputClass, useQuery } from './ui';
import { MentorText } from './MentorText';
import { AiDataNotice } from './AiDataNotice';

export const voiceText = {
  en: { message: 'Message your mentor', placeholder: 'What should I focus on learning next?', send: 'Send message', sending: 'Sending…', speak: 'Speak', stop: 'Stop listening', listening: 'Microphone on — listening', micOff: 'Microphone off', readAloud: 'Read answers aloud', listen: 'Listen', stopAudio: 'Stop audio', preparing: 'Your mentor is preparing a response…', empty: 'Ask your mentor a question to begin.', you: 'You', mentor: 'AI Mentor', sources: 'Sources', retry: 'If a request fails, check the refreshed history before sending again.', privacy: 'Voice input uses your browser’s speech-to-text. Browsers such as Chrome and Edge send your speech to the browser maker’s online service (for example Google or Microsoft), so voice input may not work offline. Trialshopy never receives or stores audio, only the text you send. Read-aloud uses your browser’s voices, and some of them are online services too. To keep your voice private, type instead.', noVoice: 'Voice input is not available in this browser — please type.', progressNote: 'Your chats are saved so you can continue later. Chat practice is advice only: it is not graded and does not count as course completion or measured skill. Assessments and reviewed evidence measure skills.' },
  hi: { message: 'अपने मेंटर को संदेश लिखें', placeholder: 'मुझे आगे क्या सीखना चाहिए?', send: 'संदेश भेजें', sending: 'भेजा जा रहा है…', speak: 'बोलें', stop: 'सुनना बंद करें', listening: 'माइक्रोफ़ोन चालू — सुन रहा है', micOff: 'माइक्रोफ़ोन बंद', readAloud: 'उत्तर पढ़कर सुनाएँ', listen: 'सुनें', stopAudio: 'आवाज़ बंद करें', preparing: 'आपका मेंटर उत्तर तैयार कर रहा है…', empty: 'शुरू करने के लिए अपने मेंटर से एक प्रश्न पूछें।', you: 'आप', mentor: 'AI मेंटर', sources: 'स्रोत', retry: 'अगर अनुरोध विफल हो, तो दोबारा भेजने से पहले इतिहास देखें।', privacy: 'वॉइस इनपुट आपके ब्राउज़र की speech-to-text सुविधा से चलता है। Chrome और Edge जैसे ब्राउज़र आपकी आवाज़ ब्राउज़र कंपनी (जैसे Google या Microsoft) की ऑनलाइन सेवा को भेजते हैं, इसलिए बिना इंटरनेट के वॉइस इनपुट शायद काम न करे। Trialshopy कोई ऑडियो प्राप्त या संग्रहीत नहीं करता, केवल आपका भेजा गया टेक्स्ट। उत्तर पढ़कर सुनाने के लिए ब्राउज़र की आवाज़ें इस्तेमाल होती हैं, और इनमें से कुछ भी ऑनलाइन सेवाएँ हैं। अपनी आवाज़ निजी रखने के लिए टाइप करें।', noVoice: 'इस ब्राउज़र में वॉइस इनपुट उपलब्ध नहीं है — कृपया टाइप करें।', progressNote: 'आपकी बातचीत सहेजी जाती है ताकि आप बाद में जारी रख सकें। चैट में किया गया अभ्यास केवल सलाह है: इसे grade नहीं किया जाता और यह course पूरा होने या मापी गई skill में नहीं गिना जाता। Skills assessments और जाँचे गए प्रमाण से मापी जाती हैं।' },
};

export function MentorChat({ id, language, readAloud, onReadAloudChange, autoSendVoice = false }: {
  id: string; language: MentorLanguage; readAloud: boolean; onReadAloudChange: (value: boolean) => void; autoSendVoice?: boolean;
}) {
  const voice = voiceOf(language);
  const t = voiceText[voice];
  const load = useCallback(() => studentApi.messages(id), [id]);
  const query = useQuery(load);
  const status = useQuery(studentApi.mentorStatus);
  const [content, setContent] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const output = useSpeechOutput();
  const log = useRef<HTMLDivElement>(null);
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

  const messages = query.data;
  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight });
    const last = messages?.[messages.length - 1];
    if (!last || last.role !== 'assistant') return;
    if (spoken.current === null) { spoken.current = last.id; return; } // Do not read history aloud on open.
    if (readAloud && spoken.current !== last.id) output.speak(last.content, voice);
    spoken.current = last.id;
  }, [messages, readAloud, voice, output]);

  return <div className="space-y-4">
    {query.loading ? <Loading /> : query.error ? <Failure error={query.error} retry={query.reload} /> :
      <div ref={log} className="mentor-messages max-h-[60vh] space-y-4 overflow-y-auto" role="log" aria-live="polite" aria-label="Message history">
        {!messages?.length && <Empty>{t.empty}</Empty>}
        {messages?.map(message => <article data-role={message.role} key={message.id} className={`space-y-3 rounded-xl p-4 ${message.role === 'user' ? 'bg-purple-100' : 'border border-purple-100 bg-white'}`}>
          <div className="flex items-center justify-between gap-2"><p className="text-sm font-bold">{message.role === 'user' ? t.you : t.mentor}</p>{message.role === 'assistant' && output.supported && <button type="button" className="inline-flex items-center gap-1 text-xs font-semibold text-purple-800 underline" onClick={() => output.speaking ? output.cancel() : output.speak(message.content, voice)}>{output.speaking ? <VolumeX size={14} aria-hidden="true" /> : <Volume2 size={14} aria-hidden="true" />}{output.speaking ? t.stopAudio : t.listen}</button>}</div>
          {message.role === 'user' ? <p className="whitespace-pre-wrap break-words">{message.content}</p> : <MentorText text={message.content} />}
          {message.citations.length > 0 && <div className="space-y-2"><h3 className="text-sm font-bold">{t.sources}</h3>{message.citations.map(source => <details key={source.id} className="text-sm"><summary className="cursor-pointer">{source.label ? `[${source.label}] ` : ''}{source.title} · Version {source.version}</summary><ExternalLink url={source.origin}>{source.origin}</ExternalLink><p className="mt-2 whitespace-pre-wrap">{source.text}</p></details>)}</div>}
        </article>)}
      </div>}
    {!!error && <Failure error={error} />}
    {busy && <p role="status">{t.preparing}</p>}
    <AiDataNotice info={status.data?.data_processing} language={voice} />
    <form className="mentor-composer space-y-3" onSubmit={event => { event.preventDefault(); void send(content); }}>
      <label className="block text-sm font-semibold" htmlFor="mentor-message">{t.message}</label>
      <textarea id="mentor-message" className={inputClass} value={content + (input.interim ? (content ? ' ' : '') + input.interim : '')} maxLength={4000} rows={3} placeholder={t.placeholder} required disabled={busy} lang={language === 'hi' ? 'hi' : 'en'} onChange={e => setContent(e.target.value)} />
      <div className="flex flex-wrap items-center gap-3">
        <button className={buttonClass} disabled={busy || query.loading || !!query.error || !content.trim()}>{busy ? t.sending : t.send}</button>
        {input.supported ? <button type="button" className={`voice-button ${input.listening ? 'is-listening' : ''}`} aria-pressed={input.listening} disabled={busy} onClick={() => input.listening ? input.stop() : input.start()}>{input.listening ? <MicOff size={18} aria-hidden="true" /> : <Mic size={18} aria-hidden="true" />}{input.listening ? t.stop : t.speak}</button> : <span className="text-xs text-slate-600">{t.noVoice}</span>}
        {output.supported && <label className="inline-flex items-center gap-2 text-sm"><input type="checkbox" checked={readAloud} onChange={e => { onReadAloudChange(e.target.checked); if (!e.target.checked) output.cancel(); }} />{t.readAloud}</label>}
      </div>
      <p className={`mic-status ${input.listening ? 'is-on' : ''}`} role="status" aria-live="polite"><span aria-hidden="true" className="mic-dot" />{input.listening ? t.listening : t.micOff}</p>
      {!!input.error && <p role="alert" className="text-sm text-red-700">{input.error}</p>}
      <p className="text-xs text-gray-600">{t.privacy} {t.retry}</p>
      <p className="text-xs text-gray-600">{t.progressNote}</p>
    </form>
  </div>;
}
