import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..config import APP_ROOT
from ..database import get_db
from ..models import CandidateProfile, Job, Resume, User
from ..services.ats_optimizer import (
    PDFLATEX_PATH,
    compile_strict_one_page_pdf,
    parse_resume_to_structured,
    render_preview_html,
)
from ..services.monitor import rescore_all_active_jobs
from ..services.resume_parser import extract_skills_from_resume_text, extract_text_from_resume_bytes

router = APIRouter(prefix="/api/resumes", tags=["resumes"])

RESUMES_DIR = APP_ROOT / "data" / "resumes"
RESUMES_DIR.mkdir(parents=True, exist_ok=True)
RESUMES_PDF_CACHE_DIR = RESUMES_DIR / "_compiled_pdf"
RESUMES_PDF_CACHE_DIR.mkdir(parents=True, exist_ok=True)


class ResumeUpdateRequest(BaseModel):
    name: Optional[str] = None
    track: Optional[str] = None
    is_active: Optional[bool] = None


def _sync_profile_skills_from_resumes(db: Session) -> None:
    prof = db.query(CandidateProfile).first()
    if not prof:
        return
    base_skills = json.loads(prof.skills_json or "[]")
    active_resumes = db.query(Resume).filter(Resume.is_active == True).all()
    combined = list(base_skills)
    seen = {s.lower() for s in combined}
    for r in active_resumes:
        for sk in json.loads(r.skills_json or "[]"):
            if sk.lower() not in seen:
                combined.append(sk)
                seen.add(sk.lower())
    prof.skills_json = json.dumps(combined)
    db.commit()


def _serialize_resume(r: Resume, db: Session) -> dict:
    track_label = f"{r.track} ({r.name})" if r.name and r.name != r.track else r.track
    matched_cnt = (
        db.query(Job)
        .filter(
            Job.is_active == True,
            Job.recommended_resume_track.in_([track_label, r.track, r.name]),
        )
        .count()
    )
    return {
        "id": r.id,
        "name": r.name,
        "track": r.track,
        "filename": r.filename,
        "file_size_bytes": r.file_size_bytes,
        "is_active": r.is_active,
        "skills": json.loads(r.skills_json or "[]"),
        "text_preview": (r.extracted_text or "")[:1200],
        "characters_count": len(r.extracted_text or ""),
        "matched_jobs_count": matched_cnt,
        "has_file": bool(r.file_path and os.path.exists(r.file_path)),
        "uploaded_at": r.uploaded_at.isoformat(),
        "updated_at": r.updated_at.isoformat(),
    }


@router.get("")
def list_resumes(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Resume).order_by(Resume.is_active.desc(), Resume.uploaded_at.desc()).all()
    return {"items": [_serialize_resume(r, db) for r in rows]}


