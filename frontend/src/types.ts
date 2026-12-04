export type NavSection =
  | 'overview'
  | 'india'
  | 'dubai_finance'
  | 'feed'
  | 'finance'
  | 'consulting'
  | 'quant'
  | 'product'
  | 'fintech'
  | 'ai_business'
  | 'graduate'
  | 'international'
  | 'foreign_remote_ai'
  | 'resumes'
  | 'ats_studio'
  | 'saved'
  | 'tracker'
  | 'companies'
  | 'notifications'
  | 'analytics'
  | 'settings';

export interface User {
  id: number;
  username: string;
  email: string;
  full_name: string;
  auth_required?: boolean;
}

export interface ResumeItem {
  id: number;
  name: string;
  track: string;
  filename: string;
  file_size_bytes: number;
  is_active: boolean;
  skills: string[];
  text_preview: string;
  characters_count: number;
  matched_jobs_count: number;
  has_file: boolean;
  uploaded_at: string;
  updated_at: string;
}

export interface Job {
  id: number;
  company_id: number;
  external_job_id: string | null;
  title: string;
  company_name: string;
  company_prestige: number;
  department: string;
  industry: string;
  sub_industry: string;
  location_raw: string;
  country: string;
  city: string;
  is_india: boolean;
  is_international: boolean;
  work_mode: string;
  employment_type: string;
  official_apply_url: string;
  source_name: string;
  source_type: string;
  apply_channel?: 'official_ats' | 'external_board';
  apply_domain?: string;
  direct_company_search_url?: string;
  company_career_page_url?: string;
  posted_at: string | null;
  first_seen_at: string | null;
  last_seen_at: string | null;
  deadline_at: string | null;
  is_fresh_24h?: boolean;
  is_active: boolean;
  is_expired: boolean;
  lifecycle_status: string;
  salary_raw: string;
  experience_min_years: number | null;
  experience_max_years: number | null;
  experience_text: string;
  graduation_year_eligibility: string;
  min_qualification: string;
  required_skills: string[];
  matched_skills: string[];
  missing_skills: string[];
  recommended_resume_track: string;
  work_authorization_text: string;
  citizenship_restrictions: string;
  visa_sponsorship: string;
  relocation_supported: string;
  remote_from_india: boolean;
  eligibility_status: 'confirmed_eligible' | 'potentially_eligible' | 'likely_ineligible';
  eligibility_reason: string;
  match_score: number;
  match_tier: string;
  score_breakdown: Record<string, number>;
  why_matches: string[];
  disqualifying_factors: string[];
  is_saved: boolean;
  is_not_interested: boolean;
  personal_notes: string;
  followup_reminder_at: string | null;
  is_foreign_remote_ai?: boolean;
  ai_leverage_score?: number;
  ai_income_category?: string;
  ai_workflow_playbook?: string;
  is_dubai_uae?: boolean;
  is_dubai_finance?: boolean;
  dubai_role_category?: string;
  is_emiratisation_only?: boolean;
  description_html?: string;
  description_text?: string;
  company_info?: {
    id: number;
    name: string;
    headquarters: string;
    career_page_url: string;
    is_followed: boolean;
    india_presence: boolean;
    crm_referral_count: number;
  };
  application?: {
    id: number;
    status: string;
    applied_at: string | null;
    resume_version: string;
    followup_date: string | null;
  } | null;
  change_logs?: { id: number; change_type: string; summary: string; created_at: string }[];
  crm_referrals?: {
    lead_id: string;
    contact_name: string;
    designation: string;
    email: string;
    linkedin_url: string;
    tier: string;
    status: string;
  }[];
}

export interface CompanyJobGroup {
  company_id: number;
  company_name: string;
  industry: string;
  sub_industry: string;
  headquarters: string;
  career_page_url: string;
  is_followed: boolean;
  company_prestige: number;
  crm_referral_count: number;
  hires_from_india_policy: 'indian_firm' | 'india_office' | 'global_india_sponsor' | 'foreign_remote_ai' | 'dubai_finance_hub' | 'excluded_local_only';
  hires_from_india_reason: string;
  roles_count: number;
  india_roles_count: number;
  fresh_roles_count?: number;
  top_match_score: number;
  top_ai_leverage?: number;
  latest_seen_at: string;
  latest_posted_at?: string;
  locations_summary: string[];
  roles: Job[];
}

export interface LiveRefreshStatus {
  running: boolean;
  scope: string;
  progress_scanned: number;
  progress_total: number;
  current_source: string;
  success: number;
  errors: number;
  jobs_fetched: number;
  new_jobs: number;
  updated_jobs: number;
  expired_jobs: number;
  started_at: string | null;
  finished_at: string | null;
  last_completed_at: string | null;
  message: string;
}

export interface Company {
  id: number;
  name: string;
  slug: string;
  industry: string;
  sub_industry: string;
  headquarters: string;
  countries: string[];
  india_presence: boolean;
  india_locations: string[];
  career_page_url: string;
  ats_type: string;
  ats_config: Record<string, unknown>;
  priority: string;
  scan_interval_minutes: number;
  is_followed: boolean;
  prestige_score: number;
  graduate_programs: string[];
  overview: string;
  crm_referral_count: number;
  hires_from_india_policy?: string;
  hires_from_india_reason?: string;
  monitoring_status: string;
  last_scan_at: string | null;
  last_success_at: string | null;
  last_error: string | null;
  consecutive_failures: number;
  jobs_count: number;
  fresher_jobs_count: number;
  velocity_7d: number;
  velocity_30d: number;
  velocity_trend: string;
}

