from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    email = Column(String(255), nullable=False)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(128), nullable=False)
    institution = Column(String(128), nullable=False)
    degree = Column(String(64), nullable=False)
    branch = Column(String(128), nullable=False)
    minor = Column(String(128), nullable=True)
    graduation_year = Column(Integer, nullable=False, default=2027)
    cpi = Column(Float, nullable=True)
    experience_level = Column(String(64), nullable=False, default="Fresher / Entry-level")
    geographic_base = Column(String(64), nullable=False, default="India")
    target_industries_json = Column(Text, nullable=False, default="[]")
    target_roles_json = Column(Text, nullable=False, default="[]")
    skills_json = Column(Text, nullable=False, default="[]")
    resume_tracks_json = Column(Text, nullable=False, default="{}")
    uploaded_resume_filename = Column(String(255), nullable=True)
    uploaded_resume_text = Column(Text, nullable=True)
    weights_json = Column(Text, nullable=False, default="{}")
    notification_threshold = Column(Integer, nullable=False, default=70)
    max_experience_years = Column(Integer, nullable=False, default=2)
    allow_stretch_years = Column(Integer, nullable=False, default=3)
    international_enabled = Column(Boolean, nullable=False, default=True)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class Company(Base):
    __tablename__ = "companies"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(180), unique=True, nullable=False, index=True)
    slug = Column(String(180), unique=True, nullable=False, index=True)
    industry = Column(String(100), nullable=False, index=True)
    sub_industry = Column(String(120), nullable=False, default="")
    headquarters = Column(String(120), nullable=False, default="")
    countries_json = Column(Text, nullable=False, default="[]")
    india_presence = Column(Boolean, nullable=False, default=False, index=True)
    india_locations_json = Column(Text, nullable=False, default="[]")
    career_page_url = Column(String(500), nullable=False)
    ats_type = Column(String(64), nullable=False, default="direct_portal", index=True)
    ats_config_json = Column(Text, nullable=False, default="{}")
    priority = Column(String(20), nullable=False, default="normal", index=True)  # high | normal | secondary
    scan_interval_minutes = Column(Integer, nullable=False, default=45)
    is_followed = Column(Boolean, nullable=False, default=False, index=True)
    prestige_score = Column(Integer, nullable=False, default=70)
    graduate_programs_json = Column(Text, nullable=False, default="[]")
    overview = Column(Text, nullable=False, default="")
    crm_referral_count = Column(Integer, nullable=False, default=0)
    hires_from_india_policy = Column(String(40), nullable=False, default="india_office", index=True)
    hires_from_india_reason = Column(String(260), nullable=False, default="")

    monitoring_status = Column(String(40), nullable=False, default="pending", index=True)
    last_scan_at = Column(DateTime, nullable=True)
    last_success_at = Column(DateTime, nullable=True)
    last_error = Column(Text, nullable=True)
    consecutive_failures = Column(Integer, nullable=False, default=0)

    jobs_count = Column(Integer, nullable=False, default=0)
    fresher_jobs_count = Column(Integer, nullable=False, default=0)
    velocity_7d = Column(Integer, nullable=False, default=0)
    velocity_30d = Column(Integer, nullable=False, default=0)
    velocity_trend = Column(String(24), nullable=False, default="steady")  # surging | active | steady | quiet

    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    jobs = relationship("Job", back_populates="company", cascade="all, delete-orphan")


