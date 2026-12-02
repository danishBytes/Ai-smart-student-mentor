"use client";
import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react';
import { CameraOff, Expand, GraduationCap, LogOut, Route, ShieldCheck, Sparkles, Headphones } from 'lucide-react';
import { apiRequest } from '@/lib/api';
import { getSession, logout, saveSession, type LoginResponse } from '@/lib/auth';
import { campusApi, institution, type AcademicSummary } from '@/lib/campus-api';
import { captureDeviceToken, sendHeartbeat } from '@/lib/kiosk-device';
import { errorMessage, studentApi } from '@/lib/student-api';
import type { Summary } from '@/lib/student-types';
import { languageName, type VoiceLanguage } from '@/lib/voice';
import { MentorChat } from '@/components/student/MentorChat';
import { ShareRoadmap } from '@/components/student/RoadmapTools';

const DEFAULT_IDLE_SECONDS = 90;
const WARNING_SECONDS = 20;
const T = {
  en: {
    welcome: 'Your AI study and career mentor', welcomeBody: 'Understand your academic progress, talk through your goals and leave with a practical plan on your phone.',
    start: 'Touch to start', language: 'Choose your language', privacyTitle: 'Before we begin',
    privacy: ['Trialshopy uses your account, your profile and, only if you allow it, your academic records (subjects, marks and attendance).', 'The camera is not used. Trialshopy does not record or store your voice: only the text you send is saved in your Mentor history. Voice input uses this browser’s speech-to-text, which may send your speech to the browser maker’s online service (for example Google or Microsoft) and may not work offline. You can always type instead.', 'To answer, the AI Mentor may send your question and a summary of your learning record (never your name or email) to an outside AI service. The Mentor screen names the service and explains what is sent.', 'Your session ends automatically after inactivity and the screen is cleared.', 'The AI Mentor supports, and does not replace, faculty mentors and counsellors. It makes no grading or placement decisions.'],
    agree: 'I understand and want to continue', decline: 'Cancel', signIn: 'Sign in with your student account', email: 'University email', password: 'Password', signingIn: 'Signing in…', signInButton: 'Sign in', studentsOnly: 'The kiosk is for student accounts only.', otherSignIn: 'University ID card / SSO sign-in needs institution integration and is not available yet.',
    summary: 'Academic summary', mentor: 'AI Mentor', roadmap: 'Roadmap & QR', end: 'End session', endTitle: 'End your session?', endBody: 'You will be signed out and the screen will be cleared for the next student.', endConfirm: 'Yes, end session', endCancel: 'Keep working', ended: 'Session ended. Thank you!',
    stillThere: 'Are you still there?', idleBody: (s: number) => `For your privacy this session ends in ${s} seconds.`, continue: 'Continue session',
    allowRecords: 'Allow my academic records', recordsHelp: 'Your academic records are not used yet. Allow them to see subject-wise analysis here.', noRecords: 'No academic records are available for your account yet.',
    needsAttention: 'Needs attention', strengths: 'Strengths', overall: 'Average across subjects', synthetic: 'Includes synthetic demonstration data.',
    noRoadmap: 'You do not have a roadmap yet.', generate: 'Create my roadmap', generating: 'Creating…', camera: 'Camera off — not used', review: 'Review on', fullscreen: 'Full screen', headset: 'Use the headset for private audio.', hello: 'Hello',
  },
  hi: {
    welcome: 'आपका AI पढ़ाई और करियर मेंटर', welcomeBody: 'अपनी शैक्षणिक प्रगति समझें, अपने लक्ष्यों पर बात करें और अपने फ़ोन पर एक व्यावहारिक योजना ले जाएँ।',
    start: 'शुरू करने के लिए छुएँ', language: 'अपनी भाषा चुनें', privacyTitle: 'शुरू करने से पहले',
    privacy: ['Trialshopy आपके खाते, प्रोफ़ाइल और — केवल आपकी अनुमति से — आपके शैक्षणिक रिकॉर्ड (विषय, अंक और उपस्थिति) का उपयोग करता है।', 'कैमरे का उपयोग नहीं होता। Trialshopy आपकी आवाज़ रिकॉर्ड या संग्रहीत नहीं करता: केवल आपका भेजा गया टेक्स्ट Mentor इतिहास में सहेजा जाता है। वॉइस इनपुट इस ब्राउज़र की speech-to-text सुविधा से चलता है, जो आपकी आवाज़ ब्राउज़र कंपनी (जैसे Google या Microsoft) की ऑनलाइन सेवा को भेज सकती है और बिना इंटरनेट के शायद काम न करे। आप हमेशा टाइप भी कर सकते हैं।', 'उत्तर देने के लिए AI मेंटर आपका प्रश्न और आपके learning रिकॉर्ड का सारांश (आपका नाम या ईमेल कभी नहीं) किसी बाहरी AI सेवा को भेज सकता है। Mentor स्क्रीन पर उस सेवा का नाम और भेजी जाने वाली जानकारी बताई जाती है।', 'निष्क्रिय रहने पर सत्र अपने आप समाप्त हो जाता है और स्क्रीन साफ़ हो जाती है।', 'AI मेंटर शिक्षकों और काउंसलरों की मदद करता है, उनकी जगह नहीं लेता। यह कोई ग्रेडिंग या प्लेसमेंट निर्णय नहीं लेता।'],
    agree: 'मैं समझता/समझती हूँ और आगे बढ़ना चाहता/चाहती हूँ', decline: 'रद्द करें', signIn: 'अपने छात्र खाते से साइन इन करें', email: 'विश्वविद्यालय ईमेल', password: 'पासवर्ड', signingIn: 'साइन इन हो रहा है…', signInButton: 'साइन इन करें', studentsOnly: 'कियोस्क केवल छात्र खातों के लिए है।', otherSignIn: 'विश्वविद्यालय ID कार्ड / SSO साइन-इन के लिए संस्थान के साथ एकीकरण आवश्यक है और अभी उपलब्ध नहीं है।',
    summary: 'शैक्षणिक सारांश', mentor: 'AI मेंटर', roadmap: 'रोडमैप और QR', end: 'सत्र समाप्त करें', endTitle: 'क्या सत्र समाप्त करें?', endBody: 'आप साइन आउट हो जाएँगे और अगले छात्र के लिए स्क्रीन साफ़ हो जाएगी।', endConfirm: 'हाँ, सत्र समाप्त करें', endCancel: 'जारी रखें', ended: 'सत्र समाप्त हुआ। धन्यवाद!',
    stillThere: 'क्या आप अभी भी यहाँ हैं?', idleBody: (s: number) => `आपकी गोपनीयता के लिए यह सत्र ${s} सेकंड में समाप्त होगा।`, continue: 'सत्र जारी रखें',
    allowRecords: 'मेरे शैक्षणिक रिकॉर्ड की अनुमति दें', recordsHelp: 'आपके शैक्षणिक रिकॉर्ड अभी उपयोग नहीं हो रहे हैं। विषयवार विश्लेषण देखने के लिए अनुमति दें।', noRecords: 'आपके खाते के लिए अभी कोई शैक्षणिक रिकॉर्ड उपलब्ध नहीं है।',
    needsAttention: 'ध्यान देने योग्य', strengths: 'मज़बूत विषय', overall: 'सभी विषयों का औसत', synthetic: 'इसमें कृत्रिम (डेमो) डेटा शामिल है।',
    noRoadmap: 'आपका अभी कोई रोडमैप नहीं है।', generate: 'मेरा रोडमैप बनाएँ', generating: 'बनाया जा रहा है…', camera: 'कैमरा बंद — उपयोग नहीं होता', review: 'समीक्षा तिथि', fullscreen: 'पूर्ण स्क्रीन', headset: 'निजी ऑडियो के लिए हेडसेट का उपयोग करें।', hello: 'नमस्ते',
  },
};
type Step = 'welcome' | 'consent' | 'signin' | 'session' | 'ended';
type Panel = 'summary' | 'mentor' | 'roadmap';

