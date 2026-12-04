import json
from datetime import timedelta
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus, urlparse
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, case, or_
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..config import get_settings
from ..database import get_db
from ..models import Application, Company, Job, JobChangeLog, ScanRun, User, utcnow
from ..schemas import JobActionNotesRequest, JobReminderRequest
from ..services.crm_bridge import get_company_referral_leads
from ..services.monitor import get_dubai_finance_companies_query
from ..services.nl_search import parse_natural_language_query
from ..services.scheduler import scheduler

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

EXTERNAL_BOARD_DOMAINS = {
    "himalayas.app",
    "www.himalayas.app",
    "remotive.com",
    "www.remotive.com",
    "jobicy.com",
    "www.jobicy.com",
    "arbeitnow.com",
    "www.arbeitnow.com",
    "devglobaljobs.com",
    "www.devglobaljobs.com",
}


def _classify_apply_channel(job: Job, company: Optional[Company] = None) -> Dict[str, str]:
    domain = urlparse(job.official_apply_url or "").netloc.lower().strip()
    is_external = (job.source_type == "secondary_feed") or (domain in EXTERNAL_BOARD_DOMAINS)
    apply_channel = "external_board" if is_external else "official_ats"
    search_q = quote_plus(f'"{job.company_name}" "{job.title}" careers apply')
    direct_search_url = f"https://www.google.com/search?q={search_q}"

    comp_career_url = ""
    if company and company.career_page_url:
        comp_dom = urlparse(company.career_page_url).netloc.lower().strip()
        if comp_dom and comp_dom not in EXTERNAL_BOARD_DOMAINS:
            comp_career_url = company.career_page_url

    return {
        "apply_channel": apply_channel,
        "apply_domain": domain,
        "direct_company_search_url": direct_search_url,
        "company_career_page_url": comp_career_url,
    }


def _serialize_job(
    job: Job,
    company_prestige: int = 75,
    include_description: bool = False,
    company: Optional[Company] = None,
) -> Dict[str, Any]:
    fresh_cutoff = utcnow() - timedelta(hours=24)
    fresh_ts = job.posted_at or job.first_seen_at
    is_fresh_24h = bool(
        (job.first_seen_at and job.first_seen_at >= fresh_cutoff)
        or (fresh_ts and fresh_ts >= fresh_cutoff)
    )
    channel_info = _classify_apply_channel(job, company=company)
    data: Dict[str, Any] = {
        "id": job.id,
        "company_id": job.company_id,
        "external_job_id": job.external_job_id,
        "title": job.title,
        "company_name": job.company_name,
        "company_prestige": company_prestige,
        "department": job.department,
        "industry": job.industry,
        "sub_industry": job.sub_industry,
        "location_raw": job.location_raw,
        "country": job.country,
        "city": job.city,
        "is_india": job.is_india,
        "is_international": job.is_international,
        "work_mode": job.work_mode,
        "employment_type": job.employment_type,
        "official_apply_url": job.official_apply_url,
        "source_name": job.source_name,
        "source_type": job.source_type,
        "apply_channel": channel_info["apply_channel"],
        "apply_domain": channel_info["apply_domain"],
        "direct_company_search_url": channel_info["direct_company_search_url"],
        "company_career_page_url": channel_info["company_career_page_url"],
        "posted_at": job.posted_at.isoformat() if job.posted_at else None,
        "first_seen_at": job.first_seen_at.isoformat() if job.first_seen_at else None,
        "last_seen_at": job.last_seen_at.isoformat() if job.last_seen_at else None,
        "deadline_at": job.deadline_at.isoformat() if job.deadline_at else None,
        "is_fresh_24h": is_fresh_24h,
        "is_active": job.is_active,
        "is_expired": job.is_expired,
        "lifecycle_status": job.lifecycle_status,
        "salary_raw": job.salary_raw,
        "experience_min_years": job.experience_min_years,
        "experience_max_years": job.experience_max_years,
        "experience_text": job.experience_text,
        "graduation_year_eligibility": job.graduation_year_eligibility,
        "min_qualification": job.min_qualification,
        "required_skills": json.loads(job.required_skills_json or "[]"),
        "matched_skills": json.loads(job.matched_skills_json or "[]"),
        "missing_skills": json.loads(job.missing_skills_json or "[]"),
        "recommended_resume_track": job.recommended_resume_track,
        "work_authorization_text": job.work_authorization_text,
        "citizenship_restrictions": job.citizenship_restrictions,
        "visa_sponsorship": job.visa_sponsorship,
        "relocation_supported": job.relocation_supported,
        "remote_from_india": job.remote_from_india,
        "eligibility_status": job.eligibility_status,
        "eligibility_reason": job.eligibility_reason,
        "match_score": job.match_score,
        "match_tier": job.match_tier,
        "score_breakdown": json.loads(job.score_breakdown_json or "{}"),
        "why_matches": json.loads(job.why_matches_json or "[]"),
        "disqualifying_factors": json.loads(job.disqualifying_factors_json or "[]"),
        "is_saved": job.is_saved,
        "is_not_interested": job.is_not_interested,
        "personal_notes": job.personal_notes,
        "followup_reminder_at": job.followup_reminder_at.isoformat() if job.followup_reminder_at else None,
        "is_foreign_remote_ai": job.is_foreign_remote_ai,
        "ai_leverage_score": job.ai_leverage_score,
        "ai_income_category": job.ai_income_category,
        "ai_workflow_playbook": job.ai_workflow_playbook,
        "is_dubai_uae": job.is_dubai_uae,
        "is_dubai_finance": job.is_dubai_finance,
        "dubai_role_category": job.dubai_role_category,
        "is_emiratisation_only": job.is_emiratisation_only,
    }
    if include_description:
        data["description_html"] = job.description_html
        data["description_text"] = job.description_text
    return data


