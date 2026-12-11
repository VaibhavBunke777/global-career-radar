"""Database seeding, live job monitoring engine, deduplication, diffing, expiry & velocity tracking."""

import concurrent.futures
from datetime import datetime, timedelta
import hashlib
import json
import logging
import os
from pathlib import Path
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import or_
from sqlalchemy.orm import Session

logger = logging.getLogger("career_radar.monitor")

from ..auth import hash_password
from ..config import APP_ROOT, MISSION_ROOT, get_settings
from ..connectors.registry import get_connector
from ..data.seed_companies import VERIFIED_LIVE_ATS_COMPANIES, build_seed_companies_list, classify_company_india_policy
from ..data.vaibhav_profile import DEFAULT_CANDIDATE_PROFILE, RESUME_TRACKS
from ..database import ensure_schema_migrations
from ..models import (
    CandidateProfile,
    Company,
    Job,
    JobChangeLog,
    NotificationSetting,
    Resume,
    ScanRun,
    User,
    VelocitySnapshot,
    utcnow,
)
from .intelligence import score_and_analyze_job
from .notifications import create_system_notification, dispatch_job_notification, event_broker
from .resume_parser import extract_skills_from_resume_text, extract_text_from_resume_bytes


def _make_fingerprint(company_name: str, title: str, location_raw: str, ext_id: str, url: str) -> str:
    raw = f"{company_name.strip().lower()}|{title.strip().lower()}|{location_raw.strip().lower()}|{ext_id.strip()}|{url.strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _hash_desc(title: str, desc_text: str) -> str:
    return hashlib.sha256(f"{title}\n{desc_text}".encode("utf-8")).hexdigest()


def seed_database(db: Session) -> Dict[str, int]:
    ensure_schema_migrations()
    settings = get_settings()
    created_counts = {"users": 0, "profiles": 0, "companies": 0, "settings": 0}

    # 1. Seed admin user
    if not db.query(User).filter(User.username == settings.radar_admin_username).first():
        db.add(
            User(
                username=settings.radar_admin_username,
                email=settings.email_to or "23b4224@iitb.ac.in",
                password_hash=hash_password(settings.radar_admin_password),
                full_name="Vaibhav Bunke",
            )
        )
        created_counts["users"] += 1

    # 2. Seed Vaibhav's candidate profile
    if not db.query(CandidateProfile).first():
        p = DEFAULT_CANDIDATE_PROFILE
        db.add(
            CandidateProfile(
                full_name=p["full_name"],
                institution=p["institution"],
                degree=p["degree"],
                branch=p["branch"],
                minor=p["minor"],
                graduation_year=p["graduation_year"],
                cpi=p["cpi"],
                experience_level=p["experience_level"],
                geographic_base=p["geographic_base"],
                target_industries_json=json.dumps(p["target_industries"]),
                target_roles_json=json.dumps(p["target_roles"]),
                skills_json=json.dumps(p["skills"]),
                resume_tracks_json=json.dumps(p["resume_tracks"]),
                weights_json=json.dumps(p["weights"]),
                notification_threshold=p["notification_threshold"],
                max_experience_years=p["max_experience_years"],
                allow_stretch_years=p["allow_stretch_years"],
                international_enabled=p["international_enabled"],
            )
        )
        created_counts["profiles"] += 1

    # 3. Seed notification settings
    if not db.query(NotificationSetting).first():
        db.add(
            NotificationSetting(
                min_score_alert=settings.default_notification_threshold,
                email_recipient=settings.email_to or "23b4224@iitb.ac.in",
            )
        )
        created_counts["settings"] += 1

    # 4. Seed 530+ global employers (skip full Excel rebuild if already seeded for instant startup)
    existing_count = db.query(Company).count()
    if existing_count < 500:
        existing_slugs = {row[0] for row in db.query(Company.slug).all()}
        seed_list = build_seed_companies_list()
        for item in seed_list:
            if item["slug"] in existing_slugs:
                continue
            db.add(
                Company(
                    name=item["name"],
                    slug=item["slug"],
                    industry=item["industry"],
                    sub_industry=item["sub_industry"],
                    headquarters=item["headquarters"],
                    countries_json=json.dumps(item["countries"]),
                    india_presence=item["india_presence"],
                    india_locations_json=json.dumps(item["india_locations"]),
                    career_page_url=item["career_page_url"],
                    ats_type=item["ats_type"],
                    ats_config_json=json.dumps(item["ats_config"]),
                    priority=item["priority"],
                    scan_interval_minutes=item["scan_interval_minutes"],
                    is_followed=item["is_followed"],
                    prestige_score=item["prestige_score"],
                    graduate_programs_json=json.dumps(item["graduate_programs"]),
                    overview=item["overview"],
                    crm_referral_count=item["crm_referral_count"],
                    hires_from_india_policy=item["hires_from_india_policy"],
                    hires_from_india_reason=item["hires_from_india_reason"],
                    monitoring_status=item["monitoring_status"],
                )
            )
            existing_slugs.add(item["slug"])
            created_counts["companies"] += 1
    else:
        # Upgrade existing companies if newly verified live ATS connectors were added
        created_counts["companies"] += sync_upgraded_ats_connectors(db)

    # 5. Pre-populate Vaibhav's 5 resume tracks in Resume Hub if empty
    if db.query(Resume).count() == 0:
        resumes_dir = APP_ROOT / "data" / "resumes"
        resumes_dir.mkdir(parents=True, exist_ok=True)
        src_map = {
            "Finance": ("Finance_Resume.tex", "Corporate Finance, IB & Valuation"),
            "Quant": ("Quant_Resume.tex", "Quant Trading & Research"),
            "Consulting": ("Consulting_Resume.tex", "Consulting & Strategy"),
            "Product": ("Product_Resume.tex", "Product Management & Ops"),
            "Tech": ("Tech_Resume.tex", "Tech, Data & AI"),
        }
        for track, (fname, label) in src_map.items():
            src_path = MISSION_ROOT / "Apping" / "Resumes" / fname
            dst_path = resumes_dir / fname
            text = RESUME_TRACKS.get(track, "")
            fsize = len(text.encode("utf-8"))
            if src_path.exists():
                raw = src_path.read_bytes()
                dst_path.write_bytes(raw)
                extracted = extract_text_from_resume_bytes(fname, raw)
                if len(extracted) > 40:
                    text = extracted
                fsize = len(raw)
            else:
                dst_path.write_text(text, encoding="utf-8")
            skills = extract_skills_from_resume_text(text, [])
            db.add(
                Resume(
                    name=label,
                    track=track,
                    filename=fname if src_path.exists() else f"{track}_Resume.txt",
                    file_path=str(dst_path),
                    extracted_text=text[:60000],
                    skills_json=json.dumps(skills),
                    file_size_bytes=fsize,
                    is_active=True,
                )
            )

    db.commit()
    return created_counts


