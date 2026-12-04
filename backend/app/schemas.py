from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    email: str
    full_name: str


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6)


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    cpi: Optional[float] = None
    graduation_year: Optional[int] = None
    geographic_base: Optional[str] = None
    target_industries: Optional[List[str]] = None
    target_roles: Optional[List[str]] = None
    skills: Optional[List[str]] = None
    weights: Optional[Dict[str, int]] = None
    notification_threshold: Optional[int] = Field(default=None, ge=0, le=100)
    max_experience_years: Optional[int] = Field(default=None, ge=0, le=10)
    allow_stretch_years: Optional[int] = Field(default=None, ge=0, le=10)
    international_enabled: Optional[bool] = None


class CompanyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    industry: str
    sub_industry: str = ""
    headquarters: str = ""
    countries: List[str] = Field(default_factory=list)
    india_presence: bool = False
    india_locations: List[str] = Field(default_factory=list)
    career_page_url: str
    ats_type: str = "direct_portal"
    ats_config: Dict[str, Any] = Field(default_factory=dict)
    priority: str = "normal"
    scan_interval_minutes: int = 45
    is_followed: bool = False
    prestige_score: int = 75
    graduate_programs: List[str] = Field(default_factory=list)
    overview: str = ""


class CompanyUpdate(BaseModel):
    industry: Optional[str] = None
    sub_industry: Optional[str] = None
    headquarters: Optional[str] = None
    countries: Optional[List[str]] = None
    india_presence: Optional[bool] = None
    india_locations: Optional[List[str]] = None
    career_page_url: Optional[str] = None
    ats_type: Optional[str] = None
    ats_config: Optional[Dict[str, Any]] = None
    priority: Optional[str] = None
    scan_interval_minutes: Optional[int] = None
    is_followed: Optional[bool] = None
    prestige_score: Optional[int] = None
    graduate_programs: Optional[List[str]] = None
    overview: Optional[str] = None


class JobActionNotesRequest(BaseModel):
    personal_notes: str = ""


class JobReminderRequest(BaseModel):
    followup_reminder_at: Optional[datetime] = None


class ApplicationCreate(BaseModel):
    job_id: Optional[int] = None
    company_name: str
    role_title: str
    application_url: str = ""
    status: str = "Discovered"
    applied_at: Optional[datetime] = None
    resume_version: str = ""
    referral_contact: str = ""
    recruiter_contact: str = ""
    assessment_deadline: Optional[datetime] = None
    interview_date: Optional[datetime] = None
    followup_date: Optional[datetime] = None
    notes: str = ""


class ApplicationUpdate(BaseModel):
    company_name: Optional[str] = None
    role_title: Optional[str] = None
    application_url: Optional[str] = None
    status: Optional[str] = None
    applied_at: Optional[datetime] = None
    resume_version: Optional[str] = None
    referral_contact: Optional[str] = None
    recruiter_contact: Optional[str] = None
    assessment_deadline: Optional[datetime] = None
    interview_date: Optional[datetime] = None
    followup_date: Optional[datetime] = None
    notes: Optional[str] = None


class NotificationSettingsUpdate(BaseModel):
    in_app_enabled: Optional[bool] = None
    telegram_enabled: Optional[bool] = None
    email_enabled: Optional[bool] = None
    browser_push_enabled: Optional[bool] = None
    min_score_alert: Optional[int] = Field(default=None, ge=0, le=100)
    p0_threshold: Optional[int] = Field(default=None, ge=0, le=100)
    p1_threshold: Optional[int] = Field(default=None, ge=0, le=100)
    p2_threshold: Optional[int] = Field(default=None, ge=0, le=100)
    daily_digest_enabled: Optional[bool] = None
    daily_digest_hour_ist: Optional[int] = Field(default=None, ge=0, le=23)
    weekly_report_enabled: Optional[bool] = None
    email_recipient: Optional[str] = None
    telegram_chat_id_override: Optional[str] = None