def _build_jobs_query(
    db: Session,
    *,
    q: Optional[str] = None,
    nl_q: Optional[str] = None,
    industry: Optional[str] = None,
    company: Optional[str] = None,
    country: Optional[str] = None,
    city: Optional[str] = None,
    employment_type: Optional[str] = None,
    work_mode: Optional[str] = None,
    eligibility_status: Optional[str] = None,
    visa_sponsorship: Optional[str] = None,
    min_score: Optional[int] = None,
    max_exp_years: Optional[float] = None,
    grad_year: Optional[str] = None,
    salary_disclosed_only: bool = False,
    official_ats_only: bool = False,
    india_only: bool = False,
    international_only: bool = False,
    foreign_remote_ai_only: bool = False,
    ai_income_category: Optional[str] = None,
    min_ai_leverage: Optional[int] = None,
    dubai_finance_only: bool = False,
    dubai_uae_only: bool = False,
    dubai_role_category: Optional[str] = None,
    exclude_emiratisation: bool = False,
    fresh_days: Optional[int] = None,
    saved_only: bool = False,
    include_expired: bool = False,
    include_hidden: bool = False,
    applied_status: Optional[str] = None,
):
    query = db.query(Job, Company).join(Company, Job.company_id == Company.id)

    if not include_expired:
        query = query.filter(Job.is_active == True, Job.is_expired == False)
    if not include_hidden:
        query = query.filter(Job.is_not_interested == False)
    if saved_only:
        query = query.filter(Job.is_saved == True)
    if official_ats_only:
        query = query.filter(Job.source_type == "official_ats")
    if india_only:
        query = query.filter(or_(Job.is_india == True, Job.remote_from_india == True))
    if international_only:
        query = query.filter(Job.is_international == True)
    if foreign_remote_ai_only:
        query = query.filter(Job.is_foreign_remote_ai == True)
    if ai_income_category:
        query = query.filter(Job.ai_income_category == ai_income_category)
    if min_ai_leverage is not None:
        query = query.filter(Job.ai_leverage_score >= min_ai_leverage)
    if dubai_finance_only:
        query = query.filter(Job.is_dubai_finance == True)
    if dubai_uae_only:
        query = query.filter(Job.is_dubai_uae == True)
    if dubai_role_category:
        query = query.filter(Job.dubai_role_category == dubai_role_category)
    if exclude_emiratisation:
        query = query.filter(Job.is_emiratisation_only == False)
    if fresh_days is not None and fresh_days > 0:
        cutoff = utcnow() - timedelta(days=fresh_days)
        query = query.filter(
            or_(
                Job.posted_at >= cutoff,
                and_(Job.posted_at == None, Job.first_seen_at >= cutoff),
                Job.first_seen_at >= cutoff,
            )
        )

    parsed_nl = None
    if nl_q and nl_q.strip():
        parsed_nl = parse_natural_language_query(nl_q)
        if parsed_nl["countries"]:
            query = query.filter(Job.country.in_(parsed_nl["countries"]))
        if parsed_nl["cities"]:
            city_filters = [Job.location_raw.ilike(f"%{c}%") for c in parsed_nl["cities"]]
            query = query.filter(or_(*city_filters))
        if parsed_nl["industries"]:
            ind_filters = [Job.industry.ilike(f"%{ind.split('&')[0].strip()}%") for ind in parsed_nl["industries"]]
            query = query.filter(or_(*ind_filters))
        if parsed_nl["employment_type"]:
            query = query.filter(Job.employment_type == parsed_nl["employment_type"])
        if parsed_nl["work_mode"]:
            query = query.filter(Job.work_mode == parsed_nl["work_mode"])
        if parsed_nl["fresher_only"]:
            query = query.filter(or_(Job.experience_min_years == None, Job.experience_min_years <= 2))
            query = query.filter(Job.eligibility_status != "likely_ineligible")
        if parsed_nl["visa_sponsorship_only"]:
            query = query.filter(Job.visa_sponsorship == "yes")
        for kw in parsed_nl["keywords"]:
            query = query.filter(or_(Job.title.ilike(f"%{kw}%"), Job.description_text.ilike(f"%{kw}%"), Job.company_name.ilike(f"%{kw}%")))

    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Job.title.ilike(term),
                Job.company_name.ilike(term),
                Job.location_raw.ilike(term),
                Job.department.ilike(term),
                Job.description_text.ilike(term),
            )
        )

    if industry:
        ind_low = industry.lower()
        if ind_low == "graduate_programs":
            query = query.filter(or_(Job.employment_type == "graduate_program", Job.title.ilike("%graduate%"), Job.title.ilike("%intern%"), Job.title.ilike("%trainee%")))
        elif ind_low == "product & technology" or ind_low == "product":
            query = query.filter(or_(Job.industry.ilike("%Product%"), Job.industry.ilike("%Technology%"), Job.title.ilike("%product%")))
        elif ind_low == "finance":
            query = query.filter(Job.industry.ilike("%Finance%"))
        elif ind_low == "consulting":
            query = query.filter(Job.industry.ilike("%Consulting%"))
        elif ind_low == "quant & trading":
            query = query.filter(Job.industry.ilike("%Quant%"))
        elif ind_low == "ai & business":
            query = query.filter(or_(Job.industry.ilike("%AI%"), Job.title.ilike("%ai %"), Job.title.ilike("%strategy%"), Job.title.ilike("%data%")))
        else:
            query = query.filter(Job.industry.ilike(f"%{industry}%"))

    if company:
        query = query.filter(Job.company_name.ilike(f"%{company}%"))
    if country:
        query = query.filter(Job.country == country)
    if city:
        query = query.filter(or_(Job.city.ilike(f"%{city}%"), Job.location_raw.ilike(f"%{city}%")))
    if employment_type:
        query = query.filter(Job.employment_type == employment_type)
    if work_mode:
        query = query.filter(Job.work_mode == work_mode)
    if eligibility_status:
        query = query.filter(Job.eligibility_status == eligibility_status)
    if visa_sponsorship:
        query = query.filter(Job.visa_sponsorship == visa_sponsorship)
    if min_score is not None:
        query = query.filter(Job.match_score >= min_score)
    if max_exp_years is not None:
        query = query.filter(or_(Job.experience_min_years == None, Job.experience_min_years <= max_exp_years))
    if grad_year:
        query = query.filter(Job.graduation_year_eligibility.ilike(f"%{grad_year}%"))
    if salary_disclosed_only:
        query = query.filter(Job.salary_raw != "Not disclosed", Job.salary_raw != "")
    if applied_status:
        app_job_ids = db.query(Application.job_id).filter(Application.job_id != None, Application.status == applied_status).subquery()
        query = query.filter(Job.id.in_(app_job_ids))

    return query, parsed_nl


