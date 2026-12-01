"use client";
import { useCallback, useState, type FormEvent, type ReactNode } from 'react';
import { BadgeCheck, Download, FileUp, Info, MailCheck, ShieldCheck, Trash2 } from 'lucide-react';
import { Badge, Card, Empty, Query, buttonClass, inputClass, secondaryButtonClass } from '@/components/student/ui';
import { CareerOptions, TagInput } from '@/components/student/LearnerOnboarding';
import { getSession, updateSessionUser, type AuthUser } from '@/lib/auth';
import { downloadAuthenticated } from '@/lib/campus-api';
import { DOCUMENT_TYPES, learnerApi, type AcademicDocument, type DocumentType } from '@/lib/learner-api';
import {
  AGE_BANDS, EXPERIENCE, LANGUAGES, LEARNER_TYPES, LEARNING_STYLES, MINOR_AGE_BANDS,
  learnerDraft, learnerValues, validateLearner, type LearnerErrors, type LearnerValues,
} from '@/lib/learner-onboarding';
import { errorMessage, studentApi } from '@/lib/student-api';
import type { Profile } from '@/lib/student-types';

type TextField = Exclude<keyof LearnerValues, 'subjects' | 'learning_interests'>;
const STATUS_TEXT: Record<string, string> = {
  not_submitted: 'Not requested', pending: 'Waiting for review', verified: 'Verified by staff', rejected: 'Not verified',
  not_required: 'Not needed', confirmed: 'Confirmed by guardian',
};

function Row({ id, label, error, help, children, wide }: { id: string; label: string; error?: string; help?: string; children: ReactNode; wide?: boolean }) {
  return <div className={wide ? 'sm:col-span-2' : ''}><label htmlFor={id} className="form-label">{label}</label>{children}{(error || help) && <p className="form-help" data-error={!!error}>{error || help}</p>}</div>;
}

