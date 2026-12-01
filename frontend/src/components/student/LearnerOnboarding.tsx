"use client";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { useRouter } from 'next/navigation';
import { BookOpenCheck, Check, GraduationCap, Info, Plus, School, Sparkles, X } from 'lucide-react';
import { Card, Heading, buttonClass, inputClass, secondaryButtonClass } from '@/components/student/ui';
import { getSession, logout } from '@/lib/auth';
import { errorMessage, studentApi } from '@/lib/student-api';
import type { Profile } from '@/lib/student-types';
import {
  AGE_BANDS, EXPERIENCE, INTEREST_SUGGESTIONS, LANGUAGES, LEARNER_TYPES, LEARNING_STYLES, MINOR_AGE_BANDS, STEP_TITLES,
  addTag, learnerResumeStep, learnerValues, persistLearner, validateLearner, type LearnerErrors, type LearnerValues,
} from '@/lib/learner-onboarding';

const TYPE_ICONS = { college: GraduationCap, school: School, self: Sparkles };
type TextField = Exclude<keyof LearnerValues, 'subjects' | 'learning_interests' | 'learner_type'>;

function Field({ id, label, required, error, help, children }: { id: string; label: string; required?: boolean; error?: string; help?: string; children: ReactNode }) {
  return <div><label htmlFor={id} className="form-label">{label}{required ? ' *' : <span className="font-normal text-[var(--ts-subtle)]"> (optional)</span>}</label>{children}
    {(error || help) && <p id={`${id}-help`} className="form-help" data-error={!!error}>{error || help}</p>}</div>;
}

/** Catalog career names offered as suggestions for the free-text career goal. A goal that matches
 * a catalog career name exactly unlocks skill-gap analysis; other goals are still accepted. */
export function CareerOptions({ id }: { id: string }) {
  const [names, setNames] = useState<string[]>([]);
  useEffect(() => {
    let live = true;
    studentApi.careerCatalog().then(list => { if (live) setNames(list.filter(c => c.is_active).map(c => c.name)); }).catch(() => undefined);
    return () => { live = false; };
  }, []);
  return <datalist id={id}>{names.map(name => <option key={name} value={name} />)}</datalist>;
}

export function TagInput({ id, label, values, onChange, suggestions, required, error, placeholder }: {
  id: string; label: string; values: string[]; onChange: (next: string[]) => void; suggestions: string[]; required?: boolean; error?: string; placeholder: string;
}) {
  const [draft, setDraft] = useState('');
  const add = (value: string) => { onChange(addTag(values, value)); setDraft(''); };
  const remaining = suggestions.filter(s => !values.some(v => v.toLowerCase() === s.toLowerCase()));
  return <div className="space-y-2">
    <label htmlFor={id} className="form-label">{label}{required ? ' *' : <span className="font-normal text-[var(--ts-subtle)]"> (optional)</span>}</label>
    {values.length > 0 && <ul className="tag-list" aria-label={`Selected ${label.toLowerCase()}`}>{values.map(value => <li key={value} className="tag-chip">{value}<button type="button" aria-label={`Remove ${value}`} onClick={() => onChange(values.filter(v => v !== value))}><X size={14} /></button></li>)}</ul>}
    <div className="flex gap-2"><input id={id} className={inputClass} value={draft} maxLength={60} placeholder={placeholder} aria-invalid={!!error} aria-describedby={`${id}-help`}
      onChange={e => setDraft(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); add(draft); } }} />
      <button type="button" className={secondaryButtonClass} onClick={() => add(draft)} disabled={!draft.trim()}><Plus size={16} aria-hidden="true" />Add</button></div>
    {remaining.length > 0 && <div className="flex flex-wrap items-center gap-2"><span className="text-xs text-[var(--ts-subtle)]">Suggestions:</span>{remaining.map(s => <button key={s} type="button" className="tag-suggestion" onClick={() => add(s)}>+ {s}</button>)}</div>}
    <p id={`${id}-help`} className="form-help" data-error={!!error}>{error || 'Press Enter to add. Up to 20.'}</p>
  </div>;
}

