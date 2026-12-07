export type WorkMode = "remote" | "hybrid" | "onsite" | null;

export interface JobItem {
  id: number;
  title: string;
  company: string | null;
  location: string | null;
  work_mode: WorkMode;
  contract_type: string | null;
  seniority: string | null;
  salary_min: number | null;
  salary_max: number | null;
  salary_currency: string | null;
  salary_period: string | null;
  salary_text: string | null;
  posted_at: string | null;
  discovered_at: string;
  last_checked_at: string | null;
  source_key: string;
  source: string;
  via: string | null;
  url: string;
  apply_url: string | null;
  status: "active" | "expired" | "unknown";
  is_republished: boolean;
  data_quality: "full" | "partial";
  tags: string[];
  summary: string | null;
  posted_at_precision: string | null;
  also_found_in: { source: string; url: string }[];
  score: number;
  rule_score: number;
  ai_score: number | null;
  is_new: boolean;
  match_status: string;
  excluded: boolean;
  excluded_reason: string | null;
  confidence: string | null;
}

export interface Dimension {
  label: string;
  score: number | null;
  weight: number;
  detail: string;
}

export interface Requirement {
  text: string;
  type: string;
  status: "met" | "partial" | "unmet" | "unknown";
  evidence: string;
}

export interface JobDetail extends JobItem {
  description: string | null;
  breakdown: Record<string, Dimension>;
  explanation: string | null;
  score_history: { at: string; score: number; reason: string }[];
  application_id: number | null;
  previous_posting?: { id: number; discovered_at: string; url: string; status: string } | null;
  analysis: {
    requirements: Requirement[];
    missing_skills: { skill: string; type: string }[];
    positives: string[];
    difficulties: string[];
    confidence: string;
    coverage: number;
    resume_keywords: { keyword: string; action: string }[];
    ai?: {
      score: number;
      requirements: Requirement[];
      positives: string[];
      difficulties: string[];
      missing_skills: string[];
      resume_keywords: string[];
    };
    ai_error?: string;
  };
}

export interface Profile {
  full_name: string | null;
  current_title: string | null;
  desired_titles: string[];
  area: string | null;
  seniority: string | null;
  years_experience: number | null;
  education: { course?: string; institution?: string; description?: string; end?: string }[];
  education_level: string | null;
  courses: string[];
  certifications: string[];
  experiences: { title?: string; company?: string; start?: string; end?: string; description?: string }[];
  activities: string[];
  technical_skills: string[];
  soft_skills: string[];
  languages: { name: string; level: string }[];
  tools: string[];
  summary: string | null;
  salary_min: number | null;
  salary_ideal: number | null;
  salary_currency: string;
  work_modes: string[];
  city: string | null;
  state: string | null;
  country: string | null;
  max_commute_km: number | null;
  travel_available: boolean;
  relocation_available: boolean;
  contract_types: string[];
  keywords_required: string[];
  keywords_desired: string[];
  keywords_excluded: string[];
}

export interface SearchProfile {
  id: number;
  name: string;
  is_active: boolean;
  titles: string[];
  keywords: string[];
  locations: string[];
  remote_only: boolean;
  international: boolean;
  companies: string[];
  source_keys: string[];
  max_queries_per_source: number;
  schedule_type: "interval" | "times" | "manual";
  interval_minutes: number;
  schedule_times: string[];
  last_run_at: string | null;
  next_run_at: string | null;
}

export interface SearchRun {
  id: number;
  search_profile_id: number | null;
  trigger: string;
  status: "running" | "success" | "partial" | "failed";
  started_at: string;
  finished_at: string | null;
  params: Record<string, unknown>;
  total_fetched: number;
  total_new: number;
  total_duplicates: number;
  total_matched: number;
  errors: { source: string; message: string }[];
}

export interface Source {
  key: string;
  name: string;
  kind: string;
  region: string;
  requires_credentials: boolean;
  credential_provider: string | null;
  paid: string | null;
  description: string;
  terms_note: string;
  enabled: boolean;
  configured: boolean;
  config_message: string | null;
  status: string;
  last_run_at: string | null;
  last_error: string | null;
  config: Record<string, unknown>;
  user_daily_quota: number | null;
  daily_quota: number | null;
  queries_24h: number;
  errors_24h: number;
  provider_only: boolean;
  default_companies: string[];
}