def sync_upgraded_ats_connectors(db: Session) -> int:
    """Ensure newly verified live ATS connectors and India hiring policies are synced into existing DB."""
    added = 0
    existing_by_name = {c.name.lower(): c for c in db.query(Company).all()}
    for item in VERIFIED_LIVE_ATS_COMPANIES:
        (name, ind, sub_ind, hq, countries, india_pres, india_locs, career_url, ats_type, ats_cfg, prio, prestige, grad_progs, followed) = item
        pol, reason = classify_company_india_policy(name, hq, india_pres, ats_type)
        effective_prio = "excluded" if pol == "excluded_local_only" else prio
        comp = existing_by_name.get(name.lower())
        if comp:
            new_cfg = json.dumps(ats_cfg)
            comp.hires_from_india_policy = pol
            comp.hires_from_india_reason = reason
            comp.countries_json = json.dumps(countries)
            comp.career_page_url = career_url
            comp.is_followed = bool(comp.is_followed or followed)
            comp.prestige_score = max(int(comp.prestige_score or 0), int(prestige))
            if comp.ats_type != ats_type or comp.ats_config_json != new_cfg or comp.priority != effective_prio:
                comp.ats_type = ats_type
                comp.ats_config_json = new_cfg
                comp.priority = effective_prio
                comp.scan_interval_minutes = 10 if effective_prio == "high" else 45
                if pol == "excluded_local_only":
                    comp.monitoring_status = "paused_non_india"
                elif comp.monitoring_status in ("portal_link_only", "paused_non_india"):
                    comp.monitoring_status = "pending"
        else:
            import re
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "company"
            if db.query(Company).filter(Company.slug == slug).first():
                slug = f"{slug}-ats"
            db.add(
                Company(
                    name=name,
                    slug=slug,
                    industry=ind,
                    sub_industry=sub_ind,
                    headquarters=hq,
                    countries_json=json.dumps(countries),
                    india_presence=india_pres,
                    india_locations_json=json.dumps(india_locs),
                    career_page_url=career_url,
                    ats_type=ats_type,
                    ats_config_json=json.dumps(ats_cfg),
                    priority=effective_prio,
                    scan_interval_minutes=10 if effective_prio == "high" else (180 if effective_prio == "secondary" else 45),
                    is_followed=followed,
                    prestige_score=int(prestige),
                    graduate_programs_json=json.dumps(grad_progs),
                    overview=f"{name} — {sub_ind} ({hq}). Monitored via {ats_type.upper()} live connector.",
                    hires_from_india_policy=pol,
                    hires_from_india_reason=reason,
                    monitoring_status="paused_non_india" if pol == "excluded_local_only" else "pending",
                )
            )
            added += 1

    # Also classify all remaining companies in DB
    for comp in existing_by_name.values():
        pol, reason = classify_company_india_policy(comp.name, comp.headquarters, comp.india_presence, comp.ats_type)
        comp.hires_from_india_policy = pol
        comp.hires_from_india_reason = reason
        if pol == "excluded_local_only":
            comp.priority = "excluded"
            comp.monitoring_status = "paused_non_india"

    return added


