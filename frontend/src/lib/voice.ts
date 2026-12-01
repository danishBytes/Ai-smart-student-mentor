"use client";
/**
 * Voice input/output with the browser Web Speech API.
 * - Trialshopy never receives or stores audio: only the final text the student sends.
 * - Speech recognition runs in the browser's speech service. In Chrome/Edge, audio is processed
 *   by the browser vendor's cloud service, so recognition may fail offline ("network" error);
 *   speechSynthesis may also pick an online vendor voice. The UI discloses both (MentorChat
 *   `privacy`, kiosk consent screen); see SECURITY_AND_PRIVACY.md section 7.
 */
import { useCallback, useEffect, useRef, useState } from 'react';

export type VoiceLanguage = 'en' | 'hi';
export const speechLocale: Record<VoiceLanguage, string> = { en: 'en-IN', hi: 'hi-IN' };
export const languageName: Record<VoiceLanguage, string> = { en: 'English', hi: 'हिन्दी (Hindi)' };

interface RecognitionResult { readonly isFinal: boolean; readonly 0: { transcript: string } }
interface RecognitionEvent { readonly resultIndex: number; readonly results: ArrayLike<RecognitionResult> }
interface Recognition {
  lang: string; continuous: boolean; interimResults: boolean; maxAlternatives: number;
  onresult: ((event: RecognitionEvent) => void) | null; onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null; start(): void; stop(): void; abort(): void;
}
type RecognitionConstructor = new () => Recognition;

function recognitionClass(): RecognitionConstructor | undefined {
  if (typeof window === 'undefined') return undefined;
  const w = window as unknown as { SpeechRecognition?: RecognitionConstructor; webkitSpeechRecognition?: RecognitionConstructor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
}
const errors: Record<string, string> = {
  'not-allowed': 'Microphone permission was denied. Allow the microphone in your browser settings, or type instead.',
  'service-not-allowed': 'Speech recognition is blocked in this browser. Please type your question.',
  'no-speech': 'No speech was detected. Try again closer to the microphone, or type instead.',
  'audio-capture': 'No microphone was found. Please type your question.',
  network: 'The browser’s online speech service could not be reached. Voice input may not work offline. Please type your question.',
  'language-not-supported': 'This language is not supported for voice input in this browser.',
};

export function useSpeechInput(language: VoiceLanguage, onFinal: (text: string) => void) {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState('');
  const [error, setError] = useState('');
  const recognition = useRef<Recognition | null>(null);
  const final = useRef(onFinal);
  useEffect(() => { final.current = onFinal; }, [onFinal]);
  useEffect(() => {
    const timer = setTimeout(() => setSupported(!!recognitionClass()), 0);
    return () => { clearTimeout(timer); recognition.current?.abort(); };
  }, []);
  const stop = useCallback(() => { recognition.current?.stop(); }, []);
  const start = useCallback(() => {
    const Klass = recognitionClass();
    if (!Klass) { setError('Voice input is not available in this browser. Please type your question.'); return; }
    recognition.current?.abort();
    const r = new Klass();
    r.lang = speechLocale[language]; r.continuous = false; r.interimResults = true; r.maxAlternatives = 1;
    r.onresult = event => {
      let partial = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        if (result.isFinal) final.current(result[0].transcript.trim());
        else partial += result[0].transcript;
      }
      setInterim(partial);
    };
    r.onerror = event => { if (event.error !== 'aborted') setError(errors[event.error] ?? 'Voice input stopped. Please try again or type instead.'); };
    r.onend = () => { setListening(false); setInterim(''); recognition.current = null; };
    recognition.current = r;
    setError(''); setInterim('');
    try { r.start(); setListening(true); } catch { setError('Voice input could not start. Please try again.'); }
  }, [language]);
  return { supported, listening, interim, error, start, stop };
}

/** Remove Markdown, citation labels and URLs so speech sounds natural. */
export function speakableText(text: string) {
  return text.replace(/```[\s\S]*?```/g, ' (code example shown on screen) ').replace(/\[S\d+\]/g, '')
    .replace(/https?:\/\/\S+/g, 'the link on screen').replace(/[`*_#>]/g, '').replace(/\s+/g, ' ').trim();
}

export function useSpeechOutput() {
  const [supported, setSupported] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSupported(typeof window !== 'undefined' && 'speechSynthesis' in window), 0);
    return () => { clearTimeout(timer); if (typeof window !== 'undefined' && 'speechSynthesis' in window) window.speechSynthesis.cancel(); };
  }, []);
  const cancel = useCallback(() => { if ('speechSynthesis' in window) window.speechSynthesis.cancel(); setSpeaking(false); }, []);
  const speak = useCallback((text: string, language: VoiceLanguage) => {
    if (!('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(speakableText(text).slice(0, 3000));
    utterance.lang = speechLocale[language];
    const voice = window.speechSynthesis.getVoices().find(v => v.lang === speechLocale[language]) ??
      window.speechSynthesis.getVoices().find(v => v.lang.startsWith(language));
    if (voice) utterance.voice = voice;
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utterance);
  }, []);
  return { supported, speaking, speak, cancel };
}

/** Reply languages for the AI Mentor. Hinglish is written in Latin letters, so speech uses the English (India) voice. */
export type MentorLanguage = VoiceLanguage | 'hinglish';
export const mentorLanguageName: Record<MentorLanguage, string> = { ...languageName, hinglish: 'Hinglish (Hindi in English letters)' };
export const voiceOf = (language: MentorLanguage): VoiceLanguage => language === 'hi' ? 'hi' : 'en';
