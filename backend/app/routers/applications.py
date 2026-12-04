from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import Application, User, utcnow
from ..schemas import ApplicationCreate, ApplicationUpdate

router = APIRouter(prefix="/api/applications", tags=["applications"])

VALID_STATUSES = [
    "Discovered",
    "Shortlisted",
    "Eligibility Verification",
    "Application In Progress",
    "Applied",
    "Online Assessment",
    "Interview",
    "Offer",
    "Rejected",
    "Withdrawn",
]


def _serialize_app(a: Application) -> dict:
    now = utcnow()
    is_followup_due = bool(a.followup_date and a.followup_date <= now and a.status not in ("Rejected", "Withdrawn", "Offer"))
    return {
        "id": a.id,
        "job_id": a.job_id,
        "company_name": a.company_name,
        "role_title": a.role_title,
        "application_url": a.application_url,
        "status": a.status,
        "applied_at": a.applied_at.isoformat() if a.applied_at else None,
        "resume_version": a.resume_version,
        "referral_contact": a.referral_contact,
        "recruiter_contact": a.recruiter_contact,
        "assessment_deadline": a.assessment_deadline.isoformat() if a.assessment_deadline else None,
        "interview_date": a.interview_date.isoformat() if a.interview_date else None,
        "followup_date": a.followup_date.isoformat() if a.followup_date else None,
        "is_followup_due": is_followup_due,
        "notes": a.notes,
        "created_at": a.created_at.isoformat(),
        "updated_at": a.updated_at.isoformat(),
    }


@router.get("")
def list_applications(status_filter: Optional[str] = None, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Application)
    if status_filter:
        q = q.filter(Application.status == status_filter)
    rows = q.order_by(Application.updated_at.desc()).all()
    return {
        "statuses": VALID_STATUSES,
        "items": [_serialize_app(a) for a in rows],
    }


@router.post("")
def create_application(payload: ApplicationCreate, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid status. Must be one of {VALID_STATUSES}")
    app = Application(**payload.model_dump())
    db.add(app)
    db.commit()
    db.refresh(app)
    return _serialize_app(app)


@router.patch("/{app_id}")
def update_application(app_id: int, payload: ApplicationUpdate, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = db.query(Application).filter(Application.id == app_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    data = payload.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid status. Must be one of {VALID_STATUSES}")
    for k, v in data.items():
        setattr(app, k, v)
    db.commit()
    db.refresh(app)
    return _serialize_app(app)


@router.delete("/{app_id}")
def delete_application(app_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = db.query(Application).filter(Application.id == app_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    db.delete(app)
    db.commit()
    return {"ok": True}
