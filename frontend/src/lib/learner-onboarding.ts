import type { Profile, ProfileDraft } from './student-types';
import { studentApi } from './student-api';

export type LearnerType = 'college' | 'school' | 'self';
export const LEARNER_TYPES: { value: LearnerType; title: string; description: string }[] = [
  { value: 'college', title: 'College or university student', description: 'Link your course and institution, submit academic evidence and get guidance for your degree and career.' },
  { value: 'school', title: 'School student', description: 'A simple start: your class, the subjects you study and what you enjoy learning.' },
  { value: 'self', title: 'Independent learner', description: 'Learning on your own? Skip academic details. Tell us what you want to learn and we will take it from there.' },
];
export const AGE_BANDS = [
  { value: 'under_13', label: 'Under 13' }, { value: '13_15', label: '13 to 15' },
  { value: '16_17', label: '16 to 17' }, { value: '18_plus', label: '18 or older' },
] as const;
export const LANGUAGES = [
  { value: 'en', label: 'English' }, { value: 'hinglish', label: 'Hinglish (Hindi in English letters)' }, { value: 'hi', label: 'Hindi (Devanagari)' },
] as const;
export const EXPERIENCE = ['Just starting', 'Beginner', 'Intermediate', 'Advanced'];
export const LEARNING_STYLES = ['Reading and notes', 'Videos', 'Hands-on practice', 'A mix of everything'];
export const INTEREST_SUGGESTIONS: Record<LearnerType, string[]> = {
  college: ['Python', 'Data Structures', 'Web Development', 'Machine Learning', 'Databases', 'Interview Preparation'],
  school: ['Mathematics', 'Science', 'Coding', 'English', 'Problem Solving', 'Computers'],
  self: ['Python', 'Web Development', 'Data Analysis', 'Artificial Intelligence', 'Communication Skills', 'Career Change'],
};
export const MINOR_AGE_BANDS = ['under_13', '13_15', '16_17'];

export interface LearnerValues {
  learner_type: LearnerType | ''; age_band: string; preferred_language: string;
  institution: string; qualification: string; field_of_study: string; current_year: string; semester: string;
  graduation_year: string; enrollment_number: string;
  school_name: string; grade_level: string; subjects: string[];
  learning_interests: string[]; learning_goal: string; target_role: string; experience_level: string;
  preferred_learning_style: string; weekly_learning_hours: string; bio: string;
}
export type LearnerErrors = Partial<Record<keyof LearnerValues, string>>;
export const STEP_TITLES = ['About you', 'Your learning background', 'Interests and goals', 'How you like to learn'];
const COLLEGE_FIELDS = ['institution', 'qualification', 'field_of_study', 'current_year', 'semester', 'graduation_year', 'enrollment_number'] as const;
const SCHOOL_FIELDS = ['school_name', 'grade_level', 'subjects'] as const;
const LIMITS: Partial<Record<keyof LearnerValues, number>> = {
  institution: 255, qualification: 100, field_of_study: 150, current_year: 30, semester: 20, enrollment_number: 60,
  school_name: 255, grade_level: 30, learning_goal: 2000, target_role: 150, bio: 2000,
};

const text = (value: unknown) => typeof value === 'string' ? value : value === null || value === undefined ? '' : String(value);
export function learnerValues(profile: Profile | null): LearnerValues {
  return {
    learner_type: (profile?.learner_type ?? '') as LearnerType | '', age_band: text(profile?.age_band), preferred_language: text(profile?.preferred_language || 'en'),
    institution: text(profile?.institution), qualification: text(profile?.qualification), field_of_study: text(profile?.field_of_study),
    current_year: text(profile?.current_year), semester: text(profile?.semester), graduation_year: text(profile?.graduation_year),
    enrollment_number: text(profile?.enrollment_number), school_name: text(profile?.school_name), grade_level: text(profile?.grade_level),
    subjects: [...(profile?.subjects ?? [])], learning_interests: [...(profile?.learning_interests ?? [])],
    learning_goal: text(profile?.learning_goal), target_role: text(profile?.target_role), experience_level: text(profile?.experience_level),
    preferred_learning_style: text(profile?.preferred_learning_style), weekly_learning_hours: text(profile?.weekly_learning_hours), bio: text(profile?.bio),
  };
}

