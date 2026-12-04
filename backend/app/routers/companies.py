import json
import re
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import Company, Job, User, VelocitySnapshot
from ..schemas import CompanyCreate, CompanyUpdate
from ..services.crm_bridge import get_company_referral_leads
from ..services.monitor import scan_company

router = APIRouter(prefix="/api/companies", tags=["companies"])


def _serialize_company(c: Company) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "slug": c.slug,
        "industry": c.industry,
        "sub_industry": c.sub_industry,
        "headquarters": c.headquarters,
        "countries": json.loads(c.countries_json or "[]"),
        "india_presence": c.india_presence,
        "india_locations": json.loads(c.india_locations_json or "[]"),
        "career_page_url": c.career_page_url,
        "ats_type": c.ats_type,
        "ats_config": json.loads(c.ats_config_json or "{}"),
        "priority": c.priority,
        "scan_interval_minutes": c.scan_interval_minutes,
        "is_followed": c.is_followed,
        "prestige_score": c.prestige_score,
        "graduate_programs": json.loads(c.graduate_programs_json or "[]"),
        "overview": c.overview,
        "crm_referral_count": c.crm_referral_count,
        "hires_from_india_policy": c.hires_from_india_policy,
        "hires_from_india_reason": c.hires_from_india_reason,
        "monitoring_status": c.monitoring_status,
        "last_scan_at": c.last_scan_at.isoformat() if c.last_scan_at else None,
        "last_success_at": c.last_success_at.isoformat() if c.last_success_at else None,
        "last_error": c.last_error,
        "consecutive_failures": c.consecutive_failures,
        "jobs_count": c.jobs_count,
        "fresher_jobs_count": c.fresher_jobs_count,
        "velocity_7d": c.velocity_7d,
        "velocity_30d": c.velocity_30d,
        "velocity_trend": c.velocity_trend,
    }


@router.get("")
def list_companies(
    q: Optional[str] = None,
    industry: Optional[str] = None,
    ats_type: Optional[str] = None,
    priority: Optional[str] = None,
    followed_only: bool = False,
    india_only: bool = False,
    live_ats_only: bool = False,
    hires_from_india_policy: Optional[str] = None,
    include_excluded: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=40, ge=1, le=200),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Company)
    if not include_excluded and not hires_from_india_policy:
        query = query.filter(Company.hires_from_india_policy != "excluded_local_only")
    if hires_from_india_policy:
        query = query.filter(Company.hires_from_india_policy == hires_from_india_policy)
    if q and q.strip():
        t = f"%{q.strip()}%"
        query = query.filter(or_(Company.name.ilike(t), Company.industry.ilike(t), Company.sub_industry.ilike(t), Company.headquarters.ilike(t)))
    if industry:
        query = query.filter(Company.industry.ilike(f"%{industry}%"))
    if ats_type:
        query = query.filter(Company.ats_type == ats_type)
    if priority:
        query = query.filter(Company.priority == priority)
    if followed_only:
        query = query.filter(Company.is_followed == True)
    if india_only:
        query = query.filter(Company.india_presence == True)
    if live_ats_only:
        query = query.filter(Company.ats_type != "direct_portal")

    total = query.count()
    rows = (
        query.order_by(Company.is_followed.desc(), Company.fresher_jobs_count.desc(), Company.jobs_count.desc(), Company.prestige_score.desc(), Company.name.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_serialize_company(c) for c in rows],
    }


@router.get("/{company_id}")
def get_company_detail(company_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(Company).filter(Company.id == company_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Company not found")

    data = _serialize_company(c)
    recent_jobs = (
        db.query(Job)
        .filter(Job.company_id == c.id, Job.is_active == True)
        .order_by(Job.match_score.desc(), Job.first_seen_at.desc())
        .limit(20)
        .all()
    )
    snaps = (
        db.query(VelocitySnapshot)
        .filter(VelocitySnapshot.company_id == c.id)
        .order_by(VelocitySnapshot.snapshot_date.asc())
        .limit(30)
        .all()
    )
    data["recent_jobs"] = [
        {
            "id": j.id,
            "title": j.title,
            "location_raw": j.location_raw,
            "match_score": j.match_score,
            "eligibility_status": j.eligibility_status,
            "official_apply_url": j.official_apply_url,
            "first_seen_at": j.first_seen_at.isoformat(),
        }
        for j in recent_jobs
    ]
    data["velocity_history"] = [
        {"date": s.snapshot_date, "active_jobs": s.active_jobs, "fresher_jobs": s.fresher_jobs, "new_jobs_added": s.new_jobs_added}
        for s in snaps
    ]
    data["crm_referrals"] = get_company_referral_leads(c.name, limit=10)
    return data


@router.post("")
def create_company(payload: CompanyCreate, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    slug = re.sub(r"[^a-z0-9]+", "-", payload.name.lower()).strip("-") or "company"
    if db.query(Company).filter(or_(Company.name == payload.name, Company.slug == slug)).first():
        raise HTTPException(status_code=400, detail="Company with this name already exists")

    c = Company(
        name=payload.name.strip(),
        slug=slug,
        industry=payload.industry,
        sub_industry=payload.sub_industry,
        headquarters=payload.headquarters,
        countries_json=json.dumps(payload.countries),
        india_presence=payload.india_presence,
        india_locations_json=json.dumps(payload.india_locations),
        career_page_url=payload.career_page_url,
        ats_type=payload.ats_type,
        ats_config_json=json.dumps(payload.ats_config),
        priority=payload.priority,
        scan_interval_minutes=payload.scan_interval_minutes,
        is_followed=payload.is_followed,
        prestige_score=payload.prestige_score,
        graduate_programs_json=json.dumps(payload.graduate_programs),
        overview=payload.overview,
        monitoring_status="pending" if payload.ats_type != "direct_portal" else "portal_link_only",
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return _serialize_company(c)


@router.patch("/{company_id}")
def update_company(company_id: int, payload: CompanyUpdate, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(Company).filter(Company.id == company_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Company not found")

    data = payload.model_dump(exclude_unset=True)
    json_fields = {
        "countries": "countries_json",
        "india_locations": "india_locations_json",
        "ats_config": "ats_config_json",
        "graduate_programs": "graduate_programs_json",
    }
    for k, v in data.items():
        if k in json_fields:
            setattr(c, json_fields[k], json.dumps(v))
        else:
            setattr(c, k, v)
    db.commit()
    db.refresh(c)
    return _serialize_company(c)


@router.post("/{company_id}/follow")
def toggle_follow(company_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(Company).filter(Company.id == company_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Company not found")
    c.is_followed = not c.is_followed
    db.commit()
    return {"id": c.id, "is_followed": c.is_followed}


@router.post("/{company_id}/scan")
def scan_single_company(company_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(Company).filter(Company.id == company_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Company not found")
    return scan_company(db, c, notify=True)


@router.delete("/{company_id}")
def delete_company(company_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(Company).filter(Company.id == company_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Company not found")
    db.delete(c)
    db.commit()
    return {"ok": True}