def enforce_india_focus_cleanup(db: Session) -> Dict[str, int]:
    """Deactivate non-India local-only jobs and non-India roles at MNCs that only hire locally in India."""
    companies = db.query(Company).all()
    comp_map = {c.id: c for c in companies}
    active_jobs = db.query(Job).filter(Job.is_active == True).all()

    deactivated_excluded = 0
    deactivated_non_india_mnc = 0
    deactivated_no_visa = 0
    now = utcnow()

    for j in active_jobs:
        comp = comp_map.get(j.company_id)
        if not comp:
            continue
        pol = comp.hires_from_india_policy
        is_dubai = bool(j.is_dubai_uae or j.country == "UAE")
        if pol == "excluded_local_only":
            j.is_active = False
            j.is_expired = True
            j.expired_at = now
            j.lifecycle_status = "filtered_non_india"
            deactivated_excluded += 1
        elif pol == "dubai_finance_hub":
            if not (is_dubai or j.is_india or j.remote_from_india):
                j.is_active = False
                j.is_expired = True
                j.expired_at = now
                j.lifecycle_status = "filtered_non_india"
                deactivated_non_india_mnc += 1
        elif pol in ("indian_firm", "india_office"):
            if not (j.is_india or j.remote_from_india or is_dubai):
                j.is_active = False
                j.is_expired = True
                j.expired_at = now
                j.lifecycle_status = "filtered_non_india"
                deactivated_non_india_mnc += 1
        elif pol == "foreign_remote_ai":
            if not (j.remote_from_india or j.is_india or is_dubai) or (not is_dubai and j.visa_sponsorship == "no"):
                j.is_active = False
                j.is_expired = True
                j.expired_at = now
                j.lifecycle_status = "filtered_non_india"
                deactivated_non_india_mnc += 1
        elif pol == "global_india_sponsor":
            if not (j.is_india or j.remote_from_india or is_dubai) and j.visa_sponsorship == "no":
                j.is_active = False
                j.is_expired = True
                j.expired_at = now
                j.lifecycle_status = "filtered_non_india"
                deactivated_no_visa += 1

    db.flush()
    for comp in companies:
        active_cnt = db.query(Job).filter(Job.company_id == comp.id, Job.is_active == True).count()
        fresher_cnt = db.query(Job).filter(Job.company_id == comp.id, Job.is_active == True, Job.match_score >= 65).count()
        comp.jobs_count = active_cnt
        comp.fresher_jobs_count = fresher_cnt

    db.commit()
    return {
        "deactivated_excluded_firms": deactivated_excluded,
        "deactivated_non_india_mnc_roles": deactivated_non_india_mnc,
        "deactivated_no_visa_sponsor_roles": deactivated_no_visa,
    }


def profile_to_dict(profile: CandidateProfile, db: Optional[Session] = None) -> Dict[str, Any]:
    tracks = dict(json.loads(profile.resume_tracks_json or "{}"))
    skills = list(json.loads(profile.skills_json or "[]"))
    if db is not None:
        active_resumes = db.query(Resume).filter(Resume.is_active == True).all()
        if active_resumes:
            tracks = {}
            seen_sk = {s.lower() for s in skills}
            for r in active_resumes:
                label = f"{r.track} ({r.name})" if r.name and r.name != r.track else r.track
                tracks[label] = r.extracted_text
                for sk in json.loads(r.skills_json or "[]"):
                    if sk.lower() not in seen_sk:
                        skills.append(sk)
                        seen_sk.add(sk.lower())

    return {
        "full_name": profile.full_name,
        "institution": profile.institution,
        "degree": profile.degree,
        "branch": profile.branch,
        "minor": profile.minor,
        "graduation_year": profile.graduation_year,
        "cpi": profile.cpi,
        "experience_level": profile.experience_level,
        "geographic_base": profile.geographic_base,
        "target_industries": json.loads(profile.target_industries_json or "[]"),
        "target_roles": json.loads(profile.target_roles_json or "[]"),
        "skills": skills,
        "resume_tracks": tracks,
        "uploaded_resume_filename": profile.uploaded_resume_filename,
        "uploaded_resume_text": profile.uploaded_resume_text or "",
        "weights": json.loads(profile.weights_json or "{}"),
        "notification_threshold": profile.notification_threshold,
        "max_experience_years": profile.max_experience_years,
        "allow_stretch_years": profile.allow_stretch_years,
        "international_enabled": profile.international_enabled,
    }