/** Errors for one step (number), every step ('all'), or format checks only (undefined). */
export function validateLearner(values: LearnerValues, step?: number | 'all'): LearnerErrors {
  const errors: LearnerErrors = {};
  const on = (n: number) => step === 'all' || step === n;
  const need = (field: keyof LearnerValues, label: string) => {
    const value = values[field];
    if (Array.isArray(value) ? !value.length : !String(value).trim()) errors[field] = `${label} is required.`;
  };
  if (on(0)) {
    if (!values.learner_type) errors.learner_type = 'Choose the option that describes you best.';
    need('age_band', 'Age range');
    need('preferred_language', 'Preferred language');
  }
  if (on(1) && values.learner_type === 'college') {
    need('institution', 'College or university'); need('qualification', 'Course or degree');
    need('field_of_study', 'Department or branch'); need('current_year', 'Current year');
  }
  if (on(1) && values.learner_type === 'school') need('grade_level', 'Class or grade');
  if (on(2)) { need('learning_interests', 'At least one interest'); need('learning_goal', 'Learning goal'); }
  for (const [field, max] of Object.entries(LIMITS) as [keyof LearnerValues, number][]) {
    if (String(values[field]).trim().length > max) errors[field] = `Use at most ${max} characters.`;
  }
  const year = values.graduation_year.trim();
  if (year && (!/^\d{4}$/.test(year) || Number(year) < 1980 || Number(year) > 2100)) errors.graduation_year = 'Enter a four-digit year.';
  const hours = values.weekly_learning_hours.trim();
  if (hours && (!/^\d+$/.test(hours) || Number(hours) < 1 || Number(hours) > 168)) errors.weekly_learning_hours = 'Enter a whole number from 1 to 168.';
  return errors;
}

const blank = (value: string) => value.trim() === '' ? null : value.trim();
/** Profile payload. Details that do not apply to the chosen learner type are cleared, not kept. */
export function learnerDraft(values: LearnerValues): ProfileDraft {
  const type = values.learner_type || null;
  const draft: ProfileDraft = {
    learner_type: type, age_band: (blank(values.age_band) as ProfileDraft['age_band']) ?? null,
    preferred_language: (blank(values.preferred_language) as ProfileDraft['preferred_language']) ?? null,
    education_level: type === 'college' ? 'College or university' : type === 'school' ? 'School' : type === 'self' ? 'Independent learner' : null,
    learning_interests: values.learning_interests.length ? values.learning_interests : null,
    learning_goal: blank(values.learning_goal), target_role: blank(values.target_role), experience_level: blank(values.experience_level),
    preferred_learning_style: blank(values.preferred_learning_style),
    weekly_learning_hours: values.weekly_learning_hours.trim() ? Number(values.weekly_learning_hours) : null, bio: blank(values.bio),
  };
  for (const field of COLLEGE_FIELDS) {
    if (field === 'graduation_year') draft.graduation_year = type === 'college' && values.graduation_year.trim() ? Number(values.graduation_year) : null;
    else draft[field] = type === 'college' ? blank(values[field]) : null;
  }
  for (const field of SCHOOL_FIELDS) {
    if (field === 'subjects') draft.subjects = type === 'school' && values.subjects.length ? values.subjects : null;
    else draft[field] = type === 'school' ? blank(values[field]) : null;
  }
  return draft;
}

export function learnerResumeStep(values: LearnerValues) {
  const errors = validateLearner(values, 'all');
  for (const [step, fields] of [[0, ['learner_type', 'age_band', 'preferred_language']], [1, ['institution', 'qualification', 'field_of_study', 'current_year', 'grade_level']], [2, ['learning_interests', 'learning_goal']]] as const) {
    if (fields.some(field => errors[field as keyof LearnerValues])) return step;
  }
  return 3;
}

export function addTag(list: string[], value: string, max = 20) {
  const item = value.trim().slice(0, 60);
  if (!item || list.length >= max || list.some(existing => existing.toLowerCase() === item.toLowerCase())) return list;
  return [...list, item];
}

export async function persistLearner(values: LearnerValues, complete: boolean, isCurrent: () => boolean = () => true) {
  if (Object.keys(validateLearner(values, complete ? 'all' : undefined)).length) throw new Error('Please check your input.');
  await studentApi.saveProfileDraft(learnerDraft(values));
  if (!isCurrent()) throw new Error('Your session changed. Please sign in again.');
  if (complete) {
    const profile = await studentApi.completeProfile();
    if (profile?.onboarding_status !== 'completed') throw new Error('Your profile is not completed yet. Please try again.');
    return profile;
  }
  return null;
}