@router.post("/upload")
async def upload_resume(
    file: UploadFile = File(...),
    track: str = Form(default="General"),
    name: str = Form(default=""),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty file")

    orig_name = Path(file.filename or "resume.pdf").name
    ext = orig_name.lower().rsplit(".", 1)[-1] if "." in orig_name else ""
    if ext not in {"pdf", "docx", "tex", "txt"}:
        raise HTTPException(status_code=400, detail="Supported formats: .pdf, .docx, .tex, .txt")

    text = extract_text_from_resume_bytes(orig_name, raw_bytes)
    if len(text) < 20:
        raise HTTPException(status_code=400, detail="Could not extract readable text from resume")

    safe_stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", orig_name)
    RESUMES_DIR.mkdir(parents=True, exist_ok=True)
    target_path = RESUMES_DIR / f"{int(os.times().elapsed * 1000)}_{safe_stem}"
    target_path.write_bytes(raw_bytes)

    skills = extract_skills_from_resume_text(text, [])
    display_name = name.strip() or orig_name.rsplit(".", 1)[0]

    row = Resume(
        name=display_name[:155],
        track=track.strip()[:60] or "General",
        filename=orig_name[:250],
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


@router.patch("/{resume_id}")
def update_resume(
    resume_id: int,
    payload: ResumeUpdateRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    r = db.query(Resume).filter(Resume.id == resume_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(r, k, v)
    db.commit()
    db.refresh(r)

    _sync_profile_skills_from_resumes(db)
    rescored = rescore_all_active_jobs(db)
    return {"ok": True, "resume": _serialize_resume(r, db), "rescored_jobs": rescored}


@router.delete("/{resume_id}")
def delete_resume(resume_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(Resume).filter(Resume.id == resume_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found")
    if r.file_path and os.path.exists(r.file_path):
        try:
            os.remove(r.file_path)
        except OSError:
            pass
    db.delete(r)
    db.commit()

    _sync_profile_skills_from_resumes(db)
    rescored = rescore_all_active_jobs(db)
    return {"ok": True, "rescored_jobs": rescored}


def _ensure_compiled_pdf_for_resume(r: Resume) -> Optional[Path]:
    """Return an existing PDF resume or compile a strict 1-page single-column PDF from .tex/.docx/.txt."""
    if r.file_path and os.path.exists(r.file_path) and r.file_path.lower().endswith(".pdf"):
        return Path(r.file_path)

    cache_dir = RESUMES_PDF_CACHE_DIR / f"resume_{r.id}"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached_pdf = cache_dir / "resume_ats.pdf"
    v2_flag = cache_dir / "one_page_v2.flag"

    src_mtime = 0.0
    if r.file_path and os.path.exists(r.file_path):
        src_mtime = os.path.getmtime(r.file_path)
    db_mtime = r.updated_at.timestamp() if r.updated_at else 0.0
    newest_src = max(src_mtime, db_mtime)

    if v2_flag.exists() and cached_pdf.exists() and os.path.getmtime(cached_pdf) >= newest_src and cached_pdf.stat().st_size > 1000:
        return cached_pdf

    if not os.path.exists(PDFLATEX_PATH):
        return None

    raw_bytes = b""
    if r.file_path and os.path.exists(r.file_path):
        raw_bytes = Path(r.file_path).read_bytes()
    else:
        raw_bytes = (r.extracted_text or "").encode("utf-8", errors="ignore")

    extracted = r.extracted_text or ""
    if not extracted and raw_bytes:
        extracted = extract_text_from_resume_bytes(r.filename or f"{r.name}.txt", raw_bytes)

    structured, _ = parse_resume_to_structured(
        r.filename or f"{r.name}.txt",
        raw_bytes,
        extracted,
        {"full_name": "Vaibhav Bunke", "email": "23b4224@iitb.ac.in", "location": "Mumbai, India"},
    )
    res = compile_strict_one_page_pdf(structured, cache_dir)
    if res["pdf_available"] and cached_pdf.exists():
        v2_flag.write_text(f"pages={res['pdf_pages']}", encoding="utf-8")
        return cached_pdf
    return None


def _find_gs_binary() -> Optional[str]:
    found = shutil.which("gs")
    if found:
        return found
    for cand in ("/opt/homebrew/bin/gs", "/usr/local/bin/gs"):
        if os.path.exists(cand):
            return cand
    return None


def _ensure_pdf_page_images(r: Resume) -> List[Path]:
    """Render each page of the resume's PDF to crisp 180-DPI PNG images via Ghostscript."""
    pdf_path = _ensure_compiled_pdf_for_resume(r)
    if not pdf_path or not pdf_path.exists():
        return []

    pages_dir = RESUMES_PDF_CACHE_DIR / f"resume_{r.id}" / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)

    pdf_mtime = os.path.getmtime(pdf_path)
    existing = sorted(
        pages_dir.glob("page_*.png"),
        key=lambda p: int(re.search(r"page_(\d+)\.png", p.name).group(1)) if re.search(r"page_(\d+)\.png", p.name) else 0,
    )
    if existing and all(os.path.getmtime(p) >= pdf_mtime and p.stat().st_size > 500 for p in existing):
        return existing

    gs_bin = _find_gs_binary()
    if not gs_bin:
        return []

    for stale in pages_dir.glob("page_*.png"):
        try:
            stale.unlink()
        except OSError:
            pass

    try:
        proc = subprocess.run(
            [
                gs_bin,
                "-dSAFER",
                "-dBATCH",
                "-dNOPAUSE",
                "-sDEVICE=png16m",
                "-r180",
                f"-sOutputFile={pages_dir}/page_%d.png",
                str(pdf_path),
            ],
            capture_output=True,
            text=True,
            timeout=25,
        )
        if proc.returncode != 0:
            return []
    except Exception:
        return []

    return sorted(
        pages_dir.glob("page_*.png"),
        key=lambda p: int(re.search(r"page_(\d+)\.png", p.name).group(1)) if re.search(r"page_(\d+)\.png", p.name) else 0,
    )


@router.get("/{resume_id}/pdf-pages")
def get_resume_pdf_pages(resume_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(Resume).filter(Resume.id == resume_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found")
    pages = _ensure_pdf_page_images(r)
    if not pages:
        raise HTTPException(status_code=404, detail="Could not render PDF preview pages for this resume")
    ver = int(os.path.getmtime(pages[0]))
    return {
        "resume_id": r.id,
        "page_count": len(pages),
        "pages": [f"/api/resumes/{r.id}/pdf-page/{i}?v={ver}" for i in range(1, len(pages) + 1)],
        "inline_pdf_url": f"/api/resumes/{r.id}/inline-pdf",
        "download_pdf_url": f"/api/resumes/{r.id}/download?as_pdf=true",
    }


@router.get("/{resume_id}/pdf-page/{page_num}")
def get_resume_pdf_page_image(
    resume_id: int,
    page_num: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    r = db.query(Resume).filter(Resume.id == resume_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found")
    pages = _ensure_pdf_page_images(r)
    if page_num < 1 or page_num > len(pages):
        raise HTTPException(status_code=404, detail="PDF page not found")
    return FileResponse(
        path=str(pages[page_num - 1]),
        media_type="image/png",
        headers={"Cache-Control": "no-cache"},
    )


@router.get("/{resume_id}/preview")
def preview_resume(resume_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(Resume).filter(Resume.id == resume_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found")

    orig_name = r.filename or f"{r.name}.txt"
    ext = orig_name.lower().rsplit(".", 1)[-1] if "." in orig_name else "txt"
    has_disk_file = bool(r.file_path and os.path.exists(r.file_path))
    raw_bytes = Path(r.file_path).read_bytes() if has_disk_file else (r.extracted_text or "").encode("utf-8", errors="ignore")

    raw_latex = ""
    if ext == "tex" and raw_bytes:
        raw_latex = raw_bytes.decode("utf-8", errors="ignore")

    extracted = r.extracted_text or ""
    if not extracted and raw_bytes:
        extracted = extract_text_from_resume_bytes(orig_name, raw_bytes)

    structured, _ = parse_resume_to_structured(
        orig_name,
        raw_bytes,
        extracted,
        {"full_name": "Vaibhav Bunke", "email": "23b4224@iitb.ac.in", "location": "Mumbai, India"},
    )
    preview_html = render_preview_html(structured)
    has_pdf = (ext == "pdf" and has_disk_file)
    can_compile_pdf = os.path.exists(PDFLATEX_PATH)

    return {
        "id": r.id,
        "name": r.name,
        "track": r.track,
        "filename": orig_name,
        "ext": ext,
        "has_pdf": has_pdf,
        "can_compile_pdf": can_compile_pdf,
        "inline_pdf_url": f"/api/resumes/{r.id}/inline-pdf",
        "pdf_pages_endpoint": f"/api/resumes/{r.id}/pdf-pages",
        "download_url": f"/api/resumes/{r.id}/download",
        "download_pdf_url": f"/api/resumes/{r.id}/download?as_pdf=true",
        "preview_html": preview_html,
        "raw_latex": raw_latex,
        "extracted_text": extracted,
        "skills": json.loads(r.skills_json or "[]"),
    }


@router.get("/{resume_id}/inline-pdf")
def inline_pdf_resume(resume_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(Resume).filter(Resume.id == resume_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found")
    pdf_path = _ensure_compiled_pdf_for_resume(r)
    if not pdf_path or not pdf_path.exists():
        raise HTTPException(status_code=404, detail="Compiled PDF preview not available for this resume")
    stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", (r.filename or r.name).rsplit(".", 1)[0])
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{stem}.pdf"'},
    )


@router.get("/{resume_id}/download")
def download_resume(
    resume_id: int,
    as_pdf: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    r = db.query(Resume).filter(Resume.id == resume_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found")

    orig_name = r.filename or f"{r.name}.txt"
    stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", orig_name.rsplit(".", 1)[0]) or f"resume_{r.id}"

    if as_pdf:
        pdf_path = _ensure_compiled_pdf_for_resume(r)
        if not pdf_path or not pdf_path.exists():
            raise HTTPException(status_code=404, detail="Could not compile PDF version for this resume")
        dl_pdf = f"{stem}.pdf"
        return FileResponse(
            path=str(pdf_path),
            filename=dl_pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{dl_pdf}"'},
        )

    if r.file_path and os.path.exists(r.file_path):
        ext = orig_name.lower().rsplit(".", 1)[-1] if "." in orig_name else "txt"
        media_map = {
            "pdf": "application/pdf",
            "tex": "application/x-tex",
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "txt": "text/plain; charset=utf-8",
        }
        safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", orig_name)
        return FileResponse(
            path=r.file_path,
            filename=safe_name,
            media_type=media_map.get(ext, "application/octet-stream"),
            headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
        )

    fallback_txt = f"{stem}.txt"
    return Response(
        content=(r.extracted_text or "").encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fallback_txt}"'},
    )