def scan_company(
    db: Session,
    company: Company,
    profile_dict: Optional[Dict[str, Any]] = None,
    notify: bool = True,
    prefetched_result: Optional[Any] = None,
    prefetched_elapsed_ms: Optional[int] = None,
) -> Dict[str, Any]:
    if company.hires_from_india_policy == "excluded_local_only" or company.priority == "excluded":
        return {"company": company.name, "status": "skipped", "jobs_fetched": 0, "new_jobs": 0}
    connector = get_connector(company.ats_type)
    if not connector:
        return {"company": company.name, "status": "skipped", "jobs_fetched": 0, "new_jobs": 0}

    if profile_dict is None:
        prof = db.query(CandidateProfile).first()
        profile_dict = profile_to_dict(prof, db) if prof else DEFAULT_CANDIDATE_PROFILE

    notif_settings = db.query(NotificationSetting).first()

    started = utcnow()
    t0 = time.monotonic()
    run = ScanRun(
        company_id=company.id,
        source_name=company.name,
        ats_type=company.ats_type,
        started_at=started,
        status="running",
    )
    db.add(run)
    db.flush()

    if prefetched_result is not None:
        result = prefetched_result
        elapsed_ms = prefetched_elapsed_ms if prefetched_elapsed_ms is not None else 0
    else:
        ats_cfg = json.loads(company.ats_config_json or "{}")
        try:
            result = connector.fetch_jobs(company.name, ats_cfg, company.career_page_url)
        except Exception as exc:
            from ..connectors.base import ConnectorResult
            logger.exception("Unhandled connector failure for %s (%s): %s", company.name, company.ats_type, exc)
            result = ConnectorResult(status="error", error_message=str(exc)[:240])
        elapsed_ms = int((time.monotonic() - t0) * 1000)

    company.last_scan_at = utcnow()
    if result.status != "success":
        company.consecutive_failures += 1
        company.last_error = result.error_message
        company.monitoring_status = "rate_limited" if result.status == "rate_limited" else ("skipped" if result.status == "skipped" else "error")

        run.finished_at = utcnow()
        run.status = result.status
        run.error_message = result.error_message
        run.duration_ms = elapsed_ms

        if company.consecutive_failures == 3:
            create_system_notification(
                db,
                category="system_alert",
                title=f"Connector warning: {company.name} ({company.ats_type})",
                message=f"3 consecutive scan failures: {result.error_message}",
                priority="P1",
            )
        db.commit()
        return {"company": company.name, "status": result.status, "error": result.error_message, "jobs_fetched": 0, "new_jobs": 0}

    # Successful fetch
    company.consecutive_failures = 0
    company.last_error = None
    company.last_success_at = utcnow()
    company.monitoring_status = "active"

    now = utcnow()
    seen_job_ids = set()
    new_count = 0
    updated_count = 0
    expired_count = 0

    for raw in result.jobs:
        actual_company_name = raw.company_name_override or company.name
        fp = _make_fingerprint(actual_company_name, raw.title, raw.location_raw, raw.external_job_id, raw.official_apply_url)

        existing = None
        if raw.external_job_id and not raw.company_name_override:
            existing = db.query(Job).filter(Job.company_id == company.id, Job.external_job_id == raw.external_job_id).first()
        if not existing:
            existing = db.query(Job).filter(Job.fingerprint == fp).first()

        desc_hash = _hash_desc(raw.title, raw.description_text)

        if existing:
            pol = company.hires_from_india_policy
            existing_is_dubai = bool(existing.is_dubai_uae or existing.country == "UAE")
            if pol == "dubai_finance_hub" and not (existing_is_dubai or existing.is_india or existing.remote_from_india):
                continue
            if pol in ("indian_firm", "india_office") and not (existing.is_india or existing.remote_from_india or existing_is_dubai):
                continue
            if pol == "foreign_remote_ai" and (not (existing.is_india or existing.remote_from_india or existing_is_dubai) or (not existing_is_dubai and existing.visa_sponsorship == "no")):
                continue
            if pol == "global_india_sponsor" and not (existing.is_india or existing.remote_from_india or existing_is_dubai) and existing.visa_sponsorship == "no":
                continue

            seen_job_ids.add(existing.id)
            existing.last_seen_at = now
            existing.missed_scan_count = 0

            # Reopened vacancy?
            if existing.is_expired or not existing.is_active:
                existing.is_active = True
                existing.is_expired = False
                existing.expired_at = None
                existing.lifecycle_status = "reposted"
                db.add(JobChangeLog(job_id=existing.id, change_type="reopened", summary="Vacancy reappeared on official job board."))
                updated_count += 1
                if notify:
                    dispatch_job_notification(db, existing, company.is_followed, category="job_update", settings_row=notif_settings)
            elif existing.description_hash != desc_hash or existing.deadline_at != raw.deadline_at:
                analysis = score_and_analyze_job(
                    title=raw.title,
                    company_name=actual_company_name,
                    company_industry=company.industry,
                    company_prestige=company.prestige_score,
                    department=raw.department,
                    location_raw=raw.location_raw,
                    employment_type_raw=raw.employment_type,
                    desc_text=raw.description_text,
                    salary_raw_hint=raw.salary_raw,
                    profile=profile_dict,
                    company_policy=company.hires_from_india_policy,
                )
                prev_elig = existing.eligibility_status
                existing.description_html = raw.description_html
                existing.description_text = raw.description_text
                existing.description_hash = desc_hash
                existing.deadline_at = raw.deadline_at
                existing.lifecycle_status = "updated"
                _apply_analysis_to_job(existing, analysis, company.industry)

                change_kind = "eligibility_changed" if prev_elig != existing.eligibility_status else "updated_description"
                db.add(JobChangeLog(job_id=existing.id, change_type=change_kind, summary=f"Updated posting details (eligibility: {existing.eligibility_status})."))
                updated_count += 1
            continue

        # New job discovery
        analysis = score_and_analyze_job(
            title=raw.title,
            company_name=actual_company_name,
            company_industry=company.industry,
            company_prestige=company.prestige_score,
            department=raw.department,
            location_raw=raw.location_raw,
            employment_type_raw=raw.employment_type,
            desc_text=raw.description_text,
            salary_raw_hint=raw.salary_raw,
            profile=profile_dict,
            company_policy=company.hires_from_india_policy,
        )

        # Enforce researched India + Dubai hiring policy at ingestion time
        pol = company.hires_from_india_policy
        is_dubai = bool(analysis.get("is_dubai_uae"))
        if pol == "dubai_finance_hub" and not (is_dubai or analysis["is_india"] or analysis["remote_from_india"]):
            continue
        if pol in ("indian_firm", "india_office") and not (analysis["is_india"] or analysis["remote_from_india"] or is_dubai):
            continue
        if pol == "foreign_remote_ai" and (not (analysis["is_india"] or analysis["remote_from_india"] or is_dubai) or (not is_dubai and analysis["visa_sponsorship"] == "no")):
            continue
        if pol == "global_india_sponsor" and not (analysis["is_india"] or analysis["remote_from_india"] or is_dubai) and analysis["visa_sponsorship"] == "no":
            continue

        lifecycle = "newly_published" if (raw.posted_at and (now - raw.posted_at) <= timedelta(hours=48)) else "newly_discovered"
        job = Job(
            company_id=company.id,
            external_job_id=raw.external_job_id[:190],
            fingerprint=fp,
            title=raw.title[:295],
            company_name=actual_company_name[:175],
            department=raw.department[:175],
            industry=company.industry if company.ats_type != "public_feed" else analysis["industry_detected"],
            sub_industry=company.sub_industry,
            location_raw=raw.location_raw[:295],
            work_mode=raw.work_mode or analysis["work_mode"],
            official_apply_url=raw.official_apply_url[:695],
            source_name=raw.source_name[:115],
            source_type=raw.source_type,
            description_html=raw.description_html,
            description_text=raw.description_text,
            description_hash=desc_hash,
            posted_at=raw.posted_at,
            first_seen_at=now,
            last_seen_at=now,
            deadline_at=raw.deadline_at,
            is_active=True,
            is_expired=False,
            missed_scan_count=0,
            lifecycle_status=lifecycle,
        )
        _apply_analysis_to_job(job, analysis, job.industry)
        db.add(job)
        db.flush()
        seen_job_ids.add(job.id)
        new_count += 1

        if notify:
            dispatch_job_notification(db, job, company.is_followed, category="new_job", settings_row=notif_settings)

    # Expiry detection: mark missing active jobs after 2 consecutive successful scans missing them
    if len(result.jobs) > 0:
        active_company_jobs = db.query(Job).filter(Job.company_id == company.id, Job.is_active == True).all()
        for cj in active_company_jobs:
            if cj.id not in seen_job_ids:
                cj.missed_scan_count += 1
                if cj.missed_scan_count >= 2:
                    cj.is_active = False
                    cj.is_expired = True
                    cj.expired_at = now
                    cj.lifecycle_status = "expired"
                    expired_count += 1

    # Update company counts & velocity
    _update_company_metrics(db, company, new_count)

    run.finished_at = utcnow()
    run.status = "success"
    run.jobs_fetched = len(result.jobs)
    run.new_jobs = new_count
    run.updated_jobs = updated_count
    run.expired_jobs = expired_count
    run.duration_ms = elapsed_ms
    db.commit()

    return {
        "company": company.name,
        "status": "success",
        "jobs_fetched": len(result.jobs),
        "new_jobs": new_count,
        "updated_jobs": updated_count,
        "expired_jobs": expired_count,
        "duration_ms": elapsed_ms,
    }


