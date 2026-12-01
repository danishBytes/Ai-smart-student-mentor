import type { Profile, ProfileDraft } from './student-types';
import { studentApi } from './student-api';

export const fields = [
  { name: 'education_level', label: 'Education level', step: 0, max: 50, required: true, hint: 'For example, undergraduate or postgraduate' },
  { name: 'qualification', label: 'Qualification', step: 0, max: 100 },
  { name: 'institution', label: 'Institution', step: 0, max: 255 },
  { name: 'field_of_study', label: 'Field of study', step: 0, max: 150 },
  { name: 'current_year', label: 'Current year', step: 0, max: 30 },
  { name: 'experience_level', label: 'Experience level', step: 1, max: 50, required: true, hint: 'For example, beginner, intermediate or experienced' },
  { name: 'bio', label: 'About you', step: 1, max: 2000, multiline: true },
  { name: 'target_role', label: 'Target role', step: 2, max: 150, required: true },
  { name: 'learning_goal', label: 'Learning goal', step: 2, max: 2000, required: true, multiline: true },
  { name: 'preferred_learning_style', label: 'Preferred learning style', step: 3, max: 50, hint: 'For example, reading, video or hands-on practice' },
  { name: 'weekly_learning_hours', label: 'Weekly learning hours', step: 3 },
] as const;
export type Field = typeof fields[number]['name'];
export type OnboardingValues = Record<Field, string>;
export type FieldErrors = Partial<Record<Field, string>>;
export function profileValues(profile: Profile | null): OnboardingValues {
  return Object.fromEntries(fields.map(({ name }) => [name, String(profile?.[name] ?? '')])) as OnboardingValues;
}
export function validateOnboarding(values: OnboardingValues, requiredStep?: number | 'all'): FieldErrors {
  const errors: FieldErrors = {};
  for (const field of fields) {
    const value = values[field.name].trim();
    if ('required' in field && field.required && (requiredStep === 'all' || requiredStep === field.step) && !value) errors[field.name] = `${field.label} is required.`;
    if ('max' in field && value.length > field.max) errors[field.name] = `Use at most ${field.max} characters.`;
    if (field.name === 'weekly_learning_hours' && value && (!/^\d+$/.test(value) || Number(value) < 1 || Number(value) > 168)) errors[field.name] = 'Enter a whole number from 1 to 168.';
  }
  return errors;
}
export function draftValues(values: OnboardingValues): ProfileDraft {
  return Object.fromEntries(fields.map(({ name }) => [name, values[name].trim() === '' ? null : name === 'weekly_learning_hours' ? Number(values[name]) : values[name].trim()])) as ProfileDraft;
}
export function resumeStep(values: OnboardingValues) {
  const errors = validateOnboarding(values, 'all');
  return fields.find(field => errors[field.name])?.step ?? 3;
}
export async function persistOnboarding(values: OnboardingValues, complete: boolean, isCurrent: () => boolean = () => true) {
  if (Object.keys(validateOnboarding(values, complete ? 'all' : undefined)).length) throw new Error('Please check your input.');
  await studentApi.saveProfileDraft(draftValues(values));
  if (!isCurrent()) throw new Error('Your session changed. Please sign in again.');
  if (complete) {
    const profile = await studentApi.completeProfile();
    if (profile?.onboarding_status !== 'completed') throw new Error('Your profile is not completed yet. Please try again.');
  }
}
