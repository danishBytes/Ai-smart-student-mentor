import { apiRequest } from './api';
import { request } from './http';

const root = '/api/v1';
const write = <T>(path: string, method: string, body?: unknown) =>
  apiRequest<T>(root + path, { method, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
const get = <T>(path: string) => apiRequest<T>(root + path);

export type LearnerType = 'college' | 'school' | 'self';
export type VerificationStatus = 'pending' | 'verified' | 'rejected';
export const DOCUMENT_TYPES = {
  id_card: 'Student ID card', enrolment_letter: 'Enrolment or bonafide letter', marksheet: 'Marksheet',
  transcript: 'Transcript', fee_receipt: 'Fee receipt', other: 'Other academic document',
} as const;
export type DocumentType = keyof typeof DOCUMENT_TYPES;
export interface AcademicDocument {
  id: string; document_type: DocumentType; title: string; original_filename: string; content_type: string;
  size_bytes: number; status: VerificationStatus; review_reason: string | null; reviewed_at: string | null; created_at: string;
}
export interface StaffDocument extends AcademicDocument {
  user_id: string; student_name: string; student_email: string | null; institution: string | null; enrollment_number: string | null;
}
export interface InstitutionRequest {
  user_id: string; student_name: string; student_email: string | null; institution: string | null; enrollment_number: string | null;
  course: string | null; branch: string | null; current_year: string | null; semester: string | null; graduation_year: number | null;
  status: VerificationStatus; reason: string | null; documents: number;
}
export interface StaffAccount {
  id: string; full_name: string; username: string | null; email: string | null; role: 'faculty' | 'admin' | 'super_admin';
  is_active: boolean; must_change_password: boolean; permissions: string[] | null; last_login_at: string | null; created_at: string;
}
export interface ContactMessage {
  id: string; name: string; email: string; topic: string; subject: string; message: string;
  status: 'new' | 'in_progress' | 'closed'; staff_note: string | null; created_at: string;
}
export interface PlatformOverview {
  accounts_by_role: Record<string, number>; learners_by_type: Record<string, number>; staff_without_username: number;
  staff_pending_password_change: number; pending_documents: number; pending_institution_requests: number;
  minors_awaiting_guardian: number; new_contact_messages: number; security_last_24h: Record<string, number>; database: string;
}

export const learnerApi = {
  documents: () => get<AcademicDocument[]>('/users/me/academic-documents'),
  upload: (form: FormData) => apiRequest<AcademicDocument>(root + '/users/me/academic-documents', { method: 'POST', body: form }),
  withdraw: (id: string) => write<null>(`/users/me/academic-documents/${id}`, 'DELETE'),
  requestInstitution: () => write<{ institution_status: string }>('/users/me/institution-association', 'POST'),
  requestGuardian: (guardian_email: string) => write<{ message: string }>('/users/me/guardian-consent', 'POST', { guardian_email }),
};

export const staffReviewApi = {
  documents: (status: VerificationStatus = 'pending') => get<StaffDocument[]>(`/staff/academic-documents?status=${status}`),
  reviewDocument: (id: string, decision: 'verified' | 'rejected', reason?: string) =>
    write<AcademicDocument>(`/staff/academic-documents/${id}/review`, 'POST', { decision, reason: reason || null }),
  institutionRequests: (status: VerificationStatus = 'pending') => get<InstitutionRequest[]>(`/staff/institution-requests?status=${status}`),
  reviewInstitution: (userId: string, decision: 'verified' | 'rejected', reason?: string) =>
    write<{ institution_status: string }>(`/staff/institution-requests/${userId}/review`, 'POST', { decision, reason: reason || null }),
};

export const staffAccountsApi = {
  list: () => get<StaffAccount[]>('/staff-accounts'),
  permissions: () => get<{ name: string; description: string }[]>('/staff-accounts/permissions'),
  create: (body: { full_name: string; username: string; role: 'admin' | 'faculty'; email?: string | null; permissions?: string[] | null }) =>
    write<{ account: StaffAccount; temporary_password: string }>('/staff-accounts', 'POST', body),
  update: (id: string, body: Partial<{ full_name: string; username: string; is_active: boolean; role: 'admin' | 'faculty'; permissions: string[] | null }>) =>
    write<StaffAccount>(`/staff-accounts/${id}`, 'PATCH', body),
  resetPassword: (id: string) => write<{ temporary_password: string; message: string }>(`/staff-accounts/${id}/reset-password`, 'POST'),
  overview: () => get<PlatformOverview>('/super-admin/overview'),
  contactMessages: (status?: ContactMessage['status']) => get<ContactMessage[]>('/admin/contact-messages' + (status ? `?status=${status}` : '')),
  updateContact: (id: string, status: ContactMessage['status'], staff_note: string | null) =>
    write<{ status: string }>(`/admin/contact-messages/${id}`, 'PATCH', { status, staff_note }),
};

/** Public endpoints that need no session. */
export const publicApi = {
  contact: (body: { name: string; email: string; topic: string; subject: string; message: string; website?: string }) =>
    request<{ message: string }>(root + '/contact', { method: 'POST', body: JSON.stringify(body) }),
  guardianDetails: (token: string) =>
    request<{ learner_first_name: string; learner_type: LearnerType | null; age_band: string | null }>(root + '/guardian-consent/details', { method: 'POST', body: JSON.stringify({ token }) }),
  guardianDecision: (token: string, decision: boolean, confirm_relationship: boolean) =>
    request<{ guardian_consent_status: string }>(root + '/guardian-consent/decision', { method: 'POST', body: JSON.stringify({ token, decision, confirm_relationship }) }),
};
