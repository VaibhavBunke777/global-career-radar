"""ATS Resume Studio API endpoints."""

import json
import os
from pathlib import Path
import re
import shutil
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..config import APP_ROOT
from ..database import get_db
from ..models import Resume, User
from ..routers.resumes import RESUMES_DIR, _serialize_resume, _sync_profile_skills_from_resumes
from ..services.ats_optimizer import (
    ATS_STUDIO_DIR,
    compile_custom_latex,
    evaluate_ats_score,
    export_ats_artifacts,
    extract_jd_benchmarks,
    run_iterative_ats_optimization,
    _build_grounded_skill_set,
    _structured_to_plain_text,
)
from ..services.monitor import rescore_all_active_jobs
from ..services.resume_parser import extract_skills_from_resume_text, extract_text_from_resume_bytes

router = APIRouter(prefix="/api/ats-studio", tags=["ats_studio"])


class RerenderRequest(BaseModel):
    structured_resume: Dict[str, Any]
    track: str = "Finance"
    custom_jd: str = ""
    target_score: int = 95


class CompileLatexRequest(BaseModel):
    run_id: str
    latex_source: str


@router.get("/jd-benchmarks")
def get_jd_benchmarks(
    track: str = "Finance",
    custom_jd: str = "",
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return extract_jd_benchmarks(db, track=track, custom_jd=custom_jd, max_jds=80)


@router.post("/optimize")
async def optimize_resume(
    file: Optional[UploadFile] = File(default=None),
    resume_id: Optional[int] = Form(default=None),
    track: str = Form(default="Finance"),
    custom_jd: str = Form(default=""),
    target_score: int = Form(default=95),
    max_iterations: int = Form(default=5),
    email: str = Form(default="23b4224@iitb.ac.in"),
    phone: str = Form(default=""),
    location: str = Form(default="Mumbai, India"),
    linkedin: str = Form(default=""),
    github: str = Form(default="https://github.com/VaibhavBunke777"),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_bytes = b""
    orig_name = ""
    extracted_text = ""

    if file is not None and (file.filename or ""):
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Uploaded file is empty")
        orig_name = Path(file.filename or "resume.pdf").name
        ext = orig_name.lower().rsplit(".", 1)[-1] if "." in orig_name else ""
        if ext not in {"pdf", "docx", "tex", "txt"}:
            raise HTTPException(status_code=400, detail="Supported formats: .pdf, .docx, .tex, .txt")
        extracted_text = extract_text_from_resume_bytes(orig_name, raw_bytes)
    elif resume_id is not None:
        r = db.query(Resume).filter(Resume.id == resume_id).first()
        if not r:
            raise HTTPException(status_code=404, detail="Selected resume not found")
        orig_name = r.filename or f"{r.name}.txt"
        extracted_text = r.extracted_text or ""
        if r.file_path and os.path.exists(r.file_path):
            raw_bytes = Path(r.file_path).read_bytes()
        else:
            raw_bytes = extracted_text.encode("utf-8", errors="ignore")
        if not extracted_text and raw_bytes:
            extracted_text = extract_text_from_resume_bytes(orig_name, raw_bytes)
    else:
        raise HTTPException(status_code=400, detail="Please upload a resume file or select an existing resume from My Resumes")

    if len(extracted_text.strip()) < 20 and len(raw_bytes) < 20:
        raise HTTPException(status_code=400, detail="Could not extract readable text from resume")

    result = run_iterative_ats_optimization(
        db,
        filename=orig_name,
        raw_bytes=raw_bytes,
        extracted_text=extracted_text,
        track=track,
        custom_jd=custom_jd,
        target_score=max(70, min(99, target_score)),
        max_iterations=max(1, min(6, max_iterations)),
        header_overrides={
            "email": email.strip(),
            "phone": phone.strip(),
            "location": location.strip(),
            "linkedin": linkedin.strip(),
            "github": github.strip(),
        },
    )
    return result


@router.post("/rerender")
def rerender_resume(
    payload: RerenderRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    import uuid
    jd_bench = extract_jd_benchmarks(db, track=payload.track, custom_jd=payload.custom_jd, max_jds=80)
    jd_keywords = [k["keyword"] for k in jd_bench["top_keywords"]]
    plain = _structured_to_plain_text(payload.structured_resume)
    verified = _build_grounded_skill_set(payload.structured_resume, plain)
    eval_res = evaluate_ats_score(payload.structured_resume, jd_keywords, {}, verified, is_baseline=False)

    run_id = uuid.uuid4().hex[:12]
    export_info = export_ats_artifacts(run_id, payload.structured_resume, payload.track, eval_res["total_score"], jd_bench)
    return {
        "run_id": run_id,
        "track": payload.track,
        "final": eval_res,
        "jd_benchmarks": jd_bench,
        "structured_resume": payload.structured_resume,
        **export_info,
    }


def _validate_run_dir(run_id: str) -> Path:
    if not re.match(r"^[a-zA-Z0-9_-]{6,32}$", run_id or ""):
        raise HTTPException(status_code=400, detail="Invalid run_id")
    run_dir = ATS_STUDIO_DIR / run_id
    if not run_dir.exists() or not run_dir.is_dir():
        raise HTTPException(status_code=404, detail="Optimization run not found")
    return run_dir


@router.get("/download/{run_id}/{fmt}")
def download_optimized_resume(
    run_id: str,
    fmt: str,
    _user: User = Depends(get_current_user),
):
    run_dir = _validate_run_dir(run_id)
    fmt_low = fmt.lower().strip()
    if fmt_low not in {"pdf", "docx", "tex"}:
        raise HTTPException(status_code=400, detail="Format must be pdf, docx, or tex")

    file_path = run_dir / f"resume_ats.{fmt_low}"
    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"{fmt_low.upper()} artifact not available for this run")

    meta_file = run_dir / "metadata.json"
    track_slug = "ATS"
    score_val = 95
    if meta_file.exists():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            track_slug = re.sub(r"[^a-zA-Z0-9]+", "_", meta.get("track", "ATS")).strip("_")
            score_val = int(meta.get("final_score", 95))
        except Exception:
            pass

    media_map = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "tex": "application/x-tex",
    }
    dl_name = f"Vaibhav_Bunke_{track_slug}_ATS{score_val}.{fmt_low}"
    return FileResponse(path=str(file_path), filename=dl_name, media_type=media_map[fmt_low])


@router.post("/compile-latex")
def compile_latex_source(
    payload: CompileLatexRequest,
    _user: User = Depends(get_current_user),
):
    _validate_run_dir(payload.run_id)
    if len((payload.latex_source or "").strip()) < 40:
        raise HTTPException(status_code=400, detail="LaTeX source cannot be empty")
    return compile_custom_latex(payload.run_id, payload.latex_source)


@router.get("/pdf-page/{run_id}/{page_num}")
def get_studio_pdf_page(
    run_id: str,
    page_num: int,
    _user: User = Depends(get_current_user),
):
    run_dir = _validate_run_dir(run_id)
    pg_file = run_dir / "pages" / f"page_{page_num}.png"
    if not pg_file.exists():
        raise HTTPException(status_code=404, detail="Compiled PDF page image not found")
    return FileResponse(path=str(pg_file), media_type="image/png", headers={"Cache-Control": "no-cache"})


@router.post("/save-to-library/{run_id}")
def save_optimized_to_library(
    run_id: str,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run_dir = _validate_run_dir(run_id)
    meta_file = run_dir / "metadata.json"
    if not meta_file.exists():
        raise HTTPException(status_code=404, detail="Run metadata not found")

    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    track = meta.get("track", "General")
    score_val = int(meta.get("final_score", 95))
    structured = meta.get("structured_resume", {})

    # Always save in LaTeX (.tex) format as requested
    src_tex = run_dir / "resume_ats.tex"
    if not src_tex.exists():
        raise HTTPException(status_code=404, detail="LaTeX (.tex) resume file not found")

    track_slug = re.sub(r"[^a-zA-Z0-9]+", "_", track).strip("_")
    dl_name = f"Vaibhav_Bunke_{track_slug}_ATS{score_val}.tex"
    RESUMES_DIR.mkdir(parents=True, exist_ok=True)
    target_path = RESUMES_DIR / f"{int(os.times().elapsed * 1000)}_{run_id}_{dl_name}"
    shutil.copy2(src_tex, target_path)

    raw_bytes = target_path.read_bytes()
    text = extract_text_from_resume_bytes(dl_name, raw_bytes)
    if len(text) < 40:
        text = _structured_to_plain_text(structured)
    skills = extract_skills_from_resume_text(text, [])

    row = Resume(
        name=f"{track} — ATS {score_val}+ LaTeX",
        track=track[:60] or "General",
        filename=dl_name[:250],
        file_path=str(target_path),
        extracted_text=text[:60000],
        skills_json=json.dumps(skills),
        file_size_bytes=len(raw_bytes),
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    _sync_profile_skills_from_resumes(db)
    rescored = rescore_all_active_jobs(db)
    return {
        "ok": True,
        "resume": _serialize_resume(row, db),
        "rescored_jobs": rescored,
    }