@router.get("")
def list_jobs(
    q: Optional[str] = None,
    nl_q: Optional[str] = None,
    industry: Optional[str] = None,
    company: Optional[str] = None,
    country: Optional[str] = None,
    city: Optional[str] = None,
    employment_type: Optional[str] = None,
    work_mode: Optional[str] = None,
    eligibility_status: Optional[str] = None,
    visa_sponsorship: Optional[str] = None,
    min_score: Optional[int] = None,
    max_exp_years: Optional[float] = None,
    grad_year: Optional[str] = None,
    salary_disclosed_only: bool = False,
    official_ats_only: bool = False,
    india_only: bool = False,
    international_only: bool = False,
    foreign_remote_ai_only: bool = False,
    ai_income_category: Optional[str] = None,
    min_ai_leverage: Optional[int] = None,
    dubai_finance_only: bool = False,
    dubai_uae_only: bool = False,
    dubai_role_category: Optional[str] = None,
    exclude_emiratisation: bool = False,
    fresh_days: Optional[int] = Query(default=None, ge=1, le=365),
    saved_only: bool = False,
    include_expired: bool = False,
    include_hidden: bool = False,
    applied_status: Optional[str] = None,
    sort_by: str = Query(default="match_score", pattern="^(match_score|india_first|ai_leverage|newest|deadline|prestige|salary|most_roles)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query, parsed_nl = _build_jobs_query(
        db,
        q=q, nl_q=nl_q, industry=industry, company=company, country=country, city=city,
        employment_type=employment_type, work_mode=work_mode, eligibility_status=eligibility_status,
        visa_sponsorship=visa_sponsorship, min_score=min_score, max_exp_years=max_exp_years,
        grad_year=grad_year, salary_disclosed_only=salary_disclosed_only, official_ats_only=official_ats_only,
        india_only=india_only,
        international_only=international_only, foreign_remote_ai_only=foreign_remote_ai_only,
        ai_income_category=ai_income_category, min_ai_leverage=min_ai_leverage,
        dubai_finance_only=dubai_finance_only, dubai_uae_only=dubai_uae_only,
        dubai_role_category=dubai_role_category, exclude_emiratisation=exclude_emiratisation,
        fresh_days=fresh_days, saved_only=saved_only,
        include_expired=include_expired, include_hidden=include_hidden, applied_status=applied_status,
    )

    total = query.count()

    if sort_by == "newest":
        query = query.order_by(Job.posted_at.desc().nullslast(), Job.first_seen_at.desc())
    elif sort_by == "india_first":
        query = query.order_by(Job.is_india.desc(), Job.remote_from_india.desc(), Job.match_score.desc(), Job.first_seen_at.desc())
    elif sort_by == "ai_leverage":
        query = query.order_by(Job.ai_leverage_score.desc(), Job.match_score.desc(), Job.first_seen_at.desc())
    elif sort_by == "deadline":
        query = query.order_by(Job.deadline_at.asc().nullslast(), Job.match_score.desc())
    elif sort_by == "prestige":
        query = query.order_by(Company.prestige_score.desc(), Job.match_score.desc())
    elif sort_by == "salary":
        query = query.order_by(case((Job.salary_raw != "Not disclosed", 0), else_=1), Job.match_score.desc())
    else:
        query = query.order_by(Job.match_score.desc(), Job.first_seen_at.desc())

    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    items = [_serialize_job(job, comp.prestige_score, include_description=False, company=comp) for job, comp in rows]

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "parsed_nl": parsed_nl,
        "items": items,
    }