def _apply_analysis_to_job(job: Job, analysis: Dict[str, Any], default_industry: str) -> None:
    job.country = analysis["country"]
    job.city = analysis["city"]
    job.is_india = analysis["is_india"]
    job.is_international = analysis["is_international"]
    if not job.work_mode or job.work_mode == "unknown":
        job.work_mode = analysis["work_mode"]
    job.employment_type = analysis["employment_type"]
    job.salary_raw = analysis["salary_raw"]
    job.experience_min_years = analysis["experience_min_years"]
    job.experience_max_years = analysis["experience_max_years"]
    job.experience_text = analysis["experience_text"]
    job.graduation_year_eligibility = analysis["graduation_year_eligibility"]
    job.min_qualification = analysis["min_qualification"]
    job.required_skills_json = json.dumps(analysis["required_skills"])
    job.matched_skills_json = json.dumps(analysis["matched_skills"])
    job.missing_skills_json = json.dumps(analysis["missing_skills"])
    job.recommended_resume_track = analysis["recommended_resume_track"]
    job.work_authorization_text = analysis["work_authorization_text"]
    job.citizenship_restrictions = analysis["citizenship_restrictions"]
    job.visa_sponsorship = analysis["visa_sponsorship"]
    job.relocation_supported = analysis["relocation_supported"]
    job.remote_from_india = analysis["remote_from_india"]
    job.eligibility_status = analysis["eligibility_status"]
    job.eligibility_reason = analysis["eligibility_reason"]
    job.match_score = analysis["match_score"]
    job.match_tier = analysis["match_tier"]
    job.score_breakdown_json = json.dumps(analysis["score_breakdown"])
    job.why_matches_json = json.dumps(analysis["why_matches"])
    job.disqualifying_factors_json = json.dumps(analysis["disqualifying_factors"])
    job.is_foreign_remote_ai = bool(analysis.get("is_foreign_remote_ai", False))
    job.ai_leverage_score = int(analysis.get("ai_leverage_score", 0))
    job.ai_income_category = str(analysis.get("ai_income_category", ""))
    job.ai_workflow_playbook = str(analysis.get("ai_workflow_playbook", ""))
    job.is_dubai_uae = bool(analysis.get("is_dubai_uae", False))
    job.is_dubai_finance = bool(analysis.get("is_dubai_finance", False))
    job.dubai_role_category = str(analysis.get("dubai_role_category", ""))
    job.is_emiratisation_only = bool(analysis.get("is_emiratisation_only", False))
    if not job.industry:
        job.industry = default_industry