class Job(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    external_job_id = Column(String(200), nullable=True, index=True)
    fingerprint = Column(String(64), unique=True, nullable=False, index=True)

    title = Column(String(300), nullable=False, index=True)
    company_name = Column(String(180), nullable=False, index=True)
    department = Column(String(180), nullable=False, default="")
    industry = Column(String(100), nullable=False, index=True)
    sub_industry = Column(String(120), nullable=False, default="")

    location_raw = Column(String(300), nullable=False, default="")
    country = Column(String(100), nullable=False, default="Unknown", index=True)
    city = Column(String(120), nullable=False, default="")
    is_india = Column(Boolean, nullable=False, default=False, index=True)
    is_international = Column(Boolean, nullable=False, default=False, index=True)
    work_mode = Column(String(32), nullable=False, default="onsite", index=True)  # remote | hybrid | onsite | unknown
    employment_type = Column(String(48), nullable=False, default="full_time", index=True)  # full_time | internship | graduate_program | contract

    official_apply_url = Column(String(700), nullable=False)
    source_name = Column(String(120), nullable=False)
    source_type = Column(String(64), nullable=False, default="official_ats")  # official_ats | career_page | secondary_feed

    description_html = Column(Text, nullable=False, default="")
    description_text = Column(Text, nullable=False, default="")
    description_hash = Column(String(64), nullable=False, default="")

    posted_at = Column(DateTime, nullable=True, index=True)
    first_seen_at = Column(DateTime, default=utcnow, nullable=False, index=True)
    last_seen_at = Column(DateTime, default=utcnow, nullable=False)
    deadline_at = Column(DateTime, nullable=True, index=True)

    is_active = Column(Boolean, nullable=False, default=True, index=True)
    is_expired = Column(Boolean, nullable=False, default=False, index=True)
    expired_at = Column(DateTime, nullable=True)
    missed_scan_count = Column(Integer, nullable=False, default=0)
    lifecycle_status = Column(String(32), nullable=False, default="newly_discovered", index=True)

    salary_raw = Column(String(160), nullable=False, default="Not disclosed")
    salary_min_usd = Column(Float, nullable=True)
    salary_max_usd = Column(Float, nullable=True)

    experience_min_years = Column(Float, nullable=True)
    experience_max_years = Column(Float, nullable=True)
    experience_text = Column(String(120), nullable=False, default="Not specified")
    graduation_year_eligibility = Column(String(80), nullable=False, default="Requires verification")

    min_qualification = Column(String(240), nullable=False, default="Not specified")
    preferred_qualifications_json = Column(Text, nullable=False, default="[]")
    required_skills_json = Column(Text, nullable=False, default="[]")
    matched_skills_json = Column(Text, nullable=False, default="[]")
    missing_skills_json = Column(Text, nullable=False, default="[]")
    recommended_resume_track = Column(String(64), nullable=False, default="General")

    work_authorization_text = Column(String(240), nullable=False, default="Unknown — requires verification")
    citizenship_restrictions = Column(String(200), nullable=False, default="Not specified")
    visa_sponsorship = Column(String(40), nullable=False, default="unknown")  # yes | no | unknown
    relocation_supported = Column(String(40), nullable=False, default="unknown")  # yes | no | unknown
    remote_from_india = Column(Boolean, nullable=False, default=False)

    eligibility_status = Column(String(40), nullable=False, default="potentially_eligible", index=True)  # confirmed_eligible | potentially_eligible | likely_ineligible
    eligibility_reason = Column(Text, nullable=False, default="")

    match_score = Column(Integer, nullable=False, default=0, index=True)
    match_tier = Column(String(32), nullable=False, default="LOW MATCH", index=True)
    score_breakdown_json = Column(Text, nullable=False, default="{}")
    why_matches_json = Column(Text, nullable=False, default="[]")
    disqualifying_factors_json = Column(Text, nullable=False, default="[]")

    is_foreign_remote_ai = Column(Boolean, nullable=False, default=False, index=True)
    ai_leverage_score = Column(Integer, nullable=False, default=0, index=True)
    ai_income_category = Column(String(64), nullable=False, default="", index=True)
    ai_workflow_playbook = Column(String(300), nullable=False, default="")

    is_dubai_uae = Column(Boolean, nullable=False, default=False, index=True)
    is_dubai_finance = Column(Boolean, nullable=False, default=False, index=True)
    dubai_role_category = Column(String(64), nullable=False, default="", index=True)
    is_emiratisation_only = Column(Boolean, nullable=False, default=False, index=True)

    is_saved = Column(Boolean, nullable=False, default=False, index=True)
    is_not_interested = Column(Boolean, nullable=False, default=False, index=True)
    personal_notes = Column(Text, nullable=False, default="")
    followup_reminder_at = Column(DateTime, nullable=True)

    company = relationship("Company", back_populates="jobs")
    change_logs = relationship("JobChangeLog", back_populates="job", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_jobs_active_score", "is_active", "match_score"),
        Index("ix_jobs_company_ext", "company_id", "external_job_id"),
    )


class JobChangeLog(Base):
    __tablename__ = "job_change_logs"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    change_type = Column(String(40), nullable=False)  # updated_description | reopened | deadline_changed | eligibility_changed
    summary = Column(Text, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    job = relationship("Job", back_populates="change_logs")


class Application(Base):
    __tablename__ = "applications"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    company_name = Column(String(180), nullable=False, index=True)
    role_title = Column(String(240), nullable=False)
    application_url = Column(String(700), nullable=False, default="")
    status = Column(String(48), nullable=False, default="Discovered", index=True)
    applied_at = Column(DateTime, nullable=True)
    resume_version = Column(String(120), nullable=False, default="")
    referral_contact = Column(String(180), nullable=False, default="")
    recruiter_contact = Column(String(180), nullable=False, default="")
    assessment_deadline = Column(DateTime, nullable=True)
    interview_date = Column(DateTime, nullable=True)
    followup_date = Column(DateTime, nullable=True, index=True)
    notes = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    priority = Column(String(8), nullable=False, default="P1", index=True)  # P0 | P1 | P2
    category = Column(String(48), nullable=False, default="new_job", index=True)  # new_job | followed_company | deadline | job_update | velocity_surge | system_alert
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    channels_sent_json = Column(Text, nullable=False, default="[]")
    is_read = Column(Boolean, nullable=False, default=False, index=True)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)


class ScanRun(Base):
    __tablename__ = "scan_runs"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="SET NULL"), nullable=True, index=True)
    source_name = Column(String(160), nullable=False)
    ats_type = Column(String(64), nullable=False)
    started_at = Column(DateTime, default=utcnow, nullable=False, index=True)
    finished_at = Column(DateTime, nullable=True)
    status = Column(String(32), nullable=False, default="running")  # success | error | rate_limited | skipped
    jobs_fetched = Column(Integer, nullable=False, default=0)
    new_jobs = Column(Integer, nullable=False, default=0)
    updated_jobs = Column(Integer, nullable=False, default=0)
    expired_jobs = Column(Integer, nullable=False, default=0)
    error_message = Column(Text, nullable=True)
    duration_ms = Column(Integer, nullable=False, default=0)


