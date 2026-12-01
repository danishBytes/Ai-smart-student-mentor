// Response shapes from backend/app/schemas and the roadmap/mentor renderers.
export type Decimal = string | number;
export interface Profile {
  user_id: string; qualification: string | null; current_year: string | null;
  experience_level: string | null; bio: string | null; preferred_learning_style: string | null;
  profile_completed_at: string | null;
  id: string; education_level: string | null; institution: string | null;
  field_of_study: string | null; target_role: string | null; learning_goal: string | null;
  weekly_learning_hours: number | null; onboarding_status: string;
  // Learner categories. Optional so older API responses and fixtures still type-check.
  learner_type?: 'college' | 'school' | 'self' | null; age_band?: 'under_13' | '13_15' | '16_17' | '18_plus' | null;
  preferred_language?: 'en' | 'hinglish' | 'hi' | null; school_name?: string | null; grade_level?: string | null;
  subjects?: string[] | null; learning_interests?: string[] | null; enrollment_number?: string | null;
  semester?: string | null; graduation_year?: number | null;
  // Decided by staff or the guardian; read-only for the learner.
  institution_status?: 'not_submitted' | 'pending' | 'verified' | 'rejected'; institution_status_reason?: string | null;
  institution_reviewed_at?: string | null; guardian_consent_status?: 'not_required' | 'pending' | 'confirmed';
  guardian_email?: string | null; guardian_consented_at?: string | null;
}
type ReadOnlyProfileField = 'institution_status' | 'institution_status_reason' | 'institution_reviewed_at' | 'guardian_consent_status' | 'guardian_email' | 'guardian_consented_at';
export type ProfileDraft = Partial<Omit<Profile, 'id' | 'user_id' | 'onboarding_status' | 'profile_completed_at' | ReadOnlyProfileField>>;
export interface Skill {
  rubric_version?: number; proficiency_explanation?: string[];
  skill_id: string; skill_name: string; required_level: number; measured_level: number | null;
  gap: number | null; status: string; evidence_status: string;
  evidence: { evidence_id: string | null; attempt_id: string; question_count: number; disposition: string }[];
}
export interface CatalogCareer { id: string; name: string; slug: string; description: string | null; is_active: boolean }
export interface CareerRequirement { id: string; career_role_id: string; skill_id: string; required_level: number; importance_weight: Decimal }
export interface CareerDetail extends CatalogCareer { requirements: CareerRequirement[] }
export interface CatalogSkill { id: string; name: string; slug: string; category: string; description: string | null; is_active: boolean }
export interface Gaps {
  status: string; target_role: string | null; career?: CatalogCareer | null;
  summary: { total_skills: number; requirement_met: number; skill_gap: number; no_assessment_evidence: number; insufficient_evidence: number };
  skills: Skill[];
}
export interface Careers {
  status: string; score_meaning: string; context_explanation: string[];
  target_role?: string | null;
  recommendations: { career_id: string; career_name: string; career_slug?: string; match_score: Decimal | null;
    confidence: string; match_explanation: string[]; recommended_next_actions: string[];
    skills_meeting_requirements?: unknown[]; skills_with_gaps?: unknown[]; skills_with_insufficient_or_missing_evidence?: unknown[] }[];
}
export interface Resource {
  id: string; title: string; description: string | null; url: string; resource_type: string;
  difficulty: string; estimated_duration_minutes: number; access: string; cost_information: string | null;
}
/** A resource from the public catalog listing, with its skills and skill categories. */
export interface CatalogResource extends Resource { skills: string[]; categories: string[] }
export interface Resources {
  status: string; guidance: string[];
  recommendations: { rank: number; resource: Resource; skill_coverage: Skill[]; explanations: string[] }[];
}
export interface ResourceProgress { percent: number; minutes_spent: number; completed_at: string | null }
export interface Milestone {
  id: string; position: number; title: string; kind: string; status: string; skills: Skill[];
  resources: (Resource & { progress: ResourceProgress })[];
  estimated_effort_minutes: number | null; remaining_effort_minutes: number | null;
  scheduled_start_week: number | null; scheduled_end_week: number | null;
  explanations: string[]; reassessment_required: boolean;
}
export interface Roadmap {
  id: string; version: number; is_active: boolean; title: string; target_role: string | null;
  status: string; created_at: string; guidance: string[]; milestones: Milestone[];
  review_on?: string | null; student_feedback?: string | null;
}
export interface Summary {
  active_roadmap: Roadmap | null; completed_resources: number; total_reported_learning_hours: number;
  total_completed_learning_hours: number; active_completed_milestones: number;
  active_total_milestones: number; active_completion_percent: number;
}
export interface Assessment { id: string; title: string; description: string | null; category: string; difficulty: string }
export interface Question { id: string; skill_id: string; question_text: string; question_type: 'single_choice' | 'true_false'; options: string[] | null; points: number }
export interface AssessmentDetail extends Assessment { questions: Question[] }
export interface Attempt { id: string; assessment_id: string; status: string; score: number; max_score: number; started_at: string; completed_at: string | null }
export interface Answer { question_id: string; submitted_answer: string | boolean }
export interface ResponseAnswer extends Answer { id: string; awarded_points: number; is_correct: boolean }
export interface Execution extends Attempt { questions: Question[]; responses: ResponseAnswer[]; draft_answers: Answer[]; draft_revision: number }
export interface QuestionReview {
  question_id: string; question_text: string; question_type: 'single_choice' | 'true_false'; options: string[] | null; skill_name: string;
  submitted_answer: string | boolean | null; correct_answer: string | boolean; is_correct: boolean; explanation: string | null;
}
export interface Result extends Attempt {
  responses: ResponseAnswer[]; evidence: { id: string; skill_id: string; measured_level: number; evidence_source: string }[];
  skill_names?: Record<string, string>; review?: QuestionReview[];
}
export interface Conversation { id: string; title: string; created_at: string; updated_at: string }
export interface Message {
  id: string; role: string; content: string; created_at: string;
  citations: { id: string; title: string; origin: string; text: string; version: number; label?: string }[];
}