def _update_company_metrics(db: Session, company: Company, new_jobs_added: int) -> None:
    active_cnt = db.query(Job).filter(Job.company_id == company.id, Job.is_active == True).count()
    fresher_cnt = (
        db.query(Job)
        .filter(Job.company_id == company.id, Job.is_active == True, Job.match_score >= 65)
        .count()
    )
    company.jobs_count = active_cnt
    company.fresher_jobs_count = fresher_cnt

    now = utcnow()
    seven_days_ago = now - timedelta(days=7)
    thirty_days_ago = now - timedelta(days=30)
    v7 = db.query(Job).filter(Job.company_id == company.id, Job.first_seen_at >= seven_days_ago).count()
    v30 = db.query(Job).filter(Job.company_id == company.id, Job.first_seen_at >= thirty_days_ago).count()
    company.velocity_7d = v7
    company.velocity_30d = v30

    avg_weekly = v30 / 4.0 if v30 > 0 else 0.0
    if v7 >= 5 and (avg_weekly == 0 or v7 > avg_weekly * 1.4):
        company.velocity_trend = "surging"
    elif v7 >= 2:
        company.velocity_trend = "active"
    elif active_cnt > 0:
        company.velocity_trend = "steady"
    else:
        company.velocity_trend = "quiet"

    today_str = now.strftime("%Y-%m-%d")
    snap = (
        db.query(VelocitySnapshot)
        .filter(VelocitySnapshot.company_id == company.id, VelocitySnapshot.snapshot_date == today_str)
        .first()
    )
    if snap:
        snap.active_jobs = active_cnt
        snap.fresher_jobs = fresher_cnt
        snap.new_jobs_added += new_jobs_added
    else:
        db.add(
            VelocitySnapshot(
                company_id=company.id,
                snapshot_date=today_str,
                active_jobs=active_cnt,
                fresher_jobs=fresher_cnt,
                new_jobs_added=new_jobs_added,
            )
        )


def run_batch_scan(
    db: Session,
    priority: Optional[str] = None,
    limit: Optional[int] = None,
    notify: bool = True,
) -> Dict[str, Any]:
    q = db.query(Company).filter(
        Company.ats_type != "direct_portal",
        Company.priority != "excluded",
        Company.hires_from_india_policy != "excluded_local_only",
    )
    if priority:
        q = q.filter(Company.priority == priority)
    q = q.order_by(Company.is_followed.desc(), Company.prestige_score.desc())
    if limit:
        q = q.limit(limit)

    companies = q.all()
    prof = db.query(CandidateProfile).first()
    profile_dict = profile_to_dict(prof, db) if prof else DEFAULT_CANDIDATE_PROFILE

    event_broker.publish_sync("scan_started", {"count": len(companies), "priority": priority or "all"})
    results = []
    totals = {"scanned": 0, "success": 0, "errors": 0, "jobs_fetched": 0, "new_jobs": 0}
    for comp in companies:
        res = scan_company(db, comp, profile_dict=profile_dict, notify=notify)
        results.append(res)
        totals["scanned"] += 1
        if res["status"] == "success":
            totals["success"] += 1
            totals["jobs_fetched"] += res.get("jobs_fetched", 0)
            totals["new_jobs"] += res.get("new_jobs", 0)
        elif res["status"] in ("error", "rate_limited"):
            totals["errors"] += 1

    event_broker.publish_sync("scan_finished", totals)
    return {"summary": totals, "details": results}


_REFRESH_LOCK = threading.Lock()
_LIVE_REFRESH_STATE: Dict[str, Any] = {
    "running": False,
    "scope": "latest",
    "progress_scanned": 0,
    "progress_total": 0,
    "current_source": "",
    "success": 0,
    "errors": 0,
    "jobs_fetched": 0,
    "new_jobs": 0,
    "updated_jobs": 0,
    "expired_jobs": 0,
    "started_at": None,
    "finished_at": None,
    "last_completed_at": None,
    "last_completed_ts": 0.0,
    "last_dubai_completed_at": None,
    "last_dubai_completed_ts": 0.0,
    "message": "Ready",
}


def get_dubai_finance_companies_query(db: Session):
    return db.query(Company).filter(
        Company.ats_type != "direct_portal",
        Company.priority != "excluded",
        Company.hires_from_india_policy != "excluded_local_only",
        or_(
            Company.hires_from_india_policy == "dubai_finance_hub",
            Company.countries_json.ilike("%UAE%"),
            Company.countries_json.ilike("%Dubai%"),
            Company.headquarters.ilike("%Dubai%"),
            Company.headquarters.ilike("%Abu Dhabi%"),
            Company.ats_config_json.ilike("%Dubai%"),
        ),
    )


def get_live_refresh_status() -> Dict[str, Any]:
    with _REFRESH_LOCK:
        return {k: v for k, v in _LIVE_REFRESH_STATE.items() if k not in ("last_completed_ts", "last_dubai_completed_ts")}


def should_start_live_refresh(force: bool = False, min_age_seconds: int = 120) -> Tuple[bool, str]:
    with _REFRESH_LOCK:
        if _LIVE_REFRESH_STATE["running"]:
            return False, "already_running"
        if not force and _LIVE_REFRESH_STATE["last_completed_ts"] > 0:
            age = time.time() - _LIVE_REFRESH_STATE["last_completed_ts"]
            if age < min_age_seconds:
                return False, "skipped_fresh"
        return True, "ok"