/** Keyboard support for kiosk dialogs: Tab stays inside the dialog; Escape runs onEscape. */
function dialogKeys(event: KeyboardEvent<HTMLDivElement>, onEscape: () => void) {
  if (event.key === 'Escape') { event.preventDefault(); onEscape(); return; }
  if (event.key !== 'Tab') return;
  const controls = [...event.currentTarget.querySelectorAll<HTMLElement>('button:not(:disabled)')];
  if (!controls.length) return;
  const first = controls[0], last = controls[controls.length - 1];
  if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
  else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
}
function AcademicPanel({ t }: { t: typeof T.en }) {
  const [data, setData] = useState<AcademicSummary>();
  const [roadmap, setRoadmap] = useState<Summary>();
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let current = true;
    Promise.all([campusApi.academic(), studentApi.summary()]).then(([a, s]) => { if (current) { setData(a); setRoadmap(s); } }, e => { if (current) setError(errorMessage(e)); });
    return () => { current = false; };
  }, [revision]);
  if (error) return <p role="alert" className="kiosk-alert">{error}</p>;
  if (!data) return <p role="status">…</p>;
  return <div className="space-y-5">
    {data.status === 'consent_required' ? <div className="kiosk-panel"><p>{t.recordsHelp}</p><button className="kiosk-button" onClick={async () => { try { await campusApi.setConsent('academic_records', true, 'kiosk'); setRevision(n => n + 1); } catch (e) { setError(errorMessage(e)); } }}>{t.allowRecords}</button></div>
      : data.status === 'no_records' ? <p className="kiosk-panel">{t.noRecords}</p>
      : <><div className="kiosk-stats"><div><span>{t.overall}</span><strong>{data.overall_percent === null ? '—' : `${data.overall_percent}%`}</strong></div><div><span>{t.needsAttention}</span><strong>{data.needs_attention.length}</strong><p>{data.needs_attention.join(', ')}</p></div><div><span>{t.strengths}</span><strong>{data.strengths.length}</strong><p>{data.strengths.join(', ')}</p></div></div>
        {data.provenance.some(p => p.source === 'synthetic_demo') && <p className="kiosk-note">{t.synthetic}</p>}
        <ul className="kiosk-subjects">{data.subjects.map(s => <li key={s.subject_id} className={`is-${s.status}`}><div><strong>{s.name}</strong><span>{s.percent === null ? '—' : `${s.percent}%`}</span></div>{s.percent !== null && <progress value={s.percent} max={100} aria-label={s.name} />}<p>{s.evidence[s.evidence.length > 1 ? 1 : 0]}</p></li>)}</ul></>}
    {roadmap?.active_roadmap && <p className="kiosk-note"><Route size={18} className="mr-2 inline" aria-hidden="true" />{roadmap.active_roadmap.title}: {roadmap.active_completed_milestones}/{roadmap.active_total_milestones}</p>}
  </div>;
}
function RoadmapPanel({ t }: { t: typeof T.en }) {
  const [summary, setSummary] = useState<Summary>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const load = useCallback(() => studentApi.summary().then(setSummary, e => setError(errorMessage(e))), []);
  useEffect(() => { void load(); }, [load]);
  if (error) return <p role="alert" className="kiosk-alert">{error}</p>;
  if (!summary) return <p role="status">…</p>;
  const roadmap = summary.active_roadmap;
  if (!roadmap) return <div className="kiosk-panel"><p>{t.noRoadmap}</p><button className="kiosk-button" disabled={busy} onClick={async () => { setBusy(true); try { await studentApi.generateRoadmap(); await load(); } catch (e) { setError(errorMessage(e)); } finally { setBusy(false); } }}>{busy ? t.generating : t.generate}</button></div>;
  return <div className="kiosk-roadmap"><div className="kiosk-panel"><h2 className="text-xl font-semibold">{roadmap.title}</h2><p className="text-sm">v{roadmap.version}{roadmap.review_on ? ` · ${t.review} ${roadmap.review_on}` : ''}</p><ol className="mt-3 space-y-2">{[...roadmap.milestones].sort((a, b) => a.position - b.position).slice(0, 6).map(m => <li key={m.id}><strong>{m.position}. {m.title}</strong><span className="block text-sm text-[var(--ink-600)]">{m.status.replaceAll('_', ' ')}{m.scheduled_start_week !== null ? ` · W${m.scheduled_start_week}–${m.scheduled_end_week}` : ''}</span></li>)}</ol></div><ShareRoadmap channel="kiosk" /></div>;
}

