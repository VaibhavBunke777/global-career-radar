import json
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import CandidateProfile, User
from ..schemas import ProfileUpdateRequest
from ..services.monitor import profile_to_dict, rescore_all_active_jobs
from ..services.resume_parser import extract_skills_from_resume_text, extract_text_from_resume_bytes

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("")
def get_profile(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.query(CandidateProfile).first()
    if not p:
        raise HTTPException(status_code=404, detail="Profile not found")
    data = profile_to_dict(p, db)
    data["uploaded_resume_preview"] = (p.uploaded_resume_text or "")[:1200]
    data.pop("uploaded_resume_text", None)
    return data


@router.patch("")
def update_profile(payload: ProfileUpdateRequest, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.query(CandidateProfile).first()
    if not p:
        raise HTTPException(status_code=404, detail="Profile not found")

    updates = payload.model_dump(exclude_unset=True)
    if "target_industries" in updates:
        p.target_industries_json = json.dumps(updates.pop("target_industries"))
    if "target_roles" in updates:
        p.target_roles_json = json.dumps(updates.pop("target_roles"))
    if "skills" in updates:
        p.skills_json = json.dumps(updates.pop("skills"))
    if "weights" in updates:
        p.weights_json = json.dumps(updates.pop("weights"))

    for k, v in updates.items():
        setattr(p, k, v)
    db.commit()

    rescored = rescore_all_active_jobs(db)
    return {"ok": True, "rescored_jobs": rescored, "profile": get_profile(_user, db)}


@router.post("/upload-resume")
async def upload_resume(
    file: UploadFile = File(...),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p = db.query(CandidateProfile).first()
    if not p:
        raise HTTPException(status_code=404, detail="Profile not found")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty file")

    text = extract_text_from_resume_bytes(file.filename or "resume.txt", raw_bytes)
    if len(text) < 20:
        raise HTTPException(status_code=400, detail="Could not extract readable text from resume")

    existing_skills = json.loads(p.skills_json or "[]")
    updated_skills = extract_skills_from_resume_text(text, existing_skills)

    p.uploaded_resume_filename = file.filename
    p.uploaded_resume_text = text[:40000]
    p.skills_json = json.dumps(updated_skills)
    db.commit()

    rescored = rescore_all_active_jobs(db)
    return {
        "ok": True,
        "filename": file.filename,
        "characters_extracted": len(text),
        "skills_count": len(updated_skills),
        "rescored_jobs": rescored,
    }


@router.post("/rescore")
def trigger_rescore(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cnt = rescore_all_active_jobs(db)
    return {"ok": True, "rescored_jobs": cnt}