def _fetch_connector_worker(comp_id: int, name: str, ats_type: str, ats_cfg: Dict[str, Any], career_url: str):
    connector = get_connector(ats_type)
    if not connector:
        return comp_id, None, 0
    t0 = time.monotonic()
    try:
        res = connector.fetch_jobs(name, ats_cfg, career_url)
    except Exception as exc:
        from ..connectors.base import ConnectorResult
        res = ConnectorResult(status="error", error_message=str(exc)[:240])
    elapsed_ms = int((time.monotonic() - t0) * 1000)
    return comp_id, res, elapsed_ms


def run_live_refresh(
    db: Session,
    *,
    scope: str = "latest",
    limit: int = 40,
    notify: bool = True,
    max_workers: int = 10,
) -> Dict[str, Any]:
    """Fast concurrent live ATS refresh that prioritizes the stalest boards & public feeds."""
    with _REFRESH_LOCK:
        if _LIVE_REFRESH_STATE["running"]:
            return {"skipped": True, "reason": "already_running", "status": {k: v for k, v in _LIVE_REFRESH_STATE.items() if k != "last_completed_ts"}}
        _LIVE_REFRESH_STATE.update({
            "running": True,
            "scope": scope,
            "progress_scanned": 0,
            "progress_total": 0,
            "current_source": "Selecting live career boards...",
            "success": 0,
            "errors": 0,
            "jobs_fetched": 0,
            "new_jobs": 0,
            "updated_jobs": 0,
            "expired_jobs": 0,
            "started_at": utcnow().isoformat(),
            "finished_at": None,
            "message": "Fetching latest postings from live career boards...",
        })

    try:
        base_q = db.query(Company).filter(
            Company.ats_type != "direct_portal",
            Company.priority != "excluded",
            Company.hires_from_india_policy != "excluded_local_only",
        )

        if scope == "foreign_remote":
            selected = (
                base_q.filter(Company.hires_from_india_policy == "foreign_remote_ai")
                .order_by(Company.last_scan_at.asc().nullsfirst(), Company.prestige_score.desc())
                .all()
            )
        elif scope == "dubai_finance":
            selected = (
                get_dubai_finance_companies_query(db)
                .order_by(Company.last_scan_at.asc().nullsfirst(), Company.prestige_score.desc())
                .limit(max(1, limit))
                .all()
            )
        elif scope == "india":
            selected = (
                base_q.filter(Company.hires_from_india_policy.in_(["indian_firm", "india_office", "global_india_sponsor"]))
                .order_by(Company.last_scan_at.asc().nullsfirst(), Company.is_followed.desc(), Company.prestige_score.desc())
                .limit(max(1, limit))
                .all()
            )
        elif scope == "all":
            selected = (
                base_q.order_by(Company.last_scan_at.asc().nullsfirst(), Company.is_followed.desc(), Company.prestige_score.desc())
                .all()
            )
        else:
            # Default "latest": always include live public remote feeds + stalest high-value ATS boards
            public_feeds = base_q.filter(Company.ats_type == "public_feed").all()
            feed_ids = {c.id for c in public_feeds}
            ats_boards = (
                base_q.filter(Company.ats_type != "public_feed")
                .order_by(Company.last_scan_at.asc().nullsfirst(), Company.is_followed.desc(), Company.prestige_score.desc())
                .limit(max(1, limit - len(public_feeds)))
                .all()
            )
            selected = public_feeds + [c for c in ats_boards if c.id not in feed_ids]

        comp_by_id = {c.id: c for c in selected}
        total_boards = len(selected)
        with _REFRESH_LOCK:
            _LIVE_REFRESH_STATE["progress_total"] = total_boards
            _LIVE_REFRESH_STATE["current_source"] = f"Connecting to {total_boards} live ATS feeds..."

        event_broker.publish_sync("refresh_progress", get_live_refresh_status())

        prof = db.query(CandidateProfile).first()
        profile_dict = profile_to_dict(prof, db) if prof else DEFAULT_CANDIDATE_PROFILE

        fetch_jobs_spec = [
            (c.id, c.name, c.ats_type, json.loads(c.ats_config_json or "{}"), c.career_page_url)
            for c in selected
        ]

        totals = {
            "scanned": 0,
            "success": 0,
            "errors": 0,
            "jobs_fetched": 0,
            "new_jobs": 0,
            "updated_jobs": 0,
            "expired_jobs": 0,
        }

        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(max_workers, max(1, total_boards)))) as pool:
            futures = [pool.submit(_fetch_connector_worker, *spec) for spec in fetch_jobs_spec]
            for fut in concurrent.futures.as_completed(futures):
                comp_id, prefetched, elapsed_ms = fut.result()
                comp = comp_by_id.get(comp_id)
                if not comp:
                    continue
                if prefetched is None:
                    res = {"status": "skipped", "jobs_fetched": 0, "new_jobs": 0, "updated_jobs": 0, "expired_jobs": 0}
                else:
                    res = scan_company(
                        db,
                        comp,
                        profile_dict=profile_dict,
                        notify=notify,
                        prefetched_result=prefetched,
                        prefetched_elapsed_ms=elapsed_ms,
                    )

                totals["scanned"] += 1
                if res.get("status") == "success":
                    totals["success"] += 1
                    totals["jobs_fetched"] += int(res.get("jobs_fetched", 0))
                    totals["new_jobs"] += int(res.get("new_jobs", 0))
                    totals["updated_jobs"] += int(res.get("updated_jobs", 0))
                    totals["expired_jobs"] += int(res.get("expired_jobs", 0))
                elif res.get("status") in ("error", "rate_limited"):
                    totals["errors"] += 1

                with _REFRESH_LOCK:
                    _LIVE_REFRESH_STATE.update({
                        "progress_scanned": totals["scanned"],
                        "current_source": comp.name,
                        "success": totals["success"],
                        "errors": totals["errors"],
                        "jobs_fetched": totals["jobs_fetched"],
                        "new_jobs": totals["new_jobs"],
                        "updated_jobs": totals["updated_jobs"],
                        "expired_jobs": totals["expired_jobs"],
                        "message": f"Scanned {totals['scanned']}/{total_boards} boards • +{totals['new_jobs']} new",
                    })
                if totals["scanned"] % 3 == 0 or totals["scanned"] == total_boards:
                    event_broker.publish_sync("refresh_progress", get_live_refresh_status())

        run_expiry_and_deadline_maintenance(db)

        finished_iso = utcnow().isoformat()
        summary_msg = (
            f"Checked {totals['success']}/{total_boards} live boards • "
            f"+{totals['new_jobs']} new, {totals['updated_jobs']} updated, {totals['expired_jobs']} expired"
        )
        with _REFRESH_LOCK:
            _LIVE_REFRESH_STATE.update({
                "running": False,
                "finished_at": finished_iso,
                "last_completed_at": finished_iso,
                "last_completed_ts": time.time(),
                "current_source": "",
                "message": summary_msg,
            })
            if scope in ("dubai_finance", "all"):
                _LIVE_REFRESH_STATE["last_dubai_completed_at"] = finished_iso
                _LIVE_REFRESH_STATE["last_dubai_completed_ts"] = time.time()

        event_broker.publish_sync("scan_finished", {**totals, "scope": scope, "message": summary_msg, "finished_at": finished_iso})
        return {"skipped": False, "summary": totals, "status": get_live_refresh_status()}
    except Exception as exc:
        logger.exception("Live refresh failed: %s", exc)
        with _REFRESH_LOCK:
            _LIVE_REFRESH_STATE.update({
                "running": False,
                "finished_at": utcnow().isoformat(),
                "current_source": "",
                "message": f"Refresh error: {str(exc)[:180]}",
            })
        event_broker.publish_sync("scan_finished", {"error": str(exc)[:180], "new_jobs": 0})
        raise


