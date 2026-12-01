'use client';
import { useEffect, useState, type FormEvent } from 'react';
import { CheckCircle2, Send } from 'lucide-react';
import { watchSession } from '@/lib/auth';
import { publicApi } from '@/lib/learner-api';
import { ApiError } from '@/lib/http';

const TOPICS = [
  { value: 'general', label: 'General question' }, { value: 'learner_support', label: 'Help with my learning account' },
  { value: 'institution', label: 'Bringing Trialshopy to my institution' }, { value: 'privacy', label: 'Privacy or my data' },
  { value: 'technical', label: 'Something is not working' },
];
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
type Values = { name: string; email: string; topic: string; subject: string; message: string; website: string };
type Errors = Partial<Record<keyof Values, string>>;

export function validateContact(values: Values): Errors {
  const errors: Errors = {};
  if (values.name.trim().length < 2) errors.name = 'Enter your name.';
  if (!EMAIL.test(values.email.trim())) errors.email = 'Enter a valid email address so we can reply.';
  if (values.subject.trim().length < 3) errors.subject = 'Add a short subject (at least 3 characters).';
  if (values.message.trim().length < 10) errors.message = 'Tell us a little more (at least 10 characters).';
  return errors;
}

export default function ContactForm() {
  const [values, setValues] = useState<Values>({ name: '', email: '', topic: 'general', subject: '', message: '', website: '' });
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState('');
  const [failure, setFailure] = useState('');
  // Signed-in learners get their details pre-filled; they can still change them.
  useEffect(() => watchSession(session => {
    const user = session?.user;
    if (user) setValues(v => ({ ...v, name: v.name || user.full_name, email: v.email || (user.email ?? '') }));
  }), []);
  const field = (name: keyof Values) => ({
    id: 'contact-' + name, name, value: values[name], disabled: busy, 'aria-invalid': !!errors[name], 'aria-describedby': errors[name] ? `contact-${name}-error` : undefined,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => { setValues(v => ({ ...v, [name]: e.target.value })); setErrors(x => ({ ...x, [name]: undefined })); },
  });
  const error = (name: keyof Values) => errors[name] && <p id={`contact-${name}-error`} className="mt-1 text-sm text-[var(--ts-danger)]">{errors[name]}</p>;
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    const found = validateContact(values);
    setErrors(found); setFailure('');
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      const result = await publicApi.contact({ ...values, name: values.name.trim(), email: values.email.trim(), subject: values.subject.trim(), message: values.message.trim() });
      setSent(result.message);
    } catch (err) {
      setFailure(err instanceof ApiError && err.status === 429 ? 'You have sent several messages recently. Please wait an hour and try again.'
        : err instanceof Error ? err.message : 'Your message could not be sent. Please try again.');
    } finally { setBusy(false); }
  }
  if (sent) return <div className="contact-card" role="status"><CheckCircle2 size={32} className="text-[var(--ts-success)]" aria-hidden="true" /><h2 className="mt-4 text-2xl font-semibold tracking-tight">Message received</h2><p className="mt-2 text-[var(--ts-muted)]">{sent}</p>
    <button className="button-quiet mt-6" onClick={() => { setSent(''); setValues(v => ({ ...v, subject: '', message: '' })); }}>Send another message</button></div>;
  return <form className="contact-card space-y-5" onSubmit={submit} noValidate>
    <div><h2 className="text-2xl font-semibold tracking-tight">Send us a message</h2><p className="mt-1 text-sm text-[var(--ts-muted)]">No account needed. We reply by email, usually within two working days.</p></div>
    <div className="grid gap-5 sm:grid-cols-2">
      <div><label className="form-label" htmlFor="contact-name">Your name</label><input className="student-input" autoComplete="name" maxLength={100} {...field('name')} />{error('name')}</div>
      <div><label className="form-label" htmlFor="contact-email">Email</label><input className="student-input" type="email" autoComplete="email" maxLength={255} {...field('email')} />{error('email')}</div>
    </div>
    <div><label className="form-label" htmlFor="contact-topic">What is it about?</label><select className="student-input" {...field('topic')}>{TOPICS.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}</select></div>
    <div><label className="form-label" htmlFor="contact-subject">Subject</label><input className="student-input" maxLength={150} {...field('subject')} />{error('subject')}</div>
    <div><label className="form-label" htmlFor="contact-message">Message</label><textarea className="student-input" rows={6} maxLength={5000} {...field('message')} />{error('message')}<p className="mt-1 text-right text-xs text-[var(--ts-subtle)]">{values.message.length}/5000</p></div>
    {/* Honeypot: hidden from people and assistive technology. */}
    <div aria-hidden="true" style={{ position: 'absolute', left: '-10000px', width: 1, height: 1, overflow: 'hidden' }}><label htmlFor="contact-website">Website</label><input tabIndex={-1} autoComplete="off" {...field('website')} /></div>
    {failure && <p role="alert" className="rounded-lg bg-[var(--ts-danger-soft)] p-3 text-sm text-[var(--ts-danger)]">{failure} Your message is still here.</p>}
    <button className="button-primary w-full sm:w-auto" disabled={busy}><Send size={16} aria-hidden="true" />{busy ? 'Sending…' : 'Send message'}</button>
    <p className="text-xs text-[var(--ts-subtle)]">We use your details only to answer this message. See the privacy notice.</p>
  </form>;
}
