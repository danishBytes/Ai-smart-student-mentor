"use client";
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useRouter } from 'next/navigation';
import { StudentGate } from '@/components/student/access';
import { Card, Heading, buttonClass, inputClass } from '@/components/student/ui';
import { getSession, logout } from '@/lib/auth';
import { errorMessage } from '@/lib/student-api';
import type { Profile } from '@/lib/student-types';
import { LearnerOnboarding } from '@/components/student/LearnerOnboarding';
import { fields, persistOnboarding, profileValues, resumeStep, validateOnboarding, type FieldErrors } from '@/lib/onboarding';

const steps = ['Education', 'Experience', 'Career goals', 'Learning preferences'];
export function OnboardingForm({ profile, sessionId }: { profile: Profile | null; sessionId: string }) {
  const router = useRouter();
  const [values, setValues] = useState(() => profileValues(profile));
  const [step, setStep] = useState<number>(() => resumeStep(profileValues(profile)));
  const [errors, setErrors] = useState<FieldErrors>({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [failure, setFailure] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);
  const pending = useRef(false);
  useEffect(() => { heading.current?.focus(); }, [step]);
  async function save(action: 'draft' | 'next' | 'complete') {
    if (pending.current) return;
    const found = validateOnboarding(values, action === 'complete' ? 'all' : action === 'next' ? step : undefined);
    setErrors(found); setFailure(''); setMessage('');
    if (Object.keys(found).length) {
      const first = fields.find(field => found[field.name])!;
      setStep(first.step);
      setFailure('Please correct the highlighted fields.');
      return;
    }
    pending.current = true; setBusy(true);
    try {
      if (getSession()?.id !== sessionId) { router.replace('/login'); return; }
      await persistOnboarding(values, action === 'complete', () => getSession()?.id === sessionId);
      if (getSession()?.id !== sessionId) return;
      if (action === 'complete') router.replace('/dashboard');
      else { setMessage('Draft saved. You can return to finish anytime.'); if (action === 'next') setStep(s => s + 1); }
    } catch (error) { setFailure(errorMessage(error)); }
    finally { pending.current = false; setBusy(false); }
  }
  function submit(event: FormEvent) { event.preventDefault(); void save(step === 3 ? 'complete' : 'next'); }
  return <>
    <div className="mb-6 flex items-start justify-between gap-4"><div><Heading>Let’s build your learning profile</Heading><p className="text-sm text-gray-600">Tell us where you are and where you want to go. Required fields are marked *.</p></div><button className="shrink-0 text-sm underline" disabled={busy} onClick={async () => { await logout(); router.replace('/'); }}>Log out</button></div>
    <ol aria-label="Onboarding progress" className="mb-6 grid grid-cols-2 gap-2 sm:grid-cols-4">{steps.map((name, i) => <li key={name} aria-current={step === i ? 'step' : undefined} className={`rounded-xl p-3 text-sm ${step === i ? 'bg-purple-700 text-white' : 'bg-purple-100 text-purple-900'}`}>{i + 1}. {name}</li>)}</ol>
    <Card title={`Step ${step + 1} of 4`}><h2 ref={heading} tabIndex={-1} className="text-2xl font-bold outline-none">{steps[step]}</h2>
      <form onSubmit={submit} noValidate className="space-y-5">
        <fieldset disabled={busy} className="grid gap-5 sm:grid-cols-2">
          <legend className="sr-only">{steps[step]}</legend>
          {fields.filter(field => field.step === step).map(field => {
            const props = { id: field.name, name: field.name, value: values[field.name], onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => { setValues(v => ({ ...v, [field.name]: e.target.value })); setMessage(''); }, required: 'required' in field, 'aria-invalid': !!errors[field.name], 'aria-describedby': `${field.name}-help`, className: inputClass, ...('max' in field ? { maxLength: field.max } : {}) };
            return <div key={field.name} className={'multiline' in field ? 'sm:col-span-2' : ''}><label htmlFor={field.name} className="mb-2 block text-sm font-semibold">{field.label}{'required' in field ? ' *' : ' (optional)'}</label>{'multiline' in field ? <textarea {...props} rows={4} /> : <input {...props} type={field.name === 'weekly_learning_hours' ? 'number' : 'text'} {...(field.name === 'weekly_learning_hours' ? { min: 1, max: 168, step: 1 } : {})} />}<p id={`${field.name}-help`} className={`mt-1 text-sm ${errors[field.name] ? 'text-red-700' : 'text-gray-600'}`}>{errors[field.name] || ('hint' in field ? field.hint : field.name === 'weekly_learning_hours' ? 'Choose 1–168 hours per week.' : '')}</p></div>;
          })}
        </fieldset>
        {failure && <p role="alert" className="rounded-xl bg-red-50 p-3 text-red-800">{failure} Your entered values are still here; try again.</p>}
        <p role="status" className="text-sm text-purple-800">{busy ? 'Saving your profile…' : message}</p>
        <div className="flex flex-wrap justify-between gap-3"><button type="button" className={buttonClass} disabled={busy || step === 0} onClick={() => { setStep(s => s - 1); setFailure(''); }}>Back</button><div className="flex flex-wrap gap-3"><button type="button" className={buttonClass} disabled={busy} onClick={() => void save('draft')}>Save draft</button><button type="submit" className={buttonClass} disabled={busy}>{step === 3 ? 'Complete profile' : 'Save and continue'}</button></div></div>
        <p className="text-xs text-gray-600">Save your draft before leaving this page. Back keeps your current entries.</p>
      </form>
    </Card>
  </>;
}
/** Profiles started before learner categories existed keep their saved draft and original rules;
 * everyone else chooses college, school or independent learning first. */
export function usesLegacyOnboarding(profile: Profile | null) {
  return !!profile && !profile.learner_type && profile.onboarding_status === 'in_progress';
}
export default function OnboardingPage() {
  return <main className="student-onboarding"><div className="mx-auto max-w-4xl"><StudentGate destination="/onboarding">{(profile, sessionId) => usesLegacyOnboarding(profile)
    ? <OnboardingForm key={sessionId} profile={profile} sessionId={sessionId} />
    : <LearnerOnboarding key={sessionId} profile={profile} sessionId={sessionId} />}</StudentGate></div></main>;
}