def run_dubai_finance_scheduled_scan(db: Session, notify: bool = True) -> Dict[str, Any]:
    with _REFRESH_LOCK:
        if _LIVE_REFRESH_STATE["running"]:
            logger.info("Skipping scheduled Dubai finance scan because a live refresh is already running.")
            return {"skipped": True, "reason": "already_running"}
    res = run_live_refresh(db, scope="dubai_finance", limit=45, notify=notify)
    summary = res.get("summary") or {}
    logger.info(
        "Scheduled Dubai finance scan completed: scanned=%s, new_jobs=%s, updated=%s",
        summary.get("scanned", 0),
        summary.get("new_jobs", 0),
        summary.get("updated_jobs", 0),
    )
    return res


def rescore_all_active_jobs(db: Session) -> int:
    prof = db.query(CandidateProfile).first()
    profile_dict = profile_to_dict(prof, db) if prof else DEFAULT_CANDIDATE_PROFILE
    company_map = {c.id: c for c in db.query(Company).all()}
    jobs = db.query(Job).filter(Job.is_active == True).all()

    for job in jobs:
        comp = company_map.get(job.company_id)
        prestige = comp.prestige_score if comp else 75
        pol = comp.hires_from_india_policy if comp else "india_office"
        analysis = score_and_analyze_job(
            title=job.title,
            company_name=job.company_name,
            company_industry=job.industry,
            company_prestige=prestige,
            department=job.department,
            location_raw=job.location_raw,
            employment_type_raw=job.employment_type,
            desc_text=job.description_text,
            salary_raw_hint=job.salary_raw if job.salary_raw != "Not disclosed" else "",
            profile=profile_dict,
            company_policy=pol,
        )
        _apply_analysis_to_job(job, analysis, job.industry)

    db.commit()
    return len(jobs)


def run_expiry_and_deadline_maintenance(db: Session) -> Dict[str, int]:
    now = utcnow()
    soon_cutoff = now + timedelta(days=3)
    expired_by_deadline = 0
    closing_soon_marked = 0

    active_jobs = db.query(Job).filter(Job.is_active == True, Job.deadline_at != None).all()
    for job in active_jobs:
        if job.deadline_at and job.deadline_at < now:
            job.is_active = False
            job.is_expired = True
            job.expired_at = now
            job.lifecycle_status = "expired"
            expired_by_deadline += 1
        elif job.deadline_at and job.deadline_at <= soon_cutoff and job.lifecycle_status != "closing_soon":
            job.lifecycle_status = "closing_soon"
            closing_soon_marked += 1

    db.commit()
    return {"expired_by_deadline": expired_by_deadline, "closing_soon_marked": closing_soon_marked}
