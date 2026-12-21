export type RegionType = "EU" | "NA" | "REMOTE" | "OTHER";
export type ModalityType = "remote" | "hybrid" | "onsite";
export type SeniorityType = "intern" | "new_grad" | "junior" | "coop";
export type ApplicationStatus =
  | "saved"
  | "preparing"
  | "applied"
  | "interview"
  | "offer"
  | "rejected";

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_demo: boolean;
  is_email_verified?: boolean;
  created_at: string;
}

export interface AuthResponse {
  user: User;
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface RegisterResponse {
  user: User;
  verification_required: boolean;
  access_token: string | null;
  refresh_token: string | null;
  token_type: string;
}

export interface CandidateProfile {
  id: string;
  user_id: string;
  skills: string[];
  target_roles: string[];
  target_regions: string[];
  work_authorizations: string[];
  spoken_languages: string[];
  preferred_modalities: string[];
  experience_level: string;
  sanitized_cv_text: string | null;
  structured_cv: {
    extracted_skills?: string[];
    pii_scrubbed?: boolean;
  } | null;
  cv_version_hash: string | null;
  embedding_provider: string | null;
  updated_at: string;
}

export interface ProfileUpdatePayload {
  skills?: string[];
  target_roles?: string[];
  target_regions?: string[];
  work_authorizations?: string[];
  spoken_languages?: string[];
  preferred_modalities?: string[];
  experience_level?: string;
}

export interface GapAnalysisOutput {
  language: string;
  strengths: string[];
  critical_gaps: string[];
  nice_to_have_gaps: string[];
  action_plan: string[];
  summary: string;
}

export interface JobMatchSummary {
  total_score: number;
  skill_score: number;
  semantic_score: number;
  matched_skills: string[];
  missing_required: string[];
  missing_nice_to_have: string[];
  fit_warnings: string[];
  gap_analysis: GapAnalysisOutput | null;
  computed_at: string | null;
}

export interface JobOffer {
  id: string;
  created_by_user_id: string | null;
  source: string;
  external_id: string | null;
  dedup_hash: string;
  url: string | null;
  title: string;
  company: string;
  location: string;
  region: string;
  country_code: string | null;
  modality: string;
  seniority: string;
  languages_required: string[];
  requires_local_work_auth: boolean;
  description_raw: string;
  parsed_requirements: {
    required_skills?: string[];
    nice_to_have_skills?: string[];
  } | null;
  deadline_at: string | null;
  published_at: string | null;
  is_active: boolean;
  created_at: string;
  match: JobMatchSummary | null;
}

export interface JobListResponse {
  items: JobOffer[];
  total: number;
  page: number;
  page_size: number;
}

export interface JobImportPayload {
  url?: string;
  raw_text?: string;
  title?: string;
  company?: string;
  location?: string;
  deadline_at?: string;
}

export interface ApplicationEvent {
  id: string;
  application_id: string;
  event_type: string;
  old_status: string | null;
  new_status: string | null;
  note: string | null;
  created_at: string;
}

export interface ApplicationJobSummary {
  id: string;
  title: string;
  company: string;
  location: string;
  region: string;
  modality: string;
  seniority: string;
  url: string | null;
}

export interface Application {
  id: string;
  user_id: string;
  job_id: string;
  status: ApplicationStatus;
  priority: number;
  applied_at: string | null;
  deadline_at: string | null;
  cv_version_used: string | null;
  notes: string | null;
  next_action_at: string | null;
  created_at: string;
  updated_at: string;
  job: ApplicationJobSummary;
  events: ApplicationEvent[];
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  ai_provider: string;
}