class VelocitySnapshot(Base):
    __tablename__ = "velocity_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    snapshot_date = Column(String(16), nullable=False, index=True)  # YYYY-MM-DD
    active_jobs = Column(Integer, nullable=False, default=0)
    fresher_jobs = Column(Integer, nullable=False, default=0)
    new_jobs_added = Column(Integer, nullable=False, default=0)


class NotificationSetting(Base):
    __tablename__ = "notification_settings"

    id = Column(Integer, primary_key=True, index=True)
    in_app_enabled = Column(Boolean, nullable=False, default=True)
    telegram_enabled = Column(Boolean, nullable=False, default=True)
    email_enabled = Column(Boolean, nullable=False, default=True)
    browser_push_enabled = Column(Boolean, nullable=False, default=True)
    min_score_alert = Column(Integer, nullable=False, default=70)
    p0_threshold = Column(Integer, nullable=False, default=85)
    p1_threshold = Column(Integer, nullable=False, default=70)
    p2_threshold = Column(Integer, nullable=False, default=55)
    daily_digest_enabled = Column(Boolean, nullable=False, default=True)
    daily_digest_hour_ist = Column(Integer, nullable=False, default=20)
    weekly_report_enabled = Column(Boolean, nullable=False, default=True)
    email_recipient = Column(String(255), nullable=False, default="23b4224@iitb.ac.in")
    telegram_chat_id_override = Column(String(64), nullable=False, default="")
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class Resume(Base):
    __tablename__ = "resumes"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(160), nullable=False)
    track = Column(String(64), nullable=False, default="General", index=True)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    extracted_text = Column(Text, nullable=False, default="")
    skills_json = Column(Text, nullable=False, default="[]")
    file_size_bytes = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    uploaded_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

