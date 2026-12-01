"use client";
import Link from 'next/link';
import { ShieldAlert } from 'lucide-react';
import { Badge, Empty } from '@/components/student/ui';
import { LANGUAGES, MINOR_AGE_BANDS } from '@/lib/learner-onboarding';
import type { Profile } from '@/lib/student-types';

const TYPE_LABEL = { college: 'College / university student', school: 'School student', self: 'Independent learner' } as const;
const INSTITUTION_LABEL: Record<string, string> = { not_submitted: 'Self-reported', pending: 'Verification pending', verified: 'Verified by staff', rejected: 'Not verified' };

// The onboarding form stores '1'-'5' or 'Postgraduate'; only a bare number gets the "Year" prefix.
const yearLabel = (value: string) => /^\d+$/.test(value.trim()) ? `Year ${value.trim()}` : value;

export function needsGuardian(profile: Profile | null) {
  return !!profile && MINOR_AGE_BANDS.includes(profile.age_band ?? '') && profile.guardian_consent_status !== 'confirmed';
}

/** Banner for learners under 18 whose guardian has not confirmed consent yet. */
export function GuardianBanner({ profile }: { profile: Profile | null }) {
  if (!needsGuardian(profile)) return null;
  return <div className="inline-note mb-6" data-tone="warning" role="note"><ShieldAlert size={18} aria-hidden="true" /><div>
    <strong>Ask a parent or guardian to confirm.</strong> The AI Mentor and sharing switch on after they agree by email. Assessments, resources and your roadmap work now.{' '}
    <Link className="font-semibold underline" href="/dashboard/profile">Send the request</Link></div></div>;
}

/** The learner's own details as the dashboard shows them, adapted to their category. */
export function LearnerSummary({ name, profile }: { name: string; profile: Profile | null }) {
  if (!profile) return <Empty>Complete onboarding to personalize your learning.<Link href="/onboarding">Complete my profile</Link></Empty>;
  const type = profile.learner_type;
  const language = LANGUAGES.find(l => l.value === profile.preferred_language)?.label ?? 'English';
  const rows: [string, string | null | undefined][] = type === 'college'
    ? [['Institution', profile.institution], ['Course', [profile.qualification, profile.field_of_study].filter(Boolean).join(' · ')], ['Year', [profile.current_year && yearLabel(profile.current_year), profile.semester && `Semester ${profile.semester}`].filter(Boolean).join(', ')]]
    : type === 'school' ? [['Class', profile.grade_level], ['School', profile.school_name], ['Subjects', profile.subjects?.join(', ')]]
    : type === 'self' ? [['Current level', profile.experience_level ?? 'To be measured by assessments']]
    : [['Education', [profile.education_level, profile.field_of_study, profile.institution].filter(Boolean).join(' · ')]];
  return <div className="space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-3"><strong>{name}</strong><span className="flex flex-wrap gap-2">{type && <Badge status="active">{TYPE_LABEL[type]}</Badge>}{type === 'college' && <Badge status={profile.institution_status === 'verified' ? 'verified' : profile.institution_status}>{INSTITUTION_LABEL[profile.institution_status ?? 'not_submitted']}</Badge>}</span></div>
    <dl className="profile-details">{rows.filter(([, value]) => value).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
      <div><dt>Learning goal</dt><dd>{profile.learning_goal ?? 'Not set'}</dd></div>
      <div><dt>{type === 'school' ? 'Career curiosity' : 'Career direction'}</dt><dd>{profile.target_role ?? (type === 'school' ? 'Still exploring' : 'Not set')}</dd></div>
      <div><dt>Mentor language</dt><dd>{language}</dd></div></dl>
    {!!profile.learning_interests?.length && <ul className="tag-list" aria-label="Interests">{profile.learning_interests.map(i => <li key={i} className="tag-chip" style={{ paddingRight: 12 }}>{i}</li>)}</ul>}
    {!type && <p className="text-sm text-[var(--ts-muted)]">Tell us whether you are at college, at school or learning on your own to personalise your workspace.</p>}
    <Link className="student-text-link" href="/dashboard/profile">{type ? 'Edit profile' : 'Choose your learner category'}</Link>
  </div>;
}