export default function Kiosk() {
  const [language, setLanguage] = useState<VoiceLanguage>('en');
  const [step, setStep] = useState<Step>('welcome');
  const [panel, setPanel] = useState<Panel>('summary');
  const [name, setName] = useState('');
  const [conversation, setConversation] = useState<string>();
  const [readAloud, setReadAloud] = useState(false);
  const [confirmEnd, setConfirmEnd] = useState(false);
  const [idleLeft, setIdleLeft] = useState<number | null>(null);
  const [form, setForm] = useState({ email: '', password: '' });
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const lastActivity = useRef(0);
  // Institution-configured inactivity limit (30-600 s); the default applies until it loads.
  const [idleSeconds, setIdleSeconds] = useState(DEFAULT_IDLE_SECONDS);
  const t = T[language];

  const endSession = useCallback(async (showThanks = true) => {
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    setBusy(true);
    try { await logout(); } finally {
      try { window.sessionStorage.clear(); } catch { /* storage may be disabled */ }
      setConversation(undefined); setName(''); setForm({ email: '', password: '' }); setPanel('summary');
      setConfirmEnd(false); setIdleLeft(null); setReadAloud(false); setMessage(''); setBusy(false);
      setStep(showThanks ? 'ended' : 'welcome'); window.scrollTo(0, 0);
    }
  }, []);

  // Never resume a previous person's session on this screen.
  useEffect(() => { if (getSession()) void logout(); }, []);
  useEffect(() => {
    let current = true;
    institution().then(i => { if (current && i.kiosk_idle_seconds >= 30 && i.kiosk_idle_seconds <= 600) setIdleSeconds(i.kiosk_idle_seconds); }, () => { /* keep the default */ });
    return () => { current = false; };
  }, []);
  // Operational heartbeat for registered kiosks only (no student data is sent).
  const heartbeatState = useRef({ sessionActive: false, language: 'en' as VoiceLanguage });
  useEffect(() => { heartbeatState.current = { sessionActive: step !== 'welcome' && step !== 'ended', language }; }, [step, language]);
  useEffect(() => {
    const token = captureDeviceToken();
    if (!token) return;
    const startedAt = Date.now();
    const beat = () => void sendHeartbeat(token, heartbeatState.current, startedAt);
    beat();
    const timer = setInterval(beat, 60000);
    return () => clearInterval(timer);
  }, []);
  useEffect(() => {
    if (step !== 'ended') return;
    const timer = setTimeout(() => { setStep('welcome'); setLanguage('en'); }, 6000);
    return () => clearTimeout(timer);
  }, [step]);
  useEffect(() => {
    if (step === 'welcome' || step === 'ended') return;
    lastActivity.current = Date.now();
    const touch = () => { lastActivity.current = Date.now(); };
    const events = ['pointerdown', 'keydown', 'touchstart', 'wheel'] as const;
    events.forEach(e => window.addEventListener(e, touch, { passive: true }));
    const timer = setInterval(() => {
      const idle = (Date.now() - lastActivity.current) / 1000;
      if (idle >= idleSeconds + WARNING_SECONDS) void endSession(false);
      else setIdleLeft(idle >= idleSeconds ? Math.ceil(idleSeconds + WARNING_SECONDS - idle) : null);
    }, 1000);
    return () => { clearInterval(timer); events.forEach(e => window.removeEventListener(e, touch)); };
  }, [step, endSession, idleSeconds]);

  async function signIn(event: FormEvent) {
    event.preventDefault(); setBusy(true); setMessage('');
    try {
      const data = await apiRequest<LoginResponse>('/api/v1/auth/login', { method: 'POST', body: JSON.stringify({ email: form.email.trim().toLowerCase(), password: form.password }) });
      if (data.user.role && data.user.role !== 'student') {
        saveSession(data, false); await logout(); setMessage(t.studentsOnly); return;
      }
      saveSession(data, false); // Tab-scoped storage only; never "remember me" on a shared screen.
      setForm({ email: '', password: '' });
      await campusApi.setConsent('kiosk_session', true, 'kiosk');
      setName(data.user.full_name.split(' ')[0]);
      setStep('session');
    } catch (error) { setMessage(errorMessage(error)); } finally { setBusy(false); }
  }
  async function openMentor() {
    setPanel('mentor');
    if (conversation) return;
    try { setConversation((await studentApi.newConversation(`Kiosk session ${new Date().toLocaleDateString()}`)).id); }
    catch (e) { setMessage(errorMessage(e)); }
  }

  return <div className="kiosk" lang={language === 'hi' ? 'hi' : 'en'}>
    <header className="kiosk-header"><div className="flex items-center gap-3"><span className="brand-mark"><Sparkles size={22} /></span><strong className="text-xl">Trialshopy</strong></div>
      <div className="flex flex-wrap items-center gap-3 text-sm"><span className="kiosk-indicator"><CameraOff size={18} aria-hidden="true" />{t.camera}</span><button className="kiosk-ghost" onClick={() => document.documentElement.requestFullscreen?.().catch(() => undefined)}><Expand size={18} aria-hidden="true" />{t.fullscreen}</button>{step === 'session' && <button className="kiosk-ghost is-end" onClick={() => setConfirmEnd(true)}><LogOut size={18} aria-hidden="true" />{t.end}</button>}</div></header>

    {step === 'welcome' && <main className="kiosk-center"><Sparkles size={56} className="text-purple-700" aria-hidden="true" /><h1>{t.welcome}</h1><p className="kiosk-lead">{t.welcomeBody}</p>
      <fieldset className="kiosk-languages"><legend>{t.language}</legend>{(Object.keys(languageName) as VoiceLanguage[]).map(code => <button key={code} aria-pressed={language === code} onClick={() => setLanguage(code)}>{languageName[code]}</button>)}</fieldset>
      <button className="kiosk-button is-large" onClick={() => setStep('consent')}>{t.start}</button></main>}

    {step === 'consent' && <main className="kiosk-center"><ShieldCheck size={48} className="text-emerald-700" aria-hidden="true" /><h1>{t.privacyTitle}</h1><ul className="kiosk-privacy">{t.privacy.map(p => <li key={p}>{p}</li>)}</ul><div className="flex flex-wrap justify-center gap-4"><button className="kiosk-button" onClick={() => setStep('signin')}>{t.agree}</button><button className="kiosk-ghost is-large" onClick={() => setStep('welcome')}>{t.decline}</button></div></main>}

    {step === 'signin' && <main className="kiosk-center"><h1>{t.signIn}</h1><form className="kiosk-form" onSubmit={signIn} autoComplete="off"><label htmlFor="kiosk-email">{t.email}</label><input id="kiosk-email" type="email" required autoComplete="off" value={form.email} onChange={e => setForm(f => ({ ...f, email: e.target.value }))} disabled={busy} /><label htmlFor="kiosk-password">{t.password}</label><input id="kiosk-password" type="password" required autoComplete="off" value={form.password} onChange={e => setForm(f => ({ ...f, password: e.target.value }))} disabled={busy} />{message && <p role="alert" className="kiosk-alert">{message}</p>}<div className="flex flex-wrap gap-4"><button className="kiosk-button" disabled={busy}>{busy ? t.signingIn : t.signInButton}</button><button type="button" className="kiosk-ghost is-large" onClick={() => void endSession(false)}>{t.decline}</button></div><p className="text-sm text-[var(--ink-600)]">{t.otherSignIn}</p></form></main>}

    {step === 'session' && <main className="kiosk-session"><h1 className="text-3xl font-semibold">{t.hello}, {name}</h1>
      <nav className="kiosk-tabs" aria-label="Kiosk sections">{([['summary', t.summary, GraduationCap], ['mentor', t.mentor, Sparkles], ['roadmap', t.roadmap, Route]] as const).map(([key, text, Icon]) => <button key={key} aria-pressed={panel === key} onClick={() => key === 'mentor' ? void openMentor() : setPanel(key)}><Icon size={22} aria-hidden="true" />{text}</button>)}</nav>
      {message && <p role="alert" className="kiosk-alert">{message}</p>}
      {panel === 'summary' && <AcademicPanel t={t} />}
      {panel === 'mentor' && <div className="kiosk-panel"><p className="mb-3 flex items-center gap-2 text-sm text-[var(--ink-600)]"><Headphones size={18} aria-hidden="true" />{t.headset}</p>{conversation ? <MentorChat id={conversation} language={language} readAloud={readAloud} onReadAloudChange={setReadAloud} notices /> : <p role="status">…</p>}</div>}
      {panel === 'roadmap' && <RoadmapPanel t={t} />}
    </main>}

    {step === 'ended' && <main className="kiosk-center"><ShieldCheck size={56} className="text-emerald-700" aria-hidden="true" /><h1>{t.ended}</h1></main>}

    {confirmEnd && <div className="kiosk-modal" role="dialog" aria-modal="true" aria-labelledby="end-title" onKeyDown={event => dialogKeys(event, () => setConfirmEnd(false))}><div><h2 id="end-title">{t.endTitle}</h2><p>{t.endBody}</p><div className="flex flex-wrap gap-4"><button className="kiosk-button" disabled={busy} autoFocus onClick={() => void endSession(true)}>{t.endConfirm}</button><button className="kiosk-ghost is-large" onClick={() => setConfirmEnd(false)}>{t.endCancel}</button></div></div></div>}
    {idleLeft !== null && <div className="kiosk-modal" role="alertdialog" aria-modal="true" aria-labelledby="idle-title" onKeyDown={event => dialogKeys(event, () => { lastActivity.current = Date.now(); setIdleLeft(null); })}><div><h2 id="idle-title">{t.stillThere}</h2><p aria-live="assertive">{t.idleBody(idleLeft)}</p><div className="flex flex-wrap gap-4"><button className="kiosk-button" autoFocus onClick={() => { lastActivity.current = Date.now(); setIdleLeft(null); }}>{t.continue}</button><button className="kiosk-ghost is-large" onClick={() => void endSession(true)}>{t.end}</button></div></div></div>}
  </div>;
}