export function LearnerOnboarding({ profile, sessionId }: { profile: Profile | null; sessionId: string }) {
  const router = useRouter();
  const [values, setValues] = useState<LearnerValues>(() => learnerValues(profile));
  const [step, setStep] = useState(() => profile?.learner_type ? learnerResumeStep(learnerValues(profile)) : 0);
  const [errors, setErrors] = useState<LearnerErrors>({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [failure, setFailure] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);
  const pending = useRef(false);
  useEffect(() => { heading.current?.focus(); }, [step]);
  const type = values.learner_type;
  const set = (patch: Partial<LearnerValues>) => { setValues(v => ({ ...v, ...patch })); setMessage(''); };
  const text = (field: TextField, extra: Record<string, unknown> = {}) => ({
    id: field, name: field, className: inputClass, value: values[field], 'aria-invalid': !!errors[field], 'aria-describedby': `${field}-help`,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => set({ [field]: e.target.value } as Partial<LearnerValues>), ...extra,
  });

  async function save(action: 'draft' | 'next' | 'complete') {
    if (pending.current) return;
    const found = validateLearner(values, action === 'complete' ? 'all' : action === 'next' ? step : undefined);
    setErrors(found); setFailure(''); setMessage('');
    if (Object.keys(found).length) {
      // On finish, jump back to the first step that still needs attention.
      if (action === 'complete') setStep(learnerResumeStep(values));
      setFailure('Please correct the highlighted fields.');
      return;
    }
    pending.current = true; setBusy(true);
    try {
      if (getSession()?.id !== sessionId) { router.replace('/login'); return; }
      await persistLearner(values, action === 'complete', () => getSession()?.id === sessionId);
      if (getSession()?.id !== sessionId) return;
      if (action === 'complete') router.replace('/dashboard');
      else { setMessage('Progress saved. You can come back and finish anytime.'); if (action === 'next') setStep(s => s + 1); }
    } catch (error) { setFailure(errorMessage(error)); }
    finally { pending.current = false; setBusy(false); }
  }
  function submit(event: FormEvent) { event.preventDefault(); void save(step === 3 ? 'complete' : 'next'); }
  const minor = MINOR_AGE_BANDS.includes(values.age_band);

  return <>
    <div className="mb-6 flex items-start justify-between gap-4"><Heading kicker="GET STARTED" description="A few questions so your mentor, assessments and roadmap fit you. Only what applies to you is asked; you can change everything later.">Let’s set up your learning profile</Heading>
      <button className="shrink-0 text-sm underline" disabled={busy} onClick={async () => { await logout(); router.replace('/'); }}>Log out</button></div>
    <ol aria-label="Onboarding progress" className="step-list">{STEP_TITLES.map((name, i) => <li key={name} aria-current={step === i ? 'step' : undefined} data-done={i < step}><span className="step-number">{i < step ? <Check size={13} /> : i + 1}</span>{name}</li>)}</ol>
    <Card title={`Step ${step + 1} of 4`}><h2 ref={heading} tabIndex={-1} className="text-2xl font-bold outline-none">{STEP_TITLES[step]}</h2>
      <form onSubmit={submit} noValidate className="space-y-6">
        <fieldset disabled={busy} className="space-y-6">
          <legend className="sr-only">{STEP_TITLES[step]}</legend>
          {step === 0 && <>
            <div role="radiogroup" aria-labelledby="learner-type-label" aria-describedby="learner_type-help" className="space-y-3">
              <p id="learner-type-label" className="form-label">Which describes you best? *</p>
              <div className="choice-grid">{LEARNER_TYPES.map(option => { const Icon = TYPE_ICONS[option.value]; return <label key={option.value} className="choice-card">
                <input type="radio" name="learner_type" value={option.value} checked={type === option.value} onChange={() => set({ learner_type: option.value })} />
                <span className="choice-icon"><Icon size={20} aria-hidden="true" /></span><strong>{option.title}</strong><span>{option.description}</span></label>; })}</div>
              {errors.learner_type && <p id="learner_type-help" className="form-help" data-error="true">{errors.learner_type}</p>}
            </div>
            <div className="grid gap-5 sm:grid-cols-2">
              <Field id="age_band" label="Age range" required error={errors.age_band} help="Used to keep content age-appropriate. We never ask for your date of birth.">
                <select {...text('age_band')}><option value="">Choose…</option>{AGE_BANDS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select></Field>
              <Field id="preferred_language" label="Preferred language" required error={errors.preferred_language} help="Your AI Mentor replies in this language by default.">
                <select {...text('preferred_language')}>{LANGUAGES.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select></Field>
            </div>
            {minor && <p className="inline-note"><Info size={18} aria-hidden="true" />Because you are under 18, a parent or guardian will need to confirm by email before the AI Mentor and sharing features switch on. Assessments and resources work straight away. You can send the request from your profile after this step.</p>}
          </>}
          {step === 1 && type === 'college' && <div className="grid gap-5 sm:grid-cols-2">
            <Field id="institution" label="College or university" required error={errors.institution}><input {...text('institution', { maxLength: 255, autoComplete: 'organization' })} /></Field>
            <Field id="qualification" label="Course or degree" required error={errors.qualification} help="For example B.Tech, BSc, BCA or MBA"><input {...text('qualification', { maxLength: 100 })} /></Field>
            <Field id="field_of_study" label="Department or branch" required error={errors.field_of_study} help="For example Computer Science"><input {...text('field_of_study', { maxLength: 150 })} /></Field>
            <Field id="current_year" label="Current year" required error={errors.current_year}><select {...text('current_year')}><option value="">Choose…</option>{['1', '2', '3', '4', '5', 'Postgraduate'].map(y => <option key={y} value={y}>{y === 'Postgraduate' ? y : `Year ${y}`}</option>)}</select></Field>
            <Field id="semester" label="Semester" error={errors.semester}><input {...text('semester', { maxLength: 20, inputMode: 'numeric' })} /></Field>
            <Field id="graduation_year" label="Expected graduation year" error={errors.graduation_year}><input {...text('graduation_year', { maxLength: 4, inputMode: 'numeric' })} /></Field>
            <div className="sm:col-span-2"><Field id="enrollment_number" label="Enrolment or registration number" error={errors.enrollment_number} help="Needed only if you want your institution association verified. It stays self-reported until staff verify it."><input {...text('enrollment_number', { maxLength: 60 })} /></Field></div>
          </div>}
          {step === 1 && type === 'school' && <div className="grid gap-5 sm:grid-cols-2">
            <Field id="grade_level" label="Class or grade" required error={errors.grade_level}><select {...text('grade_level')}><option value="">Choose…</option>{Array.from({ length: 12 }, (_, i) => `Class ${i + 1}`).map(c => <option key={c}>{c}</option>)}</select></Field>
            <Field id="school_name" label="School name" error={errors.school_name} help="You can leave this out."><input {...text('school_name', { maxLength: 255 })} /></Field>
            <div className="sm:col-span-2"><TagInput id="subjects" label="Subjects you study" values={values.subjects} onChange={subjects => set({ subjects })} suggestions={['Mathematics', 'Science', 'English', 'Hindi', 'Social Studies', 'Computer Science']} placeholder="Type a subject" /></div>
          </div>}
          {step === 1 && type === 'self' && <div className="space-y-5">
            <p className="inline-note"><BookOpenCheck size={18} aria-hidden="true" />No school or college details are needed. A short diagnostic assessment will show where to start.</p>
            <Field id="experience_level" label="Your current level, if you know it" error={errors.experience_level}><select {...text('experience_level')}><option value="">I am not sure yet</option>{EXPERIENCE.map(e => <option key={e}>{e}</option>)}</select></Field>
          </div>}
          {step === 2 && <div className="space-y-5">
            <TagInput id="learning_interests" label={type === 'self' ? 'Skills you want to learn' : 'Interests and skills you want to build'} required error={errors.learning_interests} values={values.learning_interests} onChange={learning_interests => set({ learning_interests })} suggestions={INTEREST_SUGGESTIONS[type || 'self']} placeholder="Type an interest or skill" />
            <Field id="learning_goal" label="What do you want to achieve?" required error={errors.learning_goal} help={type === 'school' ? 'For example: get better at fractions, or build my first game.' : 'For example: get an internship, change careers, or build a portfolio site.'}><textarea {...text('learning_goal', { rows: 4, maxLength: 2000 })} /></Field>
            <div className="grid gap-5 sm:grid-cols-2">
              <Field id="target_role" label={type === 'school' ? 'A career you are curious about' : 'Career goal'} error={errors.target_role} help={type === 'school' ? 'No need to decide now. Leave blank if you are just exploring.' : 'Pick a suggested career to unlock skill-gap analysis, or explore careers later if unsure.'}><input {...text('target_role', { maxLength: 150, list: 'career-goal-options', autoComplete: 'off' })} /><CareerOptions id="career-goal-options" /></Field>
              {type !== 'self' && <Field id="experience_level" label="How much do you already know?" error={errors.experience_level}><select {...text('experience_level')}><option value="">I am not sure yet</option>{EXPERIENCE.map(e => <option key={e}>{e}</option>)}</select></Field>}
            </div>
          </div>}
          {step === 3 && <div className="grid gap-5 sm:grid-cols-2">
            <Field id="preferred_learning_style" label="How do you like to learn?" error={errors.preferred_learning_style}><select {...text('preferred_learning_style')}><option value="">No preference</option>{LEARNING_STYLES.map(s => <option key={s}>{s}</option>)}</select></Field>
            <Field id="weekly_learning_hours" label="Hours per week for learning" error={errors.weekly_learning_hours} help="1 to 168. Used to pace your roadmap."><input {...text('weekly_learning_hours', { type: 'number', min: 1, max: 168, step: 1 })} /></Field>
            <div className="sm:col-span-2"><Field id="bio" label="Anything else your mentor should know?" error={errors.bio} help="Kept in your profile; not sent to the AI model."><textarea {...text('bio', { rows: 3, maxLength: 2000 })} /></Field></div>
          </div>}
        </fieldset>
        {failure && <p role="alert" className="rounded-xl bg-red-50 p-3 text-red-800">{failure} Your entered values are still here.</p>}
        <p role="status" className="text-sm text-[var(--ts-primary)]">{busy ? 'Saving your profile…' : message}</p>
        <div className="flex flex-wrap justify-between gap-3"><button type="button" className={secondaryButtonClass} disabled={busy || step === 0} onClick={() => { setStep(s => s - 1); setFailure(''); }}>Back</button>
          <div className="flex flex-wrap gap-3"><button type="button" className={secondaryButtonClass} disabled={busy || !type} onClick={() => void save('draft')}>Save and finish later</button><button type="submit" className={buttonClass} disabled={busy}>{step === 3 ? 'Finish and go to my dashboard' : 'Continue'}</button></div></div>
      </form>
    </Card>
  </>;
}