/** Edit learner category and the details that apply to it. Interests are edited in the portfolio section. */
export function LearnerDetails({ user, profile, onSaved }: { user: AuthUser; profile: Profile; onSaved: (notice: string) => void }) {
  const [name, setName] = useState(user.full_name);
  const [values, setValues] = useState(() => learnerValues(profile));
  const [errors, setErrors] = useState<LearnerErrors>({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [failure, setFailure] = useState('');
  const type = values.learner_type;
  const set = (patch: Partial<LearnerValues>) => { setValues(v => ({ ...v, ...patch })); setMessage(''); };
  const text = (field: TextField, extra: Record<string, unknown> = {}) => ({
    id: 'p-' + field, className: inputClass, value: values[field] as string, 'aria-invalid': !!errors[field],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => set({ [field]: e.target.value } as Partial<LearnerValues>), ...extra,
  });
  async function save(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    // Saving an incomplete profile would send the learner back to onboarding, so check everything first.
    const found = validateLearner(values, 'all');
    setErrors(found); setFailure(''); setMessage('');
    if (Object.keys(found).length) {
      setFailure(found.learning_interests ? 'Add at least one learning interest in the portfolio section below, then save again.' : 'Please correct the highlighted fields.');
      return;
    }
    const session = getSession();
    if (session?.user.id !== user.id) return;
    setBusy(true);
    try {
      if (name.trim() !== user.full_name) {
        const updated = await studentApi.updateName(name.trim());
        if (getSession()?.id !== session.id) return;
        updateSessionUser(updated);
      }
      const { learning_interests: _interests, ...draft } = learnerDraft(values);
      void _interests;
      await studentApi.saveProfileDraft(draft);
      if (getSession()?.id !== session.id) return;
      onSaved('Profile saved. Your mentor, roadmap and recommendations use the new details.');
    } catch (error) { setFailure(errorMessage(error)); }
    finally { setBusy(false); }
  }
  return <Card title="Learner details" description={<>Signed in as {user.email}. Everything here is <strong>self-reported</strong>; staff verification and assessment results are shown separately.</>}>
    <form onSubmit={save} className="space-y-5" noValidate>
      <fieldset disabled={busy} className="grid gap-5 sm:grid-cols-2">
        <Row id="p-full_name" label="Full name"><input id="p-full_name" className={inputClass} value={name} onChange={e => setName(e.target.value)} required minLength={2} maxLength={100} autoComplete="name" /></Row>
        <Row id="p-learner_type" label="I am a" error={errors.learner_type}><select {...text('learner_type')}><option value="">Choose…</option>{LEARNER_TYPES.map(t => <option key={t.value} value={t.value}>{t.title}</option>)}</select></Row>
        <Row id="p-age_band" label="Age range" error={errors.age_band}><select {...text('age_band')}><option value="">Choose…</option>{AGE_BANDS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select></Row>
        <Row id="p-preferred_language" label="Preferred language" error={errors.preferred_language} help="The AI Mentor replies in this language unless you pick another in the chat."><select {...text('preferred_language')}>{LANGUAGES.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select></Row>
        {type === 'college' && <>
          <Row id="p-institution" label="College or university" error={errors.institution}><input {...text('institution', { maxLength: 255 })} /></Row>
          <Row id="p-qualification" label="Course or degree" error={errors.qualification}><input {...text('qualification', { maxLength: 100 })} /></Row>
          <Row id="p-field_of_study" label="Department or branch" error={errors.field_of_study}><input {...text('field_of_study', { maxLength: 150 })} /></Row>
          <Row id="p-current_year" label="Current year" error={errors.current_year}><input {...text('current_year', { maxLength: 30 })} /></Row>
          <Row id="p-semester" label="Semester (optional)" error={errors.semester}><input {...text('semester', { maxLength: 20 })} /></Row>
          <Row id="p-graduation_year" label="Expected graduation year (optional)" error={errors.graduation_year}><input {...text('graduation_year', { maxLength: 4, inputMode: 'numeric' })} /></Row>
          <Row id="p-enrollment_number" label="Enrolment or registration number (optional)" error={errors.enrollment_number} help="Needed to request institution verification." wide><input {...text('enrollment_number', { maxLength: 60 })} /></Row>
        </>}
        {type === 'school' && <>
          <Row id="p-grade_level" label="Class or grade" error={errors.grade_level}><select {...text('grade_level')}><option value="">Choose…</option>{Array.from({ length: 12 }, (_, i) => `Class ${i + 1}`).map(c => <option key={c}>{c}</option>)}</select></Row>
          <Row id="p-school_name" label="School name (optional)" error={errors.school_name}><input {...text('school_name', { maxLength: 255 })} /></Row>
          <div className="sm:col-span-2"><TagInput id="p-subjects" label="Subjects you study" values={values.subjects} onChange={subjects => set({ subjects })} suggestions={['Mathematics', 'Science', 'English', 'Hindi', 'Social Studies', 'Computer Science']} placeholder="Type a subject" /></div>
        </>}
        <Row id="p-learning_goal" label="Learning goal" error={errors.learning_goal} wide><textarea {...text('learning_goal', { rows: 3, maxLength: 2000 })} /></Row>
        <Row id="p-target_role" label={type === 'school' ? 'A career you are curious about (optional)' : 'Career goal (optional)'} error={errors.target_role}><input {...text('target_role', { maxLength: 150, list: 'profile-career-options', autoComplete: 'off' })} /><CareerOptions id="profile-career-options" /></Row>
        <Row id="p-experience_level" label="Current level (optional)" error={errors.experience_level}><select {...text('experience_level')}><option value="">Not sure</option>{EXPERIENCE.map(e => <option key={e}>{e}</option>)}</select></Row>
        <Row id="p-preferred_learning_style" label="Learning style (optional)" error={errors.preferred_learning_style}><select {...text('preferred_learning_style')}><option value="">No preference</option>{LEARNING_STYLES.map(s => <option key={s}>{s}</option>)}</select></Row>
        <Row id="p-weekly_learning_hours" label="Weekly learning hours (optional)" error={errors.weekly_learning_hours}><input {...text('weekly_learning_hours', { type: 'number', min: 1, max: 168 })} /></Row>
        <Row id="p-bio" label="About you (optional)" error={errors.bio} help="Not sent to the AI model." wide><textarea {...text('bio', { rows: 3, maxLength: 2000 })} /></Row>
      </fieldset>
      {failure && <p role="alert" className="text-sm text-[var(--ts-danger)]">{failure}</p>}
      <p role="status" className="text-sm text-[var(--ts-success)]">{message}</p>
      <button className={buttonClass} disabled={busy || !type}>{busy ? 'Saving…' : 'Save learner details'}</button>
    </form>
  </Card>;
}

/** Self-reported, staff-verified, guardian-confirmed and assessment-derived information, kept apart. */
export function VerificationPanel({ profile, onChanged }: { profile: Profile; onChanged: (notice: string) => void }) {
  const [guardian, setGuardian] = useState(profile.guardian_email ?? '');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [failure, setFailure] = useState('');
  const minor = MINOR_AGE_BANDS.includes(profile.age_band ?? '');
  const institution = profile.institution_status ?? 'not_submitted';
  const consent = profile.guardian_consent_status ?? 'not_required';
  async function run(action: () => Promise<{ message?: string } | unknown>, done: string) {
    setBusy(true); setMessage(''); setFailure('');
    try { const result = await action(); onChanged((result as { message?: string })?.message ?? done); }
    catch (error) { setFailure(errorMessage(error)); }
    finally { setBusy(false); }
  }
  return <Card title="Verification and consent" description="What you told us, what staff have checked, and what assessments measured are always kept separate.">
    <div className="status-tiles">
      <div className="status-tile"><div className="tile-label">Profile details <Badge status="self_reported">Self-reported</Badge></div><p>Your institution, course, class and goals as you entered them. Nobody has checked them unless shown otherwise.</p></div>
      {profile.learner_type === 'college' && <div className="status-tile"><div className="tile-label">Institution association <Badge status={institution}>{STATUS_TEXT[institution]}</Badge></div>
        <p>{institution === 'verified' ? `Verified by staff${profile.institution_reviewed_at ? ' on ' + new Date(profile.institution_reviewed_at).toLocaleDateString() : ''}.` : institution === 'rejected' ? `Reason: ${profile.institution_status_reason ?? 'not given'}. Update your details and ask again.` : institution === 'pending' ? 'Staff will compare your details with institutional records.' : 'Ask staff to confirm you study at this institution.'}</p>
        {(institution === 'not_submitted' || institution === 'rejected') && <button className={secondaryButtonClass + ' mt-3'} disabled={busy || !profile.enrollment_number || !profile.institution} onClick={() => run(learnerApi.requestInstitution, 'Request sent. Staff will review it.')}><BadgeCheck size={16} aria-hidden="true" />Request verification</button>}
        {(institution === 'not_submitted' || institution === 'rejected') && !profile.enrollment_number && <p>Add your enrolment number above first.</p>}
      </div>}
      {minor && <div className="status-tile"><div className="tile-label">Guardian consent <Badge status={consent}>{STATUS_TEXT[consent]}</Badge></div>
        <p>{consent === 'confirmed' ? 'Your parent or guardian agreed. The AI Mentor and sharing features are on.' : 'Needed for the AI Mentor, QR sharing, report sharing and document uploads because you are under 18.'}</p></div>}
      <div className="status-tile"><div className="tile-label">Skill levels <Badge status="assessment">From assessments</Badge></div><p>Measured only by your scored Trialshopy assessments, never from your profile or qualification.</p></div>
    </div>
    {minor && consent !== 'confirmed' && <form className="mt-4 flex flex-wrap items-end gap-3" onSubmit={e => { e.preventDefault(); void run(() => learnerApi.requestGuardian(guardian.trim()), 'Email sent.'); }}>
      <div className="min-w-64 flex-1"><label htmlFor="guardian-email" className="form-label">Parent or guardian email</label><input id="guardian-email" type="email" className={inputClass} value={guardian} onChange={e => setGuardian(e.target.value)} required maxLength={255} autoComplete="off" /></div>
      <button className={buttonClass} disabled={busy || !guardian.trim()}><MailCheck size={16} aria-hidden="true" />{consent === 'pending' && profile.guardian_email ? 'Send the link again' : 'Email my guardian'}</button>
      <p className="form-help w-full">They get a link that explains what the features do. It works once and expires after 3 days.</p>
    </form>}
    {failure && <p role="alert" className="text-sm text-[var(--ts-danger)]">{failure}</p>}
    <p role="status" className="text-sm text-[var(--ts-success)]">{message}</p>
  </Card>;
}

const formatSize = (bytes: number) => bytes > 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;

/** College learners upload evidence; only staff can mark it verified or rejected. */
export function AcademicDocuments({ blocked }: { blocked: boolean }) {
  const [revision, setRevision] = useState(0);
  const [kind, setKind] = useState<DocumentType>('marksheet');
  const [title, setTitle] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [failure, setFailure] = useState('');
  const load = useCallback(() => { void revision; return learnerApi.documents(); }, [revision]);
  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || busy) return;
    if (file.size > 5 * 1024 * 1024) { setFailure('Files must be 5 MB or smaller.'); return; }
    if (!/\.(pdf|png|jpe?g)$/i.test(file.name)) { setFailure('Only PDF, PNG or JPEG files are accepted.'); return; }
    const form = new FormData();
    form.append('document_type', kind); form.append('title', title.trim() || DOCUMENT_TYPES[kind]); form.append('file', file);
    setBusy(true); setFailure(''); setMessage('');
    try { await learnerApi.upload(form); setMessage('Uploaded. Staff will review it.'); setTitle(''); setFile(null); (event.target as HTMLFormElement).reset(); setRevision(n => n + 1); }
    catch (error) { setFailure(errorMessage(error)); }
    finally { setBusy(false); }
  }
  async function withdraw(doc: AcademicDocument) {
    setBusy(true); setFailure('');
    try { await learnerApi.withdraw(doc.id); setMessage('Withdrawn and deleted.'); setRevision(n => n + 1); }
    catch (error) { setFailure(errorMessage(error)); }
    finally { setBusy(false); }
  }
  return <Card title="Academic evidence" description="Upload a marksheet, ID card or enrolment letter so staff can verify your academic details. Only you and authorised staff for your department can open these files; every staff view is audited.">
    <Query load={load}>{docs => !docs.length ? <Empty icon={<FileUp size={18} />}>No documents yet. Upload one below when you want your academic details verified.</Empty> :
      <ul className="divide-y divide-[var(--ts-border)] rounded-xl border border-[var(--ts-border)]">{docs.map(doc => <li key={doc.id} className="flex flex-wrap items-center justify-between gap-3 p-3">
        <div className="min-w-0"><p className="font-semibold">{doc.title}</p><p className="text-xs text-[var(--ts-subtle)]">{DOCUMENT_TYPES[doc.document_type]} · {formatSize(doc.size_bytes)} · uploaded {new Date(doc.created_at).toLocaleDateString()}</p>{doc.review_reason && <p className="mt-1 text-sm text-[var(--ts-danger)]">Reviewer: {doc.review_reason}</p>}</div>
        <div className="flex flex-wrap items-center gap-2"><Badge status={doc.status}>{STATUS_TEXT[doc.status]}</Badge>
          <button className="link-button" onClick={() => downloadAuthenticated(`/users/me/academic-documents/${doc.id}/file`, 'academic-document').catch(e => setFailure(errorMessage(e)))}><Download size={14} aria-hidden="true" /> Download</button>
          {doc.status === 'pending' && <button className="link-button" disabled={busy} onClick={() => withdraw(doc)}><Trash2 size={14} aria-hidden="true" /> Withdraw</button>}</div></li>)}</ul>}</Query>
    {blocked ? <p className="inline-note" data-tone="warning"><Info size={18} aria-hidden="true" />Uploads switch on after your parent or guardian confirms consent.</p> :
    <form className="grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end" onSubmit={upload}>
      <div><label htmlFor="doc-type" className="form-label">Document type</label><select id="doc-type" className={inputClass} value={kind} onChange={e => setKind(e.target.value as DocumentType)}>{Object.entries(DOCUMENT_TYPES).map(([value, text]) => <option key={value} value={value}>{text}</option>)}</select></div>
      <div><label htmlFor="doc-title" className="form-label">Title (optional)</label><input id="doc-title" className={inputClass} value={title} onChange={e => setTitle(e.target.value)} maxLength={150} placeholder="e.g. Semester 4 marksheet" /></div>
      <div className="sm:col-span-3"><label htmlFor="doc-file" className="form-label">File (PDF, PNG or JPEG, up to 5 MB)</label><input id="doc-file" type="file" accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg" className={inputClass} onChange={e => setFile(e.target.files?.[0] ?? null)} required /></div>
      <button className={buttonClass} disabled={busy || !file}><FileUp size={16} aria-hidden="true" />{busy ? 'Uploading…' : 'Upload document'}</button>
    </form>}
    {failure && <p role="alert" className="text-sm text-[var(--ts-danger)]">{failure}</p>}
    <p role="status" className="text-sm text-[var(--ts-success)]">{message}</p>
    <p className="flex items-center gap-2 text-xs text-[var(--ts-subtle)]"><ShieldCheck size={14} aria-hidden="true" />Uploading does not verify anything by itself. Only staff decisions change a document’s status.</p>
  </Card>;
}
