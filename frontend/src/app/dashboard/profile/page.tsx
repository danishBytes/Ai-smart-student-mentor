'use client';
import { useCallback, useState, type FormEvent } from 'react';
import Link from 'next/link';
import { withStudentAccess } from '@/components/student/access';
import { Card, Heading, Query, buttonClass, inputClass } from '@/components/student/ui';
import { studentApi, errorMessage } from '@/lib/student-api';
import { getSession, updateSessionUser, type AuthUser } from '@/lib/auth';
import { fields, profileValues, draftValues, validateOnboarding } from '@/lib/onboarding';
import { MINOR_AGE_BANDS } from '@/lib/learner-onboarding';
import type { Profile } from '@/lib/student-types';
import { DataRights, PortfolioEditor } from '@/components/student/Portfolio';
import { AcademicDocuments, LearnerDetails, VerificationPanel } from '@/components/student/LearnerProfile';

/** Original profile form, kept for accounts created before learner categories existed. */
function ProfileForm({ user, profile }: { user: AuthUser; profile: Profile | null }) {
  const [name, setName] = useState(user.full_name);
  const [values, setValues] = useState(() => profileValues(profile));
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [failure, setFailure] = useState('');
  async function save(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    const errors = validateOnboarding(values);
    if (Object.keys(errors).length) { setFailure(Object.values(errors).join(' ')); return; }
    const session = getSession();
    if (session?.user.id !== user.id) return;
    setBusy(true); setMessage(''); setFailure('');
    try {
      if (name.trim() !== user.full_name) {
        const updated = await studentApi.updateName(name.trim());
        if (getSession()?.id !== session.id) return;
        updateSessionUser(updated);
      }
      await studentApi.saveProfileDraft(draftValues(values));
      if (getSession()?.id !== session.id) return;
      setMessage('Profile saved. Career and skill reports use your updated profile when opened.');
    } catch (error) { setFailure(errorMessage(error)); }
    finally { setBusy(false); }
  }
  return <Card title="Your information"><p className="mb-5 text-sm text-[var(--ink-600)]">Signed in as {user.email}</p><form onSubmit={save} className="space-y-5">
    <fieldset disabled={busy} className="grid gap-5 sm:grid-cols-2">
      <div><label htmlFor="full_name">Name</label><input id="full_name" className={inputClass} value={name} onChange={e => setName(e.target.value)} required minLength={2} maxLength={100} /></div>
      {fields.map(field => <div key={field.name} className={'multiline' in field ? 'sm:col-span-2' : ''}>
        <label htmlFor={field.name}>{field.name === 'current_year' ? 'Study / graduation year' : field.label}</label>
        {'multiline' in field ? <textarea id={field.name} className={inputClass} rows={8} maxLength={field.max} value={values[field.name]} onChange={e => setValues(v => ({ ...v, [field.name]: e.target.value }))} /> : <input id={field.name} className={inputClass} value={values[field.name]} onChange={e => setValues(v => ({ ...v, [field.name]: e.target.value }))} {...('max' in field ? { maxLength: field.max } : { type: 'number', min: 1, max: 168 })} />}
      </div>)}
    </fieldset>
    <p className="text-sm text-[var(--ink-600)]">Leave unknown details blank. Add skills, projects, links and other roles you are considering in the portfolio section below. Assessments establish measured skill levels.</p>
    {failure && <p role="alert">{failure}</p>}<p role="status">{message}</p>
    <button className={buttonClass} disabled={busy}>{busy ? 'Saving…' : 'Save profile'}</button> <Link href="/dashboard">Return to dashboard</Link>
  </form></Card>;
}

function ProfileSections({ user, profile, reload }: { user: AuthUser; profile: Profile | null; reload: (notice: string) => void }) {
  if (!profile?.learner_type) return <><ProfileForm user={user} profile={profile} />
    {profile && <><p className="inline-note">Choose your learner category below: college, school or independent learning. Your mentor, dashboard and recommendations adapt to it.</p>
      <LearnerDetails user={user} profile={profile} onSaved={reload} /></>}</>;
  const blocked = MINOR_AGE_BANDS.includes(profile.age_band ?? '') && profile.guardian_consent_status !== 'confirmed';
  return <>
    <VerificationPanel profile={profile} onChanged={reload} />
    <LearnerDetails user={user} profile={profile} onSaved={reload} />
    {profile.learner_type === 'college' && <AcademicDocuments blocked={blocked} />}
  </>;
}

function ProfilePage() {
  const [revision, setRevision] = useState(0);
  // Kept here so confirmations survive the reload that refreshes statuses below.
  const [notice, setNotice] = useState('');
  const load = useCallback(async () => { void revision; return { user: await studentApi.me(), profile: await studentApi.profile() }; }, [revision]);
  return <><Heading description="Your details, verification status, privacy choices and portfolio in one place.">My profile</Heading><div className="space-y-6">
    <p role="status" className={notice ? 'inline-note' : 'sr-only'}>{notice}</p>
    <Query load={load}>{data => <ProfileSections {...data} reload={text => { setNotice(text); setRevision(n => n + 1); }} />}</Query>
    <PortfolioEditor /><DataRights /></div></>;
}
export default withStudentAccess(ProfilePage);
