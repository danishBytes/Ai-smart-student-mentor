import { apiRequest, ApiError } from './api';
import type { AuthUser } from './auth';
import type { Profile, Gaps, Careers, Resources, Summary, Roadmap, Assessment, AssessmentDetail, Attempt, Execution, Answer, Result, ResourceProgress, Conversation, Message } from './student-types';

const root = '/api/v1';
async function get<T>(path: string): Promise<T> {
  const data = await apiRequest<T>(root + path);
  if (data === null || data === undefined) throw new Error('The server returned an empty response. Please try again.');
  return data;
}
const write = <T>(path: string, method: string, body?: unknown) => apiRequest<T>(root + path, { method, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
// Catalogs and histories are paginated on the server; do not silently truncate them.
async function all<T>(path: string): Promise<T[]> {
  const rows: T[] = [];
  for (let offset = 0; ; offset += 100) {
    const page = await get<T[]>(`${path}?limit=100&offset=${offset}`);
    rows.push(...page);
    if (page.length < 100) return rows;
  }
}
export type MentorDataProcessing = { mode: 'none' | 'local' | 'cloud'; trains_on_content: boolean; adults_only: boolean; processors: { name: string; location: string; trains_on_content: boolean; adults_only: boolean; terms_url: string; roles: string[] }[] };

export const studentApi = {
  me: () => get<AuthUser>('/users/me'),
  updateName: (full_name: string) => write<AuthUser>('/users/me', 'PATCH', { full_name }),
  saveProfileDraft: (draft: import('./student-types').ProfileDraft) => write<Profile>('/users/me/profile/draft', 'PUT', draft),
  completeProfile: () => write<Profile>('/users/me/profile/complete', 'POST'),
  profile: async (): Promise<Profile | null> => {
    try { return await get<Profile>('/users/me/profile'); }
    catch (error) { if (error instanceof ApiError && error.status === 404) return null; throw error; }
  },
  setTargetRole: (target_role: string) => write<Profile>('/users/me/profile', 'PATCH', { target_role }),
  careerCatalog: () => all<import('./student-types').CatalogCareer>('/careers'),
  career: (id: string) => get<import('./student-types').CareerDetail>(`/careers/${id}`),
  skillCatalog: () => all<import('./student-types').CatalogSkill>('/skills'),
  gaps: () => get<Gaps>('/intelligence/skill-gaps'),
  careers: () => get<Careers>('/intelligence/career-recommendations'),
  resources: () => get<Resources>('/intelligence/learning-resources'),
  resourceCatalog: () => all<import('./student-types').Resource>('/learning-resources'),
  publicCatalog: () => get<{ categories: string[]; resources: import('./student-types').CatalogResource[] }>('/public/catalog'),
  mentorStatus: () => get<{ configured: boolean; ready: boolean; engine?: 'ok' | 'unchecked' | 'unreachable' | 'model_missing' | 'error' | 'not_configured'; model?: string | null; model_state?: 'loaded' | 'cold' | 'loading' | null; provider?: string | null; age_restricted?: boolean; data_processing?: MentorDataProcessing; active_documents: number; indexed_documents: number; message: string }>('/mentor/status'),
  summary: () => get<Summary>('/learning-progress/summary'),
  roadmap: () => apiRequest<Roadmap | null>(root + '/learning-progress/roadmaps/active'),
  history: () => all<Roadmap>('/learning-progress/roadmaps/history'),
  generateRoadmap: () => write<Roadmap>('/learning-progress/roadmaps', 'POST'),
  milestone: (id: string, status: 'in_progress' | 'completed') => write<Roadmap>(`/learning-progress/milestones/${id}`, 'PATCH', { status }),
  progress: (milestone: string, resource: string, percent: number, minutes_spent: number) => write<ResourceProgress>(`/learning-progress/milestones/${milestone}/resources/${resource}`, 'PUT', { percent, minutes_spent }),
  complete: (milestone: string, resource: string, minutes_spent: number) => write<ResourceProgress>(`/learning-progress/milestones/${milestone}/resources/${resource}/complete`, 'POST', { minutes_spent }),
  assessments: () => all<Assessment>('/assessments'),
  assessment: (id: string) => get<AssessmentDetail>(`/assessments/${id}`),
  attempts: () => all<Attempt>('/users/me/assessment-attempts'),
  start: (id: string) => write<Execution>(`/assessments/${id}/attempts`, 'POST'),
  attempt: (id: string) => get<Execution>(`/users/me/assessment-attempts/${id}`),
  saveAnswers: (id: string, answers: Answer[], revision: number) => write<Execution>(`/users/me/assessment-attempts/${id}/draft`, 'PUT', { answers, revision }),
  submit: (id: string, answers: Answer[]) => write<Result>(`/users/me/assessment-attempts/${id}/submit`, 'POST', { answers }),
  result: (id: string) => get<Result>(`/users/me/assessment-attempts/${id}/result`),
  conversations: () => all<Conversation>('/mentor/conversations'),
  newConversation: (title: string) => write<Conversation>('/mentor/conversations', 'POST', { title }),
  messages: (id: string) => all<Message>(`/mentor/conversations/${id}/messages`),
  // Omitting the language uses the learner's preferred language from their profile.
  send: (id: string, content: string, language?: 'en' | 'hi' | 'hinglish') => write<Message>(`/mentor/conversations/${id}/messages`, 'POST', language ? { content, language } : { content }),
};

import { friendlyMentorMessage } from './plain-language';
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 0 || error.status === 503) return friendlyMentorMessage(error.message); // Unreachable server / outdated database / Mentor offline.
    const prefix: Record<number, string> = { 401: 'Your session has expired. Sign in again.', 403: 'You do not have access to this student feature.', 404: 'This record could not be found.', 422: 'Please check your input.', 429: 'Too many requests. Please wait before trying again.' };
    return `${prefix[error.status] ?? 'Something went wrong.'} ${friendlyMentorMessage(error.message)}`;
  }
  return error instanceof Error ? error.message : 'Unable to connect. Please try again.';
}
export function safeUrl(value: string): string | undefined {
  try { const url = new URL(value); return ['https:', 'http:'].includes(url.protocol) ? url.href : undefined; }
  catch { return undefined; }
}
// The backend maps a target role to a career by exact normalized slug OR display name
// (skill_gap_service.match_career). A name that normalizes to a valid key (letters, digits,
// hyphens) is therefore a valid target; a name with other punctuation needs the slug.
export function targetValue(career: { name: string; slug: string }): string {
  return /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(career.name.trim().toLowerCase().replace(/[\s_-]+/g, '-')) ? career.name : career.slug;
}