export interface ApplicationItem {
  id: number;
  job_id: number | null;
  company_name: string;
  role_title: string;
  application_url: string;
  status: string;
  applied_at: string | null;
  resume_version: string;
  referral_contact: string;
  recruiter_contact: string;
  assessment_deadline: string | null;
  interview_date: string | null;
  followup_date: string | null;
  is_followup_due: boolean;
  notes: string;
  created_at: string;
  updated_at: string;
}

export interface NotificationItem {
  id: number;
  job_id: number | null;
  priority: 'P0' | 'P1' | 'P2';
  category: string;
  title: string;
  message: string;
  channels_sent: string[];
  is_read: boolean;
  created_at: string;
}

export interface OverviewMetrics {
  total_active_opportunities: number;
  new_jobs_today: number;
  high_relevance_jobs: number;
  excellent_match_jobs: number;
  companies_monitored: number;
  live_ats_sources: number;
  active_monitors: number;
  india_opportunities: number;
  india_high_match: number;
  foreign_remote_ai_opportunities?: number;
  dubai_finance_opportunities?: number;
  dubai_finance_new_today?: number;
  international_opportunities: number;
  jobs_requiring_verification: number;
  applications_submitted: number;
  upcoming_deadlines: number;
  unread_notifications: number;
  last_scan_at: string | null;
  last_scan_status: string;
}

export interface DubaiFinanceSummary {
  total_dubai_finance_jobs: number;
  total_dubai_finance_including_emiratisation: number;
  emiratisation_filtered_count: number;
  total_all_dubai_uae_jobs: number;
  new_24h_count: number;
  new_7d_count: number;
  companies_with_openings: number;
  monitored_dubai_sources: number;
  by_category: Record<string, number>;
  last_dubai_scan_at: string | null;
  auto_fetch_interval_minutes: number;
  scheduler_running: boolean;
}

export interface CandidateProfile {
  full_name: string;
  institution: string;
  degree: string;
  branch: string;
  minor: string;
  graduation_year: number;
  cpi: number;
  experience_level: string;
  geographic_base: string;
  target_industries: string[];
  target_roles: string[];
  skills: string[];
  uploaded_resume_filename: string | null;
  uploaded_resume_preview?: string;
  weights: Record<string, number>;
  notification_threshold: number;
  max_experience_years: number;
  allow_stretch_years: number;
  international_enabled: boolean;
}

export interface NotificationSettings {
  in_app_enabled: boolean;
  telegram_enabled: boolean;
  email_enabled: boolean;
  browser_push_enabled: boolean;
  min_score_alert: number;
  p0_threshold: number;
  p1_threshold: number;
  p2_threshold: number;
  daily_digest_enabled: boolean;
  daily_digest_hour_ist: number;
  weekly_report_enabled: boolean;
  email_recipient: string;
  telegram_chat_id_override: string;
}

export interface AtsEvalResult {
  total_score: number;
  dimensions: Record<string, number>;
  issues: string[];
  matched_jd_keywords: string[];
  missing_verified_keywords: string[];
  unverified_jd_gaps: string[];
  word_count: number;
}

export interface AtsIteration {
  iteration: number;
  title: string;
  score_before: number;
  score_after: number;
  dimensions: Record<string, number>;
  changes: string[];
  issues_remaining: string[];
}

export interface StructuredResume {
  header: {
    name: string;
    email: string;
    phone: string;
    location: string;
    linkedin: string;
    github: string;
    portfolio?: string;
    headline?: string;
  };
  summary: string;
  education: { institution: string; degree: string; dates: string; gpa: string; details: string }[];
  experience: { role: string; organization: string; dates: string; location: string; subtitle?: string; bullets: string[] }[];
  projects: { title: string; context?: string; dates: string; bullets: string[] }[];
  skills: { category: string; items: string[] }[];
  leadership: { role: string; organization: string; dates: string; bullets: string[] }[];
  achievements: string[];
}

export interface AtsOptimizationResult {
  run_id: string;
  track: string;
  target_score: number;
  baseline: AtsEvalResult;
  final: AtsEvalResult;
  iterations: AtsIteration[];
  jd_benchmarks: {
    track: string;
    sample_size: number;
    custom_jd_keywords: string[];
    top_keywords: { keyword: string; count: number; pct: number }[];
    common_sections: string[];
  };
  structured_resume: StructuredResume;
  latex_filename?: string;
  saved_latex_path?: string;
  density_used?: string;
  one_page_verified?: boolean;
  pdf_available: boolean;
  pdf_pages: number;
  pdf_parse_verified: boolean;
  pdf_compile_log?: string;
  pdf_page_urls?: string[];
  preview_html: string;
  latex_source: string;
  download_urls: {
    pdf: string | null;
    docx: string;
    tex: string;
  };
}
