import { apiRequest, ApiError } from './api';
import { getSession, refreshSession } from './auth';

const root = '/api/v1';
const write = <T>(path: string, method: string, body?: unknown) =>
  apiRequest<T>(root + path, { method, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
const get = <T>(path: string) => apiRequest<T>(root + path);

export type ConsentPurpose = 'academic_records' | 'kiosk_session' | 'share_with_mentor';
export interface Consent { purpose: ConsentPurpose; description: string; granted: boolean; notice_version: string; recorded_at: string | null; channel: string | null }
export interface AcademicAssessment { name: string; type: string; score: number; max_score: number; percent: number; assessed_on: string; source: string }
export interface AcademicSubject {
  subject_id: string; code: string; name: string; programme: string | null; semester: number | null;
  status: 'needs_attention' | 'strength' | 'on_track' | 'insufficient_evidence' | 'no_assessment_records';
  /** All flags (kept for compatibility). performance_flags drive status; context_flags never change a score. */
  flags: string[]; performance_flags: string[]; context_flags: string[];
  attendance_status: 'low' | 'ok' | 'no_records'; enrolled_terms: string[];
  percent: number | null; assessment_count: number; trend: string; trend_change_points: number | null;
  attendance_percent: number | null; attendance_sessions: number | null; assessments: AcademicAssessment[]; evidence: string[];
}
export interface Provenance { source: string; label: string; records: number; last_synced_at: string; references: string[] }
export interface AcademicSummary {
  status: 'ready' | 'no_records' | 'consent_required'; rules: Record<string, string>; subjects: AcademicSubject[];
  strengths: string[]; needs_attention: string[]; overall_percent: number | null; provenance: Provenance[];
  overall_method?: 'unweighted_mean_of_subject_percentages'; overall_subject_count?: number;
  data_notes: string[]; synthetic_data_available?: boolean;
}
export interface ShareLink { id: string; created_at: string; expires_at: string; revoked_at: string | null; channel: string; access_count: number; last_accessed_at: string | null; status: 'active' | 'expired' | 'revoked' }
export interface CreatedShareLink extends ShareLink { url: string; qr_svg: string; notice: string }
export interface Referral {
  id: string; category: string; message: string; status: 'open' | 'in_review' | 'closed'; share_progress_report: boolean;
  preferred_contact: string | null; created_at: string; updated_at: string; closed_at: string | null; staff_note: string | null;
  assigned: boolean; safety_notice?: string;
  student?: { id: string; full_name: string; email: string; field_of_study: string | null; institution: string | null }; assigned_to_me?: boolean | null;
  department?: { id: string; code: string; name: string } | null;
}
export interface BriefMilestone { position: number; title: string; kind: string; status: string; skills: string[]; resources: { title: string; url: string; percent: number }[]; estimated_effort_minutes: number | null; scheduled_weeks: (number | null)[]; why: string[] }
export interface ProgressReport {
  report_version: string; generated_at: string; audience: string;
  reference: { plan_reference: string | null; student_name: string | null; programme: string | null; target_role: string | null; plan_version: number | null; plan_title: string | null; plan_created_on: string | null; review_on: string | null; student_feedback: string | null };
  baseline: { plan_created_on: string | null; academic_baseline: { subject: string; percent: number | null; assessments: number }[]; note: string };
  completion: { completed: BriefMilestone[]; partially_completed: BriefMilestone[]; pending: BriefMilestone[]; total: number };
  verified_academic: { summary: AcademicSummary & { note?: string }; comparison: null | { baseline_on: string; note: string; subjects: { code: string; name: string; status: string; baseline_percent: number | null; review_percent: number | null; change_points: number | null; compared_types: string[] }[] } };
  assessment_evidence: { status: string; target_role: string | null; skills: { skill: string; required_level: number; measured_level: number | null; gap: number | null; status: string }[]; recent_attempts: { assessment: string; score: number; max_score: number; completed_on: string }[] };
  self_reported: { completed_resources: number; resources_in_progress: number; reported_minutes: number; note: string };
  strengths: string[]; remaining_gaps: string[]; recommendations: { next_actions: string[]; note: string }; sharing: string;
}

export interface DeclaredSkill { name: string; self_assessed_level: 'beginner' | 'intermediate' | 'advanced' | null }
export interface Project { title: string; description: string | null; role: string | null; url: string | null; skills: string[] }
export interface Portfolio {
  technical_skills: DeclaredSkill[]; projects: Project[]; portfolio_links: { label: string; url: string }[];
  learning_interests: string[]; target_roles: string[]; primary_target_role?: string | null; note?: string;
}
export interface ComparedSkill { skill_id: string; skill: string; required_level: number; measured_level: number | null; gap: number | null; status: string; importance_weight: number; declared_by_student: boolean; self_assessed_level: string | null }
export interface CareerComparison {
  rule_version: string; note: string; shared_skills: string[]; unmatched_target_roles: string[]; evidence_max_age_days: number;
  roles: { career_id: string; name: string; slug: string; status: string; explanation: string[]; skills: ComparedSkill[]; summary: Record<'total_skills' | 'requirement_met' | 'skill_gap' | 'no_assessment_evidence' | 'insufficient_evidence', number> }[];
}
export interface InstitutionPublic { name: string; short_name: string | null; support_contact: string | null; privacy_contact: string | null; kiosk_idle_seconds: number }

export const campusApi = {
  consents: () => get<Consent[]>('/users/me/consents'),
  setConsent: (purpose: ConsentPurpose, granted: boolean, channel: 'web' | 'kiosk' = 'web') =>
    write<Consent[]>(`/users/me/consents/${purpose}`, 'PUT', { granted, channel }),
  academic: () => get<AcademicSummary>('/academic/me/summary'),
  loadDemoRecords: () => write<unknown>('/academic/me/demo-records', 'POST'),
  report: () => get<ProgressReport>('/reports/me/progress'),
  setReview: (review_on: string | null, student_feedback: string | null) =>
    write<unknown>('/learning-progress/roadmaps/active/review', 'PUT', { review_on, student_feedback }),
  shareLinks: () => get<ShareLink[]>('/learning-progress/share-links'),
  createShareLink: (minutes: number, channel: 'web' | 'kiosk' = 'web') =>
    write<CreatedShareLink>('/learning-progress/share-links', 'POST', { minutes, channel }),
  revokeShareLink: (id: string) => write<ShareLink>(`/learning-progress/share-links/${id}`, 'DELETE'),
  referrals: () => get<Referral[]>('/referrals/me'),
  createReferral: (body: { category: string; message: string; share_progress_report: boolean; preferred_contact: string | null }) =>
    write<Referral>('/referrals', 'POST', body),
  portfolio: () => get<Portfolio>('/users/me/portfolio'),
  savePortfolio: (body: Omit<Portfolio, 'primary_target_role' | 'note'>) => write<Portfolio>('/users/me/portfolio', 'PUT', body),
  careerComparison: (careerIds: string[] = []) =>
    get<CareerComparison>('/intelligence/career-comparison' + (careerIds.length ? '?' + careerIds.map(id => `career_ids=${encodeURIComponent(id)}`).join('&') : '')),
  deleteAccount: (confirmation: string, password: string | null) => write<void>('/users/me/delete-account', 'POST', { confirmation, password }),
};

/** Public institution configuration (no authentication). */
export async function institution(): Promise<InstitutionPublic> {
  const response = await fetch(`${apiBase()}${root}/institution`);
  if (!response.ok) throw await failure(response);
  return response.json();
}

function apiBase() {
  const base = process.env.NEXT_PUBLIC_API_URL;
  if (!base) throw new Error('API URL is not configured');
  return base.replace(/\/$/, '');
}
function save(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = Object.assign(document.createElement('a'), { href: url, download: filename });
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
async function failure(response: Response) {
  const data = await response.json().catch(() => null);
  return new ApiError(typeof data?.detail === 'string' ? data.detail : `API Error: ${response.status}`, response.status, data);
}
/** Authenticated binary download with one token refresh, mirroring apiRequest. */
export async function downloadReport(filename = 'trialshopy-progress-report.pdf') {
  const send = (token?: string) => fetch(`${apiBase()}${root}/reports/me/progress.pdf`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  let response = await send(getSession()?.access_token);
  if (response.status === 401) {
    const renewed = await refreshSession();
    if (renewed) response = await send(renewed.access_token);
  }
  if (!response.ok) throw await failure(response);
  save(await response.blob(), filename);
}
/** Download everything Trialshopy stores about the signed-in student as JSON. */
export async function downloadMyData() {
  const send = (token?: string) => fetch(`${apiBase()}${root}/users/me/export`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  let response = await send(getSession()?.access_token);
  if (response.status === 401) {
    const renewed = await refreshSession();
    if (renewed) response = await send(renewed.access_token);
  }
  if (!response.ok) throw await failure(response);
  save(await response.blob(), 'trialshopy-my-data.json');
}
/** Public, token-based calls for the shared roadmap page. The token is sent in the body, never the URL. */
export async function sharedRoadmap<T>(token: string): Promise<T> {
  const response = await fetch(`${apiBase()}${root}/shared/roadmap`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token }) });
  if (!response.ok) throw await failure(response);
  return response.json();
}
export async function downloadSharedRoadmap(token: string) {
  const response = await fetch(`${apiBase()}${root}/shared/roadmap/pdf`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token }) });
  if (!response.ok) throw await failure(response);
  save(await response.blob(), 'trialshopy-roadmap.pdf');
}
/** Authenticated download of any protected file (for example an academic evidence document). */
export async function downloadAuthenticated(path: string, filename: string) {
  const send = (token?: string) => fetch(apiBase() + root + path, { headers: token ? { Authorization: 'Bearer ' + token } : {} });
  let response = await send(getSession()?.access_token);
  if (response.status === 401) {
    const renewed = await refreshSession();
    if (renewed) response = await send(renewed.access_token);
  }
  if (!response.ok) throw await failure(response);
  save(await response.blob(), filename);
}