@router.get("/grouped")
def list_jobs_grouped(
    q: Optional[str] = None,
    nl_q: Optional[str] = None,
    industry: Optional[str] = None,
    company: Optional[str] = None,
    country: Optional[str] = None,
    city: Optional[str] = None,
    employment_type: Optional[str] = None,
    work_mode: Optional[str] = None,
    eligibility_status: Optional[str] = None,
    visa_sponsorship: Optional[str] = None,
    min_score: Optional[int] = None,
    max_exp_years: Optional[float] = None,
    grad_year: Optional[str] = None,
    salary_disclosed_only: bool = False,
    official_ats_only: bool = False,
    india_only: bool = False,
    international_only: bool = False,
    foreign_remote_ai_only: bool = False,
    ai_income_category: Optional[str] = None,
    min_ai_leverage: Optional[int] = None,
    dubai_finance_only: bool = False,
    dubai_uae_only: bool = False,
    dubai_role_category: Optional[str] = None,
    exclude_emiratisation: bool = False,
    fresh_days: Optional[int] = Query(default=None, ge=1, le=365),
    saved_only: bool = False,
    include_expired: bool = False,
    include_hidden: bool = False,
    applied_status: Optional[str] = None,
    sort_by: str = Query(default="india_first", pattern="^(match_score|india_first|ai_leverage|newest|deadline|prestige|salary|most_roles)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query, parsed_nl = _build_jobs_query(
        db,
        q=q, nl_q=nl_q, industry=industry, company=company, country=country, city=city,
        employment_type=employment_type, work_mode=work_mode, eligibility_status=eligibility_status,
        visa_sponsorship=visa_sponsorship, min_score=min_score, max_exp_years=max_exp_years,
        grad_year=grad_year, salary_disclosed_only=salary_disclosed_only, official_ats_only=official_ats_only,
        india_only=india_only,
        international_only=international_only, foreign_remote_ai_only=foreign_remote_ai_only,
        ai_income_category=ai_income_category, min_ai_leverage=min_ai_leverage,
        dubai_finance_only=dubai_finance_only, dubai_uae_only=dubai_uae_only,
        dubai_role_category=dubai_role_category, exclude_emiratisation=exclude_emiratisation,
        fresh_days=fresh_days, saved_only=saved_only,
        include_expired=include_expired, include_hidden=include_hidden, applied_status=applied_status,
    )

    rows = query.order_by(Job.match_score.desc(), Job.is_india.desc(), Job.first_seen_at.desc()).all()
    groups_map: Dict[int, Dict[str, Any]] = {}

    for job, comp in rows:
        g = groups_map.get(comp.id)
        serialized = _serialize_job(job, comp.prestige_score, include_description=False, company=comp)
        if not g:
            g = {
                "company_id": comp.id,
                "company_name": comp.name,
                "industry": comp.industry,
                "sub_industry": comp.sub_industry,
                "headquarters": comp.headquarters,
                "career_page_url": comp.career_page_url,
                "is_followed": comp.is_followed,
                "company_prestige": comp.prestige_score,
                "crm_referral_count": comp.crm_referral_count,
                "hires_from_india_policy": comp.hires_from_india_policy,
                "hires_from_india_reason": comp.hires_from_india_reason,
                "roles_count": 0,
                "india_roles_count": 0,
                "fresh_roles_count": 0,
                "top_match_score": job.match_score,
                "top_ai_leverage": job.ai_leverage_score,
                "latest_seen_at": job.first_seen_at.isoformat() if job.first_seen_at else "",
                "latest_posted_at": (job.posted_at or job.first_seen_at).isoformat() if (job.posted_at or job.first_seen_at) else "",
                "locations_set": [],
                "roles": [],
            }
            groups_map[comp.id] = g

        g["roles"].append(serialized)
        g["roles_count"] += 1
        if job.is_india or job.remote_from_india:
            g["india_roles_count"] += 1
        if serialized.get("is_fresh_24h"):
            g["fresh_roles_count"] += 1
        if job.match_score > g["top_match_score"]:
            g["top_match_score"] = job.match_score
        if job.ai_leverage_score > g["top_ai_leverage"]:
            g["top_ai_leverage"] = job.ai_leverage_score
        loc_lbl = (job.city or job.country or "").strip()
        if loc_lbl and loc_lbl not in g["locations_set"]:
            g["locations_set"].append(loc_lbl)
        if job.first_seen_at and job.first_seen_at.isoformat() > g["latest_seen_at"]:
            g["latest_seen_at"] = job.first_seen_at.isoformat()
        eff_ts = (job.posted_at or job.first_seen_at).isoformat() if (job.posted_at or job.first_seen_at) else ""
        if eff_ts > g["latest_posted_at"]:
            g["latest_posted_at"] = eff_ts

    groups = list(groups_map.values())
    for g in groups:
        g["locations_summary"] = g.pop("locations_set")[:4]
        if sort_by == "newest":
            g["roles"].sort(
                key=lambda r: (r["posted_at"] or r["first_seen_at"] or "", r["first_seen_at"] or "", r["match_score"]),
                reverse=True,
            )
        elif sort_by == "ai_leverage":
            g["roles"].sort(
                key=lambda r: (r.get("ai_leverage_score") or 0, r["match_score"]),
                reverse=True,
            )
        else:
            g["roles"].sort(
                key=lambda r: (r["match_score"], 1 if (r["is_india"] or r["remote_from_india"]) else 0, r["posted_at"] or r["first_seen_at"] or ""),
                reverse=True,
            )

    if sort_by == "newest":
        groups.sort(key=lambda g: (g["latest_posted_at"], g["latest_seen_at"], g["top_match_score"]), reverse=True)
    elif sort_by == "ai_leverage":
        groups.sort(key=lambda g: (g["top_ai_leverage"], g["top_match_score"], g["roles_count"]), reverse=True)
    elif sort_by == "prestige":
        groups.sort(key=lambda g: (g["company_prestige"], g["top_match_score"], g["roles_count"]), reverse=True)
    elif sort_by == "most_roles":
        groups.sort(key=lambda g: (g["roles_count"], g["top_match_score"]), reverse=True)
    elif sort_by == "india_first":
        groups.sort(key=lambda g: (1 if g["india_roles_count"] > 0 else 0, g["top_match_score"], g["india_roles_count"], g["roles_count"]), reverse=True)
    else:
        groups.sort(key=lambda g: (g["top_match_score"], 1 if g["india_roles_count"] > 0 else 0, g["roles_count"]), reverse=True)

    total_companies = len(groups)
    total_jobs = len(rows)
    start = (page - 1) * page_size
    paged = groups[start : start + page_size]

    return {
        "total_companies": total_companies,
        "total_jobs": total_jobs,
        "page": page,
        "page_size": page_size,
        "parsed_nl": parsed_nl,
        "items": paged,
    }


@router.get("/filters/meta")
def jobs_filter_meta(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    countries = [r[0] for r in db.query(Job.country).filter(Job.is_active == True).distinct().all() if r[0]]
    industries = [r[0] for r in db.query(Job.industry).filter(Job.is_active == True).distinct().all() if r[0]]
    return {
        "countries": sorted(countries),
        "industries": sorted(industries),
    }


@router.get("/dubai-finance/summary")
def dubai_finance_summary(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    settings = get_settings()
    now = utcnow()
    cutoff_24h = now - timedelta(hours=24)
    cutoff_7d = now - timedelta(days=7)

    base_fin = db.query(Job).filter(
        Job.is_active == True,
        Job.is_expired == False,
        Job.is_not_interested == False,
        Job.is_dubai_finance == True,
    )
    total_incl_emiratisation = base_fin.count()
    non_emiratisation_jobs = base_fin.filter(Job.is_emiratisation_only == False).all()
    total_fin = len(non_emiratisation_jobs)
    emiratisation_filtered = total_incl_emiratisation - total_fin

    total_all_dubai = (
        db.query(Job)
        .filter(
            Job.is_active == True,
            Job.is_expired == False,
            Job.is_not_interested == False,
            Job.is_dubai_uae == True,
            Job.is_emiratisation_only == False,
        )
        .count()
    )

    new_24h = 0
    new_7d = 0
    by_category: Dict[str, int] = {}
    company_names: set[str] = set()
    for j in non_emiratisation_jobs:
        if j.company_name:
            company_names.add(j.company_name)
        if j.dubai_role_category:
            by_category[j.dubai_role_category] = by_category.get(j.dubai_role_category, 0) + 1
        eff_ts = j.posted_at or j.first_seen_at
        if (j.first_seen_at and j.first_seen_at >= cutoff_24h) or (eff_ts and eff_ts >= cutoff_24h):
            new_24h += 1
        if (j.first_seen_at and j.first_seen_at >= cutoff_7d) or (eff_ts and eff_ts >= cutoff_7d):
            new_7d += 1

    dubai_companies = get_dubai_finance_companies_query(db).all()
    dubai_comp_ids = [c.id for c in dubai_companies]
    last_dubai_scan = None
    if dubai_comp_ids:
        last_run = (
            db.query(ScanRun)
            .filter(ScanRun.company_id.in_(dubai_comp_ids))
            .order_by(ScanRun.started_at.desc())
            .first()
        )
        if last_run and last_run.started_at:
            last_dubai_scan = last_run.started_at.isoformat()

    return {
        "total_dubai_finance_jobs": total_fin,
        "total_dubai_finance_including_emiratisation": total_incl_emiratisation,
        "emiratisation_filtered_count": emiratisation_filtered,
        "total_all_dubai_uae_jobs": total_all_dubai,
        "new_24h_count": new_24h,
        "new_7d_count": new_7d,
        "companies_with_openings": len(company_names),
        "monitored_dubai_sources": len(dubai_companies),
        "by_category": by_category,
        "last_dubai_scan_at": last_dubai_scan,
        "auto_fetch_interval_minutes": settings.dubai_finance_interval_min,
        "scheduler_running": scheduler.running,
    }


@router.get("/{job_id}")
def get_job_detail(job_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = (
        db.query(Job, Company)
        .join(Company, Job.company_id == Company.id)
        .filter(Job.id == job_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Job not found")
    job, company = row
    data = _serialize_job(job, company.prestige_score, include_description=True, company=company)

    app = db.query(Application).filter(Application.job_id == job.id).first()
    logs = db.query(JobChangeLog).filter(JobChangeLog.job_id == job.id).order_by(JobChangeLog.created_at.desc()).all()
    crm_leads = get_company_referral_leads(job.company_name, limit=8)

    data["company_info"] = {
        "id": company.id,
        "name": company.name,
        "headquarters": company.headquarters,
        "career_page_url": company.career_page_url,
        "is_followed": company.is_followed,
        "india_presence": company.india_presence,
        "crm_referral_count": company.crm_referral_count,
    }
    data["application"] = (
        {
            "id": app.id,
            "status": app.status,
            "applied_at": app.applied_at.isoformat() if app.applied_at else None,
            "resume_version": app.resume_version,
            "followup_date": app.followup_date.isoformat() if app.followup_date else None,
        }
        if app
        else None
    )
    data["change_logs"] = [
        {"id": l.id, "change_type": l.change_type, "summary": l.summary, "created_at": l.created_at.isoformat()}
        for l in logs
    ]
    data["crm_referrals"] = crm_leads
    return data


@router.post("/{job_id}/save")
def toggle_save_job(job_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.is_saved = not job.is_saved
    db.commit()
    return {"id": job.id, "is_saved": job.is_saved}


@router.post("/{job_id}/not-interested")
def toggle_not_interested(job_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.is_not_interested = not job.is_not_interested
    db.commit()
    return {"id": job.id, "is_not_interested": job.is_not_interested}


@router.post("/{job_id}/notes")
def update_job_notes(job_id: int, payload: JobActionNotesRequest, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.personal_notes = payload.personal_notes
    db.commit()
    return {"id": job.id, "personal_notes": job.personal_notes}


@router.post("/{job_id}/reminder")
def set_job_reminder(job_id: int, payload: JobReminderRequest, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.followup_reminder_at = payload.followup_reminder_at
    db.commit()
    return {"id": job.id, "followup_reminder_at": job.followup_reminder_at.isoformat() if job.followup_reminder_at else None}


@router.post("/{job_id}/mark-applied")
def mark_job_applied(job_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    from ..models import utcnow

    app = db.query(Application).filter(Application.job_id == job.id).first()
    if app:
        app.status = "Applied"
        if not app.applied_at:
            app.applied_at = utcnow()
    else:
        app = Application(
            job_id=job.id,
            company_name=job.company_name,
            role_title=job.title,
            application_url=job.official_apply_url,
            status="Applied",
            applied_at=utcnow(),
            resume_version=job.recommended_resume_track,
            notes=job.personal_notes or "",
        )
        db.add(app)
    db.commit()
    db.refresh(app)
    return {"ok": True, "application_id": app.id, "status": app.status}
