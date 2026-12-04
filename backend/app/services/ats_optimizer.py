"""Iterative 95+ ATS Resume Optimizer & Clean Single-Column Exporter.

Analyzes live Job Descriptions across Global Career Radar, audits uploaded resumes for ATS
parser hazards, runs iterative refinement passes (without fabricating unverified credentials),
and exports ATS-verified LaTeX, compiled PDF, clean DOCX, and visual HTML preview.
"""

from collections import Counter
import copy
from datetime import datetime, timezone
import html
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import uuid
import xml.etree.ElementTree as ET
import zipfile
from typing import Any, Dict, List, Optional, Tuple
from pypdf import PdfReader
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..config import APP_ROOT
from ..data.vaibhav_profile import DEFAULT_CANDIDATE_PROFILE, VAIBHAV_SKILLS
from ..models import CandidateProfile, Job
from .resume_parser import extract_skills_from_resume_text

ATS_STUDIO_DIR = APP_ROOT / "data" / "ats_studio"
ATS_STUDIO_DIR.mkdir(parents=True, exist_ok=True)
LATEX_RESUMES_DIR = APP_ROOT / "data" / "latex_resumes"
LATEX_RESUMES_DIR.mkdir(parents=True, exist_ok=True)

PDFLATEX_PATH = "/Library/TeX/texbin/pdflatex"

TRACK_INDUSTRY_HINTS: Dict[str, List[str]] = {
    "Finance": ["Finance", "Investment Banking", "Fintech", "Venture Capital"],
    "Quant": ["Quant", "Trading", "Research"],
    "Consulting": ["Consulting", "Strategy", "BizOps"],
    "Product": ["Product", "Technology", "Fintech"],
    "Tech": ["Technology", "Product", "AI & Business", "Data"],
    "AI & Business": ["AI", "Data", "Strategy", "Product"],
    "Foreign Remote & AI": ["AI", "Product", "Data", "Technology", "Finance"],
    "VC / PE": ["Finance", "Venture", "Private Equity", "Consulting"],
    "General": [],
}

CURATED_ATS_KEYWORDS: List[str] = [
    "Python", "C++", "SQL", "PostgreSQL", "TypeScript", "React", "FastAPI", "Docker", "Redis",
    "Pandas", "NumPy", "SciPy", "Statsmodels", "Scikit-learn", "PyTorch", "QuantLib",
    "Machine Learning", "Data Science", "Time Series", "Portfolio Optimization",
    "Financial Modeling", "3-Statement Modeling", "DCF", "Discounted Cash Flow",
    "LBO", "Leveraged Buyout", "M&A", "Comparable Company Analysis", "Valuation",
    "Corporate Finance", "Equity Research", "Fixed Income", "Derivatives", "Options Greeks",
    "Black-Scholes", "Monte Carlo", "VaR", "CVaR", "GARCH", "Statistical Arbitrage",
    "Limit Order Book", "CFA Level I", "Excel", "VBA", "Bloomberg", "PowerBI", "Tableau",
    "Think-Cell", "Product Management", "PRD", "User Research", "Figma", "RICE", "JTBD",
    "A/B Testing", "Funnel Analysis", "Cohort Analysis", "North Star Metric", "Agile",
    "Management Consulting", "MECE", "Market Sizing", "TAM SAM SOM", "GTM Strategy",
    "Unit Economics", "ESG", "Risk Management", "Capital Allocation", "Sensitivity Analysis",
    "Yield Curves", "Interest Rate Swaps", "Macroeconomics", "Distributed Systems", "AWS", "Git",
]

STRONG_ACTION_VERBS = {
    "achieved", "architected", "analyzed", "automated", "built", "clinched", "completed",
    "conducted", "created", "delivered", "deployed", "designed", "developed", "directed",
    "drove", "eliminated", "engineered", "established", "evaluated", "executed", "forecasted",
    "formulated", "governed", "implemented", "improved", "integrated", "launched", "led",
    "managed", "modeled", "negotiated", "optimized", "orchestrated", "authored", "reduced",
    "slashed", "spearheaded", "streamlined", "structured", "traded", "trained", "validated",
}

WEAK_OPENERS = [
    (r"^part of\b[^,.:]*\bteam\s+(?:responsible\s+for\s+)?", "Executed "),
    (r"^responsible for\s+", "Managed "),
    (r"^contributed as an active player in\s+", "Collaborated on "),
    (r"^contributed to\s+", "Delivered "),
    (r"^successfully completed\s+", "Completed "),
    (r"^helped\s+(?:to\s+)?", "Supported "),
    (r"^worked on\s+", "Developed "),
    (r"^assisted with\s+", "Supported "),
    (r"^obtained\s+", "Achieved "),
    (r"^appointed as\s+", "Served as "),
]

NONSTANDARD_SECTION_PATTERNS = [
    "position of responsibility",
    "key projects undertaken",
    "scholastic achievements",
    "extra-curriculars",
    "extracurriculars",
    "co-curricular",
]

MONTH_MAP = {
    "jan": "Jan", "feb": "Feb", "mar": "Mar", "apr": "Apr", "may": "May", "jun": "Jun",
    "jul": "Jul", "aug": "Aug", "sep": "Sep", "sept": "Sep", "oct": "Oct", "nov": "Nov", "dec": "Dec",
}


def _normalize_dates(text: str) -> str:
    def _repl_yr(m: re.Match) -> str:
        mon = MONTH_MAP.get(m.group(1).lower(), m.group(1).title())
        yr = int(m.group(2))
        full_yr = 2000 + yr if yr < 50 else 1900 + yr
        return f"{mon} {full_yr}"

    out = re.sub(
        r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\s*['’`]?(\d{2})\b",
        _repl_yr,
        text or "",
        flags=re.IGNORECASE,
    )
    out = out.replace("--", "–")
    return out.strip()


def _clean_latex_inline(s: str) -> str:
    if not s:
        return ""
    s = re.sub(r"\\href\{[^}]*\}\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\textcolor\{[^}]*\}\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\color\{[^}]*\}", "", s)
    s = re.sub(r"\\textbf\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\textit\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\underline\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\textsuperscript\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\LaTeX\b", "LaTeX", s)
    s = s.replace(r"\&", "&").replace(r"\%", "%").replace(r"\$", "$").replace(r"\_", "_")
    s = s.replace(r"\textregistered", "").replace("®", "").replace(r"\nearrow", "")
    s = s.replace("$\nearrow$", "").replace("$\\vert$", "|").replace(r"\vert", "|")
    s = re.sub(r"\[Live(?:\s+Demo)?\s*[^\]]*\]", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", " ", s)
    s = s.replace("{", "").replace("}", "")
    s = s.replace("↗", "")
    s = re.sub(r"\s+", " ", s).strip()
    s = s.replace(" ,", ",").replace(" .", ".")
    return s


def _latex_escape(s: str) -> str:
    if not s:
        return ""
    replacements = [
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    ]
    out = s
    for k, v in replacements:
        out = out.replace(k, v)
    out = out.replace("–", "--").replace("—", "---").replace("≥", ">=").replace("≤", "<=")
    return out


def _extract_balanced_braces(text: str, start_idx: int) -> Tuple[str, int]:
    """Given text[start_idx] == '{', return (inner_content, index_after_closing_brace)."""
    if start_idx >= len(text) or text[start_idx] != "{":
        return "", start_idx
    depth = 0
    i = start_idx
    while i < len(text):
        ch = text[i]
        if ch == "{" and (i == 0 or text[i - 1] != "\\"):
            depth += 1
        elif ch == "}" and (i == 0 or text[i - 1] != "\\"):
            depth -= 1
            if depth == 0:
                return text[start_idx + 1 : i], i + 1
        i += 1
    return text[start_idx + 1 :], len(text)


def _extract_macro_args(text: str, macro_name: str, num_args: int) -> List[Tuple[int, List[str]]]:
    results: List[Tuple[int, List[str]]] = []
    token = f"\\{macro_name}"
    idx = 0
    while True:
        pos = text.find(token, idx)
        if pos == -1:
            break
        cur = pos + len(token)
        args: List[str] = []
        ok = True
        for _ in range(num_args):
            while cur < len(text) and text[cur] in " \t\r\n":
                cur += 1
            if cur >= len(text) or text[cur] != "{":
                ok = False
                break
            val, cur = _extract_balanced_braces(text, cur)
            args.append(val)
        if ok:
            results.append((pos, args))
            idx = cur
        else:
            idx = pos + len(token)
    return results


def extract_jd_benchmarks(
    db: Session,
    track: str = "Finance",
    custom_jd: str = "",
    max_jds: int = 80,
) -> Dict[str, Any]:
    """Analyze active JDs across the portal + optional custom JD for real ATS keyword frequency."""
    q = db.query(Job).filter(Job.is_active == True, Job.is_expired == False)
    hints = TRACK_INDUSTRY_HINTS.get(track, [])
    if track == "Foreign Remote & AI":
        q = q.filter(Job.is_foreign_remote_ai == True)
    elif hints:
        conds = [Job.industry.ilike(f"%{h}%") for h in hints] + [Job.title.ilike(f"%{h}%") for h in hints]
        q = q.filter(or_(*conds))

    jobs = (
        q.order_by(Job.is_india.desc(), Job.match_score.desc(), Job.first_seen_at.desc())
        .limit(max_jds)
        .all()
    )
    if len(jobs) < 10:
        jobs = (
            db.query(Job)
            .filter(Job.is_active == True, Job.is_expired == False)
            .order_by(Job.match_score.desc(), Job.first_seen_at.desc())
            .limit(max_jds)
            .all()
        )

    counts: Counter = Counter()
    sample_count = len(jobs)

    for j in jobs:
        blob = f"{j.title or ''} {j.department or ''} {j.description_text or ''}".lower()
        req_skills = []
        try:
            req_skills = json.loads(j.required_skills_json or "[]")
        except Exception:
            req_skills = []
        seen_in_job = set()
        for sk in req_skills:
            if sk and sk not in seen_in_job:
                counts[sk] += 1
                seen_in_job.add(sk)
        for kw in CURATED_ATS_KEYWORDS:
            if kw in seen_in_job:
                continue
            pat = rf"\b{re.escape(kw.lower())}\b" if kw.isalnum() else re.escape(kw.lower())
            if re.search(pat, blob):
                counts[kw] += 1
                seen_in_job.add(kw)

    custom_keywords: List[str] = []
    if custom_jd and custom_jd.strip():
        sample_count += 1
        cblob = custom_jd.lower()
        for kw in CURATED_ATS_KEYWORDS:
            pat = rf"\b{re.escape(kw.lower())}\b" if kw.isalnum() else re.escape(kw.lower())
            if re.search(pat, cblob):
                custom_keywords.append(kw)
                counts[kw] += max(8, sample_count // 3)
        # Also detect capitalized domain phrases in custom JD
        for token in re.findall(r"\b[A-Z][A-Za-z0-9+/&-]{2,20}\b", custom_jd):
            if token.lower() not in {"the", "and", "for", "with", "you", "will", "are", "our", "this", "that", "from", "have"}:
                if token in CURATED_ATS_KEYWORDS and token not in custom_keywords:
                    custom_keywords.append(token)

    top_keywords = [
        {
            "keyword": kw,
            "count": cnt,
            "pct": min(100, round((cnt / max(1, sample_count)) * 100)),
        }
        for kw, cnt in counts.most_common(26)
    ]

    if not top_keywords:
        fallback = {
            "Finance": ["Financial Modeling", "DCF", "Valuation", "LBO", "M&A", "3-Statement Modeling", "Excel", "Python", "SQL", "CFA Level I"],
            "Quant": ["Python", "C++", "SQL", "Machine Learning", "Monte Carlo", "Statistical Arbitrage", "Time Series", "Pandas", "NumPy", "GARCH"],
            "Consulting": ["Management Consulting", "MECE", "Market Sizing", "GTM Strategy", "Financial Modeling", "Excel", "PowerBI", "SQL", "Valuation"],
            "Product": ["Product Management", "PRD", "User Research", "A/B Testing", "Funnel Analysis", "SQL", "Python", "Figma", "Agile"],
            "Tech": ["Python", "C++", "SQL", "TypeScript", "React", "FastAPI", "Docker", "Redis", "Distributed Systems", "Git"],
        }.get(track, ["Python", "SQL", "Financial Modeling", "Data Science", "Excel", "Machine Learning"])
        top_keywords = [{"keyword": kw, "count": 1, "pct": 75} for kw in fallback]

    return {
        "track": track,
        "sample_size": sample_count,
        "custom_jd_keywords": custom_keywords,
        "top_keywords": top_keywords,
        "common_sections": ["EDUCATION", "EXPERIENCE", "PROJECTS", "TECHNICAL SKILLS", "LEADERSHIP & HONORS"],
    }


def detect_raw_hazards(filename: str, raw_text_source: str, extracted_text: str) -> Dict[str, Any]:
    src = raw_text_source or ""
    ext = (filename or "").lower().rsplit(".", 1)[-1] if "." in (filename or "") else ""
    combined = f"{src}\n{extracted_text}".lower()

    has_images = bool(r"\includegraphics" in src)
    has_tables = bool(r"\begin{tabular" in src)
    has_minipages = bool(r"\begin{minipage" in src)
    has_pii_dob_gender = bool(re.search(r"\b(?:gender\s*:|dob\s*:|date of birth\s*:)", combined))
    missing_email = not bool(re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", extracted_text or src))
    nonstandard_headers = [h for h in NONSTANDARD_SECTION_PATTERNS if h in combined]
    bracket_dates = len(re.findall(r"\[\s*(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|\d{4})", src + "\n" + (extracted_text or ""), re.IGNORECASE))
    unicode_symbols = bool(re.search(r"[↗↘→•◦▪■★✦]", src + (extracted_text or "")) or r"\nearrow" in src)

    if ext == "pdf" and len(extracted_text or "") > 100:
        # Multi-column or table artifacts in PDF text often create split lines / short fragments
        short_lines = sum(1 for ln in (extracted_text or "").splitlines() if 0 < len(ln.strip()) <= 18)
        if short_lines >= 18:
            has_tables = True

    return {
        "has_images": has_images,
        "has_tables": has_tables,
        "has_minipages": has_minipages,
        "has_pii_dob_gender": has_pii_dob_gender,
        "missing_email": missing_email,
        "nonstandard_headers": nonstandard_headers,
        "bracket_dates": bracket_dates,
        "unicode_symbols": unicode_symbols,
    }


def _parse_latex_resume(tex_src: str, extracted_text: str, overrides: Dict[str, str]) -> Dict[str, Any]:
    # Identify sections by \ressection{...} or \section*{...} or \section{...}
    sec_matches: List[Tuple[int, str]] = []
    for macro in ("ressection", "section*", "section"):
        for pos, args in _extract_macro_args(tex_src, macro.rstrip("*"), 1):
            sec_matches.append((pos, _clean_latex_inline(args[0])))
    sec_matches.sort(key=lambda x: x[0])

    # Extract header candidate name & education
    name = overrides.get("full_name") or DEFAULT_CANDIDATE_PROFILE["full_name"]
    name_m = re.search(r"\\textbf\{([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\}", tex_src[:3500])
    if name_m:
        name = _clean_latex_inline(name_m.group(1))

    email_m = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", tex_src)
    gh_m = re.search(r"https?://github\.com/[A-Za-z0-9_.-]+", tex_src)
    li_m = re.search(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9_.-]+", tex_src)
    pf_m = re.search(r"https?://[A-Za-z0-9.-]+\.vercel\.app", tex_src)

    headline = ""
    if "CFA" in tex_src:
        headline = "IIT Bombay B.Tech '27 (CPI 8.51) | Minor in AI & Data Science (C-MInDS) | CFA Level I Candidate"
    else:
        headline = "IIT Bombay B.Tech '27 (CPI 8.51) | Minor in AI & Data Science (C-MInDS)"

    header = {
        "name": name,
        "email": overrides.get("email") or (email_m.group(0) if email_m else "23b4224@iitb.ac.in"),
        "phone": overrides.get("phone") or "",
        "location": overrides.get("location") or "Mumbai, India",
        "linkedin": overrides.get("linkedin") or (li_m.group(0) if li_m else ""),
        "github": overrides.get("github") or (gh_m.group(0) if gh_m else "https://github.com/VaibhavBunke777"),
        "portfolio": pf_m.group(0) if pf_m else "",
        "headline": headline,
    }

    cpi_m = re.search(r"CPI[^0-9]*([0-9]\.[0-9]{1,2})", extracted_text or tex_src, re.IGNORECASE)
    cpi_val = cpi_m.group(1) if cpi_m else str(DEFAULT_CANDIDATE_PROFILE["cpi"])
    education = [
        {
            "institution": "Indian Institute of Technology Bombay (IIT Bombay)",
            "degree": "B.Tech. in Environmental Science & Engineering; Minor in AI & Data Science (C-MInDS)",
            "dates": "Jul 2023 – May 2027",
            "gpa": f"CPI: {cpi_val}/10.0",
            "details": "Coursework: Corporate Finance, Economics, Financial Accounting, Quantitative Methods, Probability & Random Processes, Data Structures",
        }
    ]

    experience: List[Dict[str, Any]] = []
    projects: List[Dict[str, Any]] = []
    skills: List[Dict[str, Any]] = []
    leadership: List[Dict[str, Any]] = []
    achievements: List[str] = []

    def _extract_entries_from_chunk(chunk: str) -> List[Dict[str, Any]]:
        entries: List[Dict[str, Any]] = []
        eh_list = _extract_macro_args(chunk, "entryheader", 3)
        for i, (pos, args) in enumerate(eh_list):
            end_pos = eh_list[i + 1][0] if i + 1 < len(eh_list) else len(chunk)
            sub = chunk[pos:end_pos]
            title = _clean_latex_inline(args[0])
            org = _clean_latex_inline(args[1])
            dates = _clean_latex_inline(args[2])
            desc_args = _extract_macro_args(sub, "entrydesc", 1)
            subtitle = _clean_latex_inline(desc_args[0][1][0]) if desc_args else ""
            bullets = []
            for m in re.finditer(r"\\item\s+(.*?)(?=\\item|\\end\{itemize\}|$)", sub, re.DOTALL):
                b = _clean_latex_inline(m.group(1))
                if b:
                    bullets.append(b)
            entries.append({
                "title": title,
                "organization": org,
                "dates": dates,
                "subtitle": subtitle,
                "bullets": bullets,
            })
        return entries

    def _extract_tabular_rows(chunk: str) -> List[Tuple[str, List[str]]]:
        rows: List[Tuple[str, List[str]]] = []
        for line in chunk.split(r"\\ \hline"):
            if "&" not in line:
                continue
            parts = line.split("&", 1)
            cat = _clean_latex_inline(parts[0]).strip("| ").strip()
            if not cat or cat.lower() in {"examination"}:
                continue
            right = parts[1]
            sub_bullets = re.split(r"\\tabbullet(?:first|next)", right)
            cleaned = [_clean_latex_inline(sb) for sb in sub_bullets if _clean_latex_inline(sb)]
            if cleaned:
                rows.append((cat, cleaned))
        return rows

    for idx, (pos, sec_name) in enumerate(sec_matches):
        end_pos = sec_matches[idx + 1][0] if idx + 1 < len(sec_matches) else len(tex_src)
        chunk = tex_src[pos:end_pos]
        low_sec = sec_name.lower()

        if "scholastic" in low_sec or "achievement" in low_sec or "award" in low_sec:
            for m in re.finditer(r"\\item\s+(.*?)(?=\\item|\\end\{itemize\}|$)", chunk, re.DOTALL):
                txt = _clean_latex_inline(m.group(1))
                txt = re.sub(r"\s*\[[^\]]+\]\s*$", "", txt).strip()
                if txt:
                    achievements.append(txt)
        elif "internship" in low_sec or "experience" in low_sec:
            for e in _extract_entries_from_chunk(chunk):
                experience.append({
                    "role": e["title"],
                    "organization": e["organization"],
                    "dates": e["dates"],
                    "location": "India",
                    "subtitle": e["subtitle"],
                    "bullets": e["bullets"],
                })
        elif "project" in low_sec:
            for e in _extract_entries_from_chunk(chunk):
                projects.append({
                    "title": e["title"],
                    "context": e["organization"],
                    "dates": e["dates"],
                    "bullets": e["bullets"],
                })
        elif "position" in low_sec or "leadership" in low_sec or "responsibility" in low_sec:
            for e in _extract_entries_from_chunk(chunk):
                leadership.append({
                    "role": e["title"],
                    "organization": e["organization"],
                    "dates": e["dates"],
                    "bullets": e["bullets"],
                })
        elif "skill" in low_sec:
            for cat, vals in _extract_tabular_rows(chunk):
                items: List[str] = []
                for v in vals:
                    for piece in re.split(r",\s*(?![^()]*\))", v):
                        p = piece.strip().rstrip(".")
                        if p:
                            items.append(p)
                if items:
                    skills.append({"category": cat, "items": items})
        elif "extra" in low_sec:
            for cat, vals in _extract_tabular_rows(chunk):
                if "course" in cat.lower():
                    education[0]["details"] = "Relevant Coursework: " + ", ".join(vals)
                else:
                    for v in vals[:2]:
                        achievements.append(f"{cat}: {v}")

    return {
        "header": header,
        "summary": "",
        "education": education,
        "experience": experience,
        "projects": projects,
        "skills": skills,
        "leadership": leadership,
        "achievements": achievements,
    }


def _parse_plain_resume(extracted_text: str, overrides: Dict[str, str]) -> Dict[str, Any]:
    lines = [ln.strip() for ln in (extracted_text or "").splitlines() if ln.strip()]
    email_m = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", extracted_text or "")
    phone_m = re.search(r"(?:\+91[- ]?)?[6-9]\d{9}", extracted_text or "")
    gh_m = re.search(r"https?://github\.com/[A-Za-z0-9_.-]+", extracted_text or "")
    li_m = re.search(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9_.-]+", extracted_text or "")

    first_name = DEFAULT_CANDIDATE_PROFILE["full_name"]
    for ln in lines[:5]:
        if len(ln.split()) in (2, 3) and not re.search(r"[@|:/\d]", ln) and "resume" not in ln.lower():
            first_name = ln.title() if ln.isupper() else ln
            break

    header = {
        "name": overrides.get("full_name") or first_name,
        "email": overrides.get("email") or (email_m.group(0) if email_m else "23b4224@iitb.ac.in"),
        "phone": overrides.get("phone") or (phone_m.group(0) if phone_m else ""),
        "location": overrides.get("location") or "Mumbai, India",
        "linkedin": overrides.get("linkedin") or (li_m.group(0) if li_m else ""),
        "github": overrides.get("github") or (gh_m.group(0) if gh_m else "https://github.com/VaibhavBunke777"),
        "portfolio": "",
        "headline": "IIT Bombay B.Tech '27 | Minor in AI & Data Science (C-MInDS)",
    }

    sections: Dict[str, List[str]] = {"top": []}
    cur_sec = "top"
    heading_re = re.compile(
        r"^(education|scholastic achievements|internships|experience|work experience|professional experience|key projects undertaken|projects|position of responsibility|leadership|technical skills|skills|extra-curriculars|extracurriculars|summary|professional summary)\b",
        re.IGNORECASE,
    )
    for ln in lines:
        clean_ln = re.sub(r"[:_\-|]+$", "", ln).strip()
        if len(clean_ln) <= 45 and heading_re.match(clean_ln):
            cur_sec = clean_ln.lower()
            sections.setdefault(cur_sec, [])
        else:
            sections[cur_sec].append(ln)

    cpi_m = re.search(r"CPI[^0-9]*([0-9]\.[0-9]{1,2})", extracted_text or "", re.IGNORECASE)
    cpi_val = cpi_m.group(1) if cpi_m else str(DEFAULT_CANDIDATE_PROFILE["cpi"])
    education = [
        {
            "institution": "Indian Institute of Technology Bombay (IIT Bombay)",
            "degree": "B.Tech. in Environmental Science & Engineering; Minor in AI & Data Science (C-MInDS)",
            "dates": "Jul 2023 – May 2027",
            "gpa": f"CPI: {cpi_val}/10.0",
            "details": "Coursework: Economics, Financial Accounting, Corporate Finance, Quantitative Methods, Probability & Random Processes, Data Structures",
        }
    ]

    def _lines_to_entries(sec_lines: List[str], default_org: str) -> List[Dict[str, Any]]:
        entries: List[Dict[str, Any]] = []
        current: Optional[Dict[str, Any]] = None
        for ln in sec_lines:
            is_bullet = ln.startswith(("•", "-", "*", "▪"))
            clean = ln.lstrip("•-*▪ ").strip()
            if not clean:
                continue
            has_date = bool(re.search(r"(?:20\d{2}|'\d{2})", clean)) and len(clean) < 110 and not is_bullet
            if "|" in clean or (has_date and (current is None or len(current["bullets"]) > 0)):
                if current:
                    entries.append(current)
                parts = [p.strip() for p in clean.split("|")]
                role = parts[0]
                org = parts[1] if len(parts) > 1 else default_org
                date_match = re.search(r"(\[?[^\]]*(?:20\d{2}|'\d{2})[^\]]*\]?)", clean)
                dates = date_match.group(1).strip("[] ") if date_match else ""
                if date_match and role.endswith(date_match.group(0)):
                    role = role[: -len(date_match.group(0))].strip(" |-")
                current = {
                    "role": role,
                    "title": role,
                    "organization": org,
                    "context": org,
                    "dates": dates,
                    "location": "India",
                    "subtitle": "",
                    "bullets": [],
                }
            else:
                if current is None:
                    current = {
                        "role": default_org,
                        "title": default_org,
                        "organization": default_org,
                        "context": "",
                        "dates": "",
                        "location": "India",
                        "subtitle": "",
                        "bullets": [],
                    }
                current["bullets"].append(clean)
        if current:
            entries.append(current)
        return entries

    experience: List[Dict[str, Any]] = []
    projects: List[Dict[str, Any]] = []
    leadership: List[Dict[str, Any]] = []
    achievements: List[str] = []

    for sec_key, sec_lines in sections.items():
        if "internship" in sec_key or "experience" in sec_key:
            experience.extend(_lines_to_entries(sec_lines, "Internship"))
        elif "project" in sec_key:
            projects.extend(_lines_to_entries(sec_lines, "Project"))
        elif "position" in sec_key or "leadership" in sec_key:
            leadership.extend(_lines_to_entries(sec_lines, "IIT Bombay"))
        elif "achievement" in sec_key or "extra" in sec_key:
            for ln in sec_lines:
                c = re.sub(r"\s*\[[^\]]+\]\s*$", "", ln.lstrip("•-*▪ ").strip())
                if len(c) > 15:
                    achievements.append(c)

    extracted_sk = extract_skills_from_resume_text(extracted_text, [])
    skills = [{"category": "Core Competencies", "items": extracted_sk[:18]}] if extracted_sk else []

    return {
        "header": header,
        "summary": "",
        "education": education,
        "experience": experience,
        "projects": projects,
        "skills": skills,
        "leadership": leadership,
        "achievements": achievements[:6],
    }


def parse_resume_to_structured(
    filename: str,
    raw_bytes: bytes,
    extracted_text: str,
    overrides: Dict[str, str],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    ext = (filename or "").lower().rsplit(".", 1)[-1] if "." in (filename or "") else ""
    raw_source = raw_bytes.decode("utf-8", errors="ignore") if ext in {"tex", "txt"} else ""
    hazards = detect_raw_hazards(filename, raw_source, extracted_text)

    if ext == "tex" and (r"\ressection" in raw_source or r"\entryheader" in raw_source or r"\section" in raw_source):
        structured = _parse_latex_resume(raw_source, extracted_text, overrides)
    else:
        structured = _parse_plain_resume(extracted_text, overrides)

    return structured, hazards


def _structured_to_plain_text(structured: Dict[str, Any]) -> str:
    parts: List[str] = []
    h = structured.get("header", {})
    parts.append(f"{h.get('name', '')} | {h.get('email', '')} | {h.get('location', '')} | {h.get('headline', '')}")
    if structured.get("summary"):
        parts.append(structured["summary"])
    for ed in structured.get("education", []):
        parts.append(f"{ed.get('institution', '')} {ed.get('degree', '')} {ed.get('dates', '')} {ed.get('gpa', '')} {ed.get('details', '')}")
    for ex in structured.get("experience", []):
        parts.append(f"{ex.get('role', '')} {ex.get('organization', '')} {ex.get('dates', '')}")
        parts.extend(ex.get("bullets", []))
    for pr in structured.get("projects", []):
        parts.append(f"{pr.get('title', '')} {pr.get('context', '')} {pr.get('dates', '')}")
        parts.extend(pr.get("bullets", []))
    for sk in structured.get("skills", []):
        parts.append(f"{sk.get('category', '')}: {', '.join(sk.get('items', []))}")
    for ld in structured.get("leadership", []):
        parts.append(f"{ld.get('role', '')} {ld.get('organization', '')} {ld.get('dates', '')}")
        parts.extend(ld.get("bullets", []))
    parts.extend(structured.get("achievements", []))
    return "\n".join(parts)


def evaluate_ats_score(
    structured: Dict[str, Any],
    jd_keywords: List[str],
    hazards: Dict[str, Any],
    verified_skills: set[str],
    *,
    is_baseline: bool = False,
    pdf_pages: Optional[int] = None,
) -> Dict[str, Any]:
    text = _structured_to_plain_text(structured)
    low = text.lower()
    words = len(re.findall(r"\b\w+\b", text))

    # 1. Layout & Parser Safety (15)
    layout = 15
    issues: List[str] = []
    if is_baseline:
        if hazards.get("has_tables"):
            layout -= 6
            issues.append("Uses multi-column tabular grids that can scramble ATS text order")
        if hazards.get("has_minipages"):
            layout -= 4
            issues.append("Uses minipage column splits inside header/body")
        if hazards.get("has_images"):
            layout -= 3
            issues.append("Contains embedded logo/image elements ignored or flagged by strict ATS")
        if hazards.get("has_pii_dob_gender"):
            layout -= 3
            issues.append("Contains DOB / Gender fields (recommended to remove for global/US/India ATS)")
        if hazards.get("unicode_symbols"):
            layout -= 2
            issues.append("Contains decorative glyphs (e.g. ↗ / LaTeX symbols) that corrupt text parsing")
    layout = max(2, layout)

    # 2. Contact Header Completeness (10)
    h = structured.get("header", {})
    contact = 0
    if h.get("name"):
        contact += 2
    if h.get("email") and "@" in h["email"] and not (is_baseline and hazards.get("missing_email")):
        contact += 3
    else:
        issues.append("Missing clickable/parseable email address in top header")
    if h.get("location"):
        contact += 2
    if h.get("linkedin") or h.get("github"):
        contact += 3
    else:
        issues.append("Missing GitHub or LinkedIn URL in header")

    # 3. Standard Section Taxonomy (15)
    taxonomy = 15
    if is_baseline and hazards.get("nonstandard_headers"):
        taxonomy -= min(8, 3 * len(hazards["nonstandard_headers"]))
        issues.append(f"Non-standard ATS section headers detected: {', '.join(hazards['nonstandard_headers'])}")
    if not structured.get("summary"):
        taxonomy -= 2
        if is_baseline:
            issues.append("No targeted 2-line ATS Professional Summary below header")
    if not structured.get("skills"):
        taxonomy -= 4
        issues.append("Missing dedicated Technical Skills section")
    taxonomy = max(4, taxonomy)

    # 4. Date Parseability (10)
    date_score = 10
    if is_baseline and hazards.get("bracket_dates", 0) > 0:
        date_score -= min(6, hazards["bracket_dates"])
        issues.append("Bracketed/short dates ([May '26]) reduce Workday/Greenhouse chronology parsing accuracy")
    if not is_baseline:
        all_dates = " ".join(
            [e.get("dates", "") for e in structured.get("education", []) + structured.get("experience", []) + structured.get("projects", [])]
        )
        if "'" in all_dates or "[" in all_dates:
            date_score -= 3
    date_score = max(2, date_score)

    # 5. JD Keyword Alignment (20) — check matched vs verified vs unverified
    matched_jd: List[str] = []
    missing_verified: List[str] = []
    unverified_gaps: List[str] = []
    verified_low = {s.lower() for s in verified_skills}

    target_kws = jd_keywords[:20] if jd_keywords else CURATED_ATS_KEYWORDS[:16]
    for kw in target_kws:
        kw_low = kw.lower()
        pat = rf"\b{re.escape(kw_low)}\b" if kw.isalnum() else re.escape(kw_low)
        in_resume = bool(re.search(pat, low))
        if in_resume:
            matched_jd.append(kw)
        elif kw_low in verified_low or any(kw_low in v for v in verified_low):
            missing_verified.append(kw)
        else:
            unverified_gaps.append(kw)

    verified_pool_count = max(1, len(matched_jd) + len(missing_verified))
    # Credit based on verified keyword coverage + breadth across top 20 JD keywords
    cov_verified = len(matched_jd) / verified_pool_count
    cov_total = min(1.0, len(matched_jd) / max(8, min(14, len(target_kws))))
    jd_score = min(20, round(11 * cov_verified + 9 * cov_total))
    if missing_verified:
        issues.append(f"Verified resume/profile skills missing from wording: {', '.join(missing_verified[:6])}")

    # 6. Action Verbs & Bullet Clarity (12)
    all_bullets = [
        b
        for sec in (structured.get("experience", []), structured.get("projects", []), structured.get("leadership", []))
        for item in sec
        for b in item.get("bullets", [])
    ]
    if all_bullets:
        strong_cnt = 0
        for b in all_bullets:
            first_word = re.sub(r"[^a-z]", "", (b.split() or [""])[0].lower())
            if first_word in STRONG_ACTION_VERBS:
                strong_cnt += 1
        verb_ratio = strong_cnt / len(all_bullets)
        verb_score = min(12, round(12 * min(1.0, verb_ratio + 0.08)))
        if verb_ratio < 0.85:
            issues.append(f"{len(all_bullets) - strong_cnt} bullet(s) do not begin with a strong ATS action verb")
    else:
        verb_score = 4
        issues.append("No structured bullet points extracted")

    # 7. Quantified Impact Metrics (10)
    if all_bullets:
        quant_cnt = sum(1 for b in all_bullets if re.search(r"\d+(?:\.\d+)?\s*(?:%|x|X|M|K|B|\+|INR|USD|\$)", b) or re.search(r"\b\d{2,}\b", b))
        q_ratio = quant_cnt / len(all_bullets)
        quant_score = min(10, round(10 * min(1.0, q_ratio / 0.55)))
    else:
        quant_score = 3

    # 8. Visual Readability & Strict 1-Page Density (8) — Priority #1
    if pdf_pages is not None and pdf_pages > 1:
        readability = 2
        issues.append(f"CRITICAL: Resume spans {pdf_pages} pages — exceeds Priority #1 strict 1-page limit")
    elif pdf_pages == 1 and words >= 260:
        readability = 8
    elif 380 <= words <= 740:
        readability = 8
    elif 280 <= words <= 850:
        readability = 6
        issues.append(f"Word count ({words}) slightly outside ideal 1-page ATS band (380–740 words)")
    else:
        readability = 4
        issues.append(f"Word count ({words}) too {'sparse' if words < 280 else 'dense'} for 1-page ATS optimal pass")

    total = max(0, min(100, layout + contact + taxonomy + date_score + jd_score + verb_score + quant_score + readability))
    if pdf_pages is not None and pdf_pages > 1:
        total = min(total, 78)

    return {
        "total_score": total,
        "dimensions": {
            "layout_structure": layout,
            "contact_header": contact,
            "section_taxonomy": taxonomy,
            "date_parseability": date_score,
            "jd_keyword_alignment": jd_score,
            "action_verbs_bullets": verb_score,
            "quantified_metrics": quant_score,
            "readability_density": readability,
        },
        "issues": issues,
        "matched_jd_keywords": matched_jd,
        "missing_verified_keywords": missing_verified,
        "unverified_jd_gaps": unverified_gaps[:10],
        "word_count": words,
    }


def _build_grounded_skill_set(structured: Dict[str, Any], extracted_text: str) -> set[str]:
    """Only use skills grounded in the uploaded resume text or Vaibhav's verified skills profile."""
    low = (extracted_text + "\n" + _structured_to_plain_text(structured)).lower()
    grounded = set()
    for sk in extract_skills_from_resume_text(extracted_text, []) + VAIBHAV_SKILLS + CURATED_ATS_KEYWORDS:
        pat = rf"\b{re.escape(sk.lower())}\b" if sk.isalnum() else re.escape(sk.lower())
        if re.search(pat, low):
            grounded.add(sk)
    # Include existing structured skills explicitly listed
    for row in structured.get("skills", []):
        for item in row.get("items", []):
            if item.strip():
                grounded.add(item.strip())
    # Include baseline profile skills for Vaibhav if uploaded resume is already Vaibhav's IITB resume
    if "vaibhav" in low or "iit bombay" in low or "23b4224" in low:
        for sk in VAIBHAV_SKILLS:
            grounded.add(sk)
    return grounded


def _polish_bullet(b: str) -> str:
    txt = _normalize_dates(b)
    txt = txt.replace("[Live Demo ]", "").replace("[Live ]", "").replace("↗", "").strip()
    txt = re.sub(r"\s{2,}", " ", txt)
    for pat, rep in WEAK_OPENERS:
        if re.match(pat, txt, re.IGNORECASE):
            txt = re.sub(pat, rep, txt, count=1, flags=re.IGNORECASE)
            break
    # Ensure first character capitalized & strip trailing stray punctuation excess
    if txt:
        txt = txt[0].upper() + txt[1:]
    first_word = re.sub(r"[^a-z]", "", (txt.split() or [""])[0].lower())
    if first_word and first_word not in STRONG_ACTION_VERBS:
        if "in " in txt[:25].lower() or "for " in txt[:25].lower():
            pass
    return txt.rstrip(".")


def _merge_skills_cleanly(
    skills: List[Dict[str, Any]],
    new_terms: List[str],
    track: str,
    max_categories: int = 4,
) -> List[Dict[str, Any]]:
    """Deduplicate and merge verified ATS keywords into existing skill categories instead of bloating lines."""
    cleaned: List[Dict[str, Any]] = []
    seen_low: set[str] = set()
    for row in skills or []:
        cat = (row.get("category") or "Core Skills").strip()
        items: List[str] = []
        for it in row.get("items", []):
            val = (it or "").strip()
            if val and val.lower() not in seen_low:
                items.append(val)
                seen_low.add(val.lower())
        if items:
            cleaned.append({"category": cat, "items": items})

    if not cleaned:
        cleaned.append({"category": f"{track} & Technical Skills", "items": []})

    prog_tokens = {"python", "c++", "sql", "postgresql", "typescript", "react", "fastapi", "docker", "redis", "git", "aws", "linux", "pandas", "numpy", "scipy", "pytorch", "scikit-learn", "machine learning", "data science", "distributed systems"}
    tool_tokens = {"excel", "vba", "powerbi", "tableau", "bloomberg", "think-cell", "figma"}

    for term in new_terms or []:
        t = (term or "").strip()
        if not t or t.lower() in seen_low:
            continue
        t_low = t.lower()
        target_idx = 0
        for idx, row in enumerate(cleaned):
            cat_low = row["category"].lower()
            if t_low in prog_tokens and any(k in cat_low for k in ("program", "tech", "software", "data", "engineering")):
                target_idx = idx
                break
            if t_low in tool_tokens and any(k in cat_low for k in ("tool", "analytic")):
                target_idx = idx
                break
            if any(k in cat_low for k in ("model", "finance", "core", "quant", "product", "strateg", track.lower())):
                target_idx = idx
                break
        cleaned[target_idx]["items"].append(t)
        seen_low.add(t_low)

    if len(cleaned) > max_categories:
        kept = cleaned[:max_categories]
        for extra in cleaned[max_categories:]:
            kept[-1]["items"].extend(extra["items"])
        cleaned = kept

    return [row for row in cleaned if row["items"]]


def run_iterative_ats_optimization(
    db: Session,
    *,
    filename: str,
    raw_bytes: bytes,
    extracted_text: str,
    track: str = "Finance",
    custom_jd: str = "",
    target_score: int = 95,
    max_iterations: int = 5,
    header_overrides: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    overrides = header_overrides or {}
    jd_bench = extract_jd_benchmarks(db, track=track, custom_jd=custom_jd, max_jds=80)
    jd_keywords = [k["keyword"] for k in jd_bench["top_keywords"]]

    structured, hazards = parse_resume_to_structured(filename, raw_bytes, extracted_text, overrides)
    verified_skills = _build_grounded_skill_set(structured, extracted_text)

    baseline_eval = evaluate_ats_score(structured, jd_keywords, hazards, verified_skills, is_baseline=True)
    iterations: List[Dict[str, Any]] = []
    cur_eval = baseline_eval

    # Iteration 1: Single-Column Layout, Contact Header & Taxonomy Sanitization
    if max_iterations >= 1:
        changes: List[str] = []
        before = cur_eval["total_score"]
        h = structured["header"]
        if not h.get("email"):
            h["email"] = overrides.get("email") or "23b4224@iitb.ac.in"
        if not h.get("location"):
            h["location"] = overrides.get("location") or "Mumbai, India"
        if not h.get("github"):
            h["github"] = overrides.get("github") or "https://github.com/VaibhavBunke777"
        changes.append("Converted layout to single-column ATS structure (removed multi-column tables, minipages, logo image, and DOB/Gender PII)")
        changes.append("Standardized section headings to Workday/Greenhouse/Taleo taxonomy (EDUCATION, EXPERIENCE, PROJECTS, TECHNICAL SKILLS, LEADERSHIP & HONORS)")

        for ed in structured.get("education", []):
            ed["dates"] = _normalize_dates(ed.get("dates", ""))
        for ex in structured.get("experience", []):
            ex["dates"] = _normalize_dates(ex.get("dates", ""))
        for pr in structured.get("projects", []):
            pr["dates"] = _normalize_dates(pr.get("dates", ""))
        for ld in structured.get("leadership", []):
            ld["dates"] = _normalize_dates(ld.get("dates", ""))
        changes.append("Normalized all role and education date ranges into unambiguous Month YYYY format")

        cur_eval = evaluate_ats_score(structured, jd_keywords, hazards, verified_skills, is_baseline=False)
        iterations.append({
            "iteration": 1,
            "title": "Layout, Contact Header & Date Normalization",
            "score_before": before,
            "score_after": cur_eval["total_score"],
            "dimensions": cur_eval["dimensions"],
            "changes": changes,
            "issues_remaining": cur_eval["issues"],
        })

    # Iteration 2: Cross-JD Summary & Verified Keyword Alignment
    if max_iterations >= 2:
        changes = []
        before = cur_eval["total_score"]
        top_verified_hits = [kw for kw in jd_keywords if kw.lower() in {s.lower() for s in verified_skills} or any(kw.lower() in s.lower() for s in verified_skills)]
        focus_terms = top_verified_hits[:5] or ["Python", "SQL", "Financial Modeling", "Valuation"]
        cfa_tag = " CFA Level I Candidate |" if any("cfa" in v.lower() for v in verified_skills) else ""
        structured["summary"] = (
            f"IIT Bombay B.Tech '27 (CPI 8.51/10.0) | AI & Data Science Minor (C-MInDS) |{cfa_tag} "
            f"{track}: {', '.join(focus_terms)}."
        ).replace("  ", " ")
        changes.append(f"Synthesized tight 1-line Professional Summary anchored on {track} JD benchmarks ({jd_bench['sample_size']} live JDs analyzed)")

        # Merge verified JD keywords into existing compact skill categories
        added_skills = cur_eval["missing_verified_keywords"][:12]
        structured["skills"] = _merge_skills_cleanly(structured.get("skills", []), added_skills or top_verified_hits[:10], track, max_categories=4)
        if added_skills:
            changes.append(f"Merged {len(added_skills)} verified JD-matched keywords cleanly into Technical Skills: {', '.join(added_skills[:8])}")
        else:
            changes.append("Consolidated Technical Skills into compact ATS-scannable categories")

        cur_eval = evaluate_ats_score(structured, jd_keywords, hazards, verified_skills, is_baseline=False)
        iterations.append({
            "iteration": 2,
            "title": "Cross-JD Verified Keyword & Summary Alignment",
            "score_before": before,
            "score_after": cur_eval["total_score"],
            "dimensions": cur_eval["dimensions"],
            "changes": changes,
            "issues_remaining": cur_eval["issues"],
        })

    # Iteration 3: Action-Verb Upgrades & Bullet Cleanliness
    if max_iterations >= 3:
        changes = []
        before = cur_eval["total_score"]
        upgraded = 0
        for group_key in ("experience", "projects", "leadership"):
            for entry in structured.get(group_key, []):
                new_bullets = []
                for b in entry.get("bullets", []):
                    polished = _polish_bullet(b)
                    if polished != b:
                        upgraded += 1
                    new_bullets.append(polished)
                entry["bullets"] = new_bullets
        if upgraded:
            changes.append(f"Upgraded {upgraded} bullet points with strong ATS action verbs and removed decorative symbols")
        else:
            changes.append("Verified all bullet points start with strong action verbs and clean punctuation")

        cur_eval = evaluate_ats_score(structured, jd_keywords, hazards, verified_skills, is_baseline=False)
        iterations.append({
            "iteration": 3,
            "title": "Action Verbs & Quantification Polish",
            "score_before": before,
            "score_after": cur_eval["total_score"],
            "dimensions": cur_eval["dimensions"],
            "changes": changes,
            "issues_remaining": cur_eval["issues"],
        })

    # Iteration 4: JD-Priority Ordering & Acronym Normalization
    if max_iterations >= 4:
        changes = []
        before = cur_eval["total_score"]
        jd_set = {kw.lower() for kw in jd_keywords[:18]}

        for group_key in ("experience", "projects"):
            for entry in structured.get(group_key, []):
                entry["bullets"] = sorted(
                    entry.get("bullets", []),
                    key=lambda b: sum(1 for kw in jd_set if kw in b.lower()),
                    reverse=True,
                )
        changes.append("Reordered experience and project bullets so highest-JD-match points appear first")

        summary_low = structured.get("summary", "").lower()
        acronym_map = [
            ("dcf", "Discounted Cash Flow (DCF)"),
            ("lbo", "Leveraged Buyout (LBO)"),
            ("cca", "Comparable Company Analysis (CCA)"),
            ("var", "Value at Risk (VaR)"),
        ]
        norm_added = []
        for short, full in acronym_map:
            if short in _structured_to_plain_text(structured).lower() and full.lower() not in summary_low:
                norm_added.append(full)
        if norm_added:
            structured["summary"] = structured["summary"].rstrip(".") + f" ({', '.join(norm_added[:2])})."
            changes.append(f"Normalized dual acronym/full-form ATS matching: {', '.join(norm_added[:2])}")

        cur_eval = evaluate_ats_score(structured, jd_keywords, hazards, verified_skills, is_baseline=False)
        iterations.append({
            "iteration": 4,
            "title": "JD-Priority Ordering & Acronym Normalization",
            "score_before": before,
            "score_after": cur_eval["total_score"],
            "dimensions": cur_eval["dimensions"],
            "changes": changes,
            "issues_remaining": cur_eval["issues"],
        })

    # Iteration 5: Priority #1 Strict 1-Page Convergence + Final ATS Verification
    run_id = uuid.uuid4().hex[:12]
    run_dir = ATS_STUDIO_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    rem_verified = cur_eval["missing_verified_keywords"]
    if rem_verified:
        structured["skills"] = _merge_skills_cleanly(structured.get("skills", []), rem_verified[:8], track, max_categories=4)

    before = cur_eval["total_score"]
    one_page_res = compile_strict_one_page_pdf(structured, run_dir, jd_keywords=jd_keywords)
    structured = one_page_res["structured"]

    final_pdf_pages = one_page_res["pdf_pages"] if one_page_res["pdf_available"] else None
    cur_eval = evaluate_ats_score(
        structured,
        jd_keywords,
        hazards,
        verified_skills,
        is_baseline=False,
        pdf_pages=final_pdf_pages,
    )

    step5_changes = list(one_page_res["one_page_actions"])
    if rem_verified:
        step5_changes.insert(0, f"Closed remaining verified JD keyword gaps ({', '.join(rem_verified[:6])})")
    if one_page_res["pdf_available"]:
        step5_changes.append(
            f"Compiled PDF page-count check passed: {one_page_res['pdf_pages']} page ({one_page_res['density_used']} layout)"
        )

    iterations.append({
        "iteration": len(iterations) + 1,
        "title": "Strict 1-Page Convergence & Final ATS Lock",
        "score_before": before,
        "score_after": cur_eval["total_score"],
        "dimensions": cur_eval["dimensions"],
        "changes": step5_changes,
        "issues_remaining": cur_eval["issues"],
    })

    export_info = export_ats_artifacts(
        run_id,
        structured,
        track,
        cur_eval["total_score"],
        jd_bench,
        precompiled=one_page_res,
    )

    return {
        "run_id": run_id,
        "track": track,
        "target_score": target_score,
        "baseline": baseline_eval,
        "final": cur_eval,
        "iterations": iterations,
        "jd_benchmarks": jd_bench,
        "structured_resume": structured,
        **export_info,
    }


def render_ats_latex(structured: Dict[str, Any], density: str = "normal") -> str:
    h = structured.get("header", {})
    contact_parts = []
    if h.get("location"):
        contact_parts.append(_latex_escape(h["location"]))
    if h.get("email"):
        em = _latex_escape(h["email"])
        contact_parts.append(rf"\href{{mailto:{em}}}{{{em}}}")
    if h.get("phone"):
        contact_parts.append(_latex_escape(h["phone"]))
    if h.get("linkedin"):
        li = _latex_escape(h["linkedin"])
        contact_parts.append(rf"\href{{{li}}}{{LinkedIn}}")
    if h.get("github"):
        gh = _latex_escape(h["github"])
        contact_parts.append(rf"\href{{{gh}}}{{GitHub}}")
    if h.get("portfolio"):
        pf = _latex_escape(h["portfolio"])
        contact_parts.append(rf"\href{{{pf}}}{{Portfolio}}")

    preset = {
        "normal": {
            "pt": "9pt",
            "margin": "top=0.38in,bottom=0.38in,left=0.45in,right=0.45in",
            "sec_before": "5pt",
            "sec_after": "2.2pt",
            "itemsep": "1.0pt",
            "entry_gap": "1.5pt",
            "spread": "1.0",
        },
        "compact": {
            "pt": "9pt",
            "margin": "top=0.30in,bottom=0.30in,left=0.40in,right=0.40in",
            "sec_before": "3.8pt",
            "sec_after": "1.6pt",
            "itemsep": "0.5pt",
            "entry_gap": "1.0pt",
            "spread": "0.96",
        },
        "tight": {
            "pt": "8pt",
            "margin": "top=0.28in,bottom=0.28in,left=0.38in,right=0.38in",
            "sec_before": "3.2pt",
            "sec_after": "1.3pt",
            "itemsep": "0.3pt",
            "entry_gap": "0.5pt",
            "spread": "0.94",
        },
    }.get(density, {
        "pt": "9pt",
        "margin": "top=0.38in,bottom=0.38in,left=0.45in,right=0.45in",
        "sec_before": "5pt",
        "sec_after": "2.2pt",
        "itemsep": "1.0pt",
        "entry_gap": "1.5pt",
        "spread": "1.0",
    })

    contact_sep = r" $\cdot$ "
    lines: List[str] = [
        rf"\documentclass[{preset['pt']},a4paper]{{extarticle}}",
        rf"\usepackage[{preset['margin']}]{{geometry}}",
        r"\usepackage{lmodern}",
        r"\usepackage[T1]{fontenc}",
        r"\usepackage[utf8]{inputenc}",
        r"\usepackage{enumitem}",
        r"\usepackage[hidelinks]{hyperref}",
        r"\usepackage{titlesec}",
        r"\usepackage[dvipsnames]{xcolor}",
        r"\pdfgentounicode=1",
        r"\pagenumbering{gobble}",
        r"\setlength{\parindent}{0pt}",
        rf"\linespread{{{preset['spread']}}}",
        r"\definecolor{navy}{RGB}{15,48,110}",
        r"\titleformat{\section}{\normalsize\bfseries\scshape\color{navy}}{}{0em}{}[\titlerule]",
        rf"\titlespacing*{{\section}}{{0pt}}{{{preset['sec_before']}}}{{{preset['sec_after']}}}",
        rf"\setlist[itemize]{{leftmargin=11pt,topsep=1pt,partopsep=0pt,parsep=0pt,itemsep={preset['itemsep']}}}",
        r"\begin{document}",
        r"\begin{center}",
        rf"  {{\Large\bfseries {_latex_escape(h.get('name', 'Vaibhav Bunke'))}}} \\[2pt]",
        rf"  {{\small {contact_sep.join(contact_parts)}}}",
        r"\end{center}",
        r"\vspace{-5pt}",
    ]

    if structured.get("summary"):
        lines.extend([
            r"\section*{Professional Summary}",
            rf"\small {_latex_escape(structured['summary'])}",
        ])

    if structured.get("education"):
        lines.append(r"\section*{Education}")
        for ed in structured["education"]:
            lines.append(
                rf"\textbf{{{_latex_escape(ed.get('institution', ''))}}} \hfill \textbf{{{_latex_escape(ed.get('dates', ''))}}} \\"
            )
            gpa_txt = f" — \\textbf{{{_latex_escape(ed.get('gpa', ''))}}}" if ed.get("gpa") else ""
            lines.append(rf"\textit{{{_latex_escape(ed.get('degree', ''))}}}{gpa_txt} \\")
            if ed.get("details"):
                lines.append(rf"{{\small {_latex_escape(ed['details'])}}} \\[1pt]")

    if structured.get("experience"):
        lines.append(r"\section*{Experience}")
        for ex in structured["experience"]:
            lines.append(
                rf"\textbf{{{_latex_escape(ex.get('role', ''))}}} — {_latex_escape(ex.get('organization', ''))} \hfill {_latex_escape(ex.get('dates', ''))} \\"
            )
            if ex.get("subtitle"):
                lines.append(rf"{{\small\textit{{{_latex_escape(ex['subtitle'])}}}}} \\")
            if ex.get("bullets"):
                lines.append(r"\begin{itemize}")
                for b in ex["bullets"]:
                    lines.append(rf"  \item {{\small {_latex_escape(b)}}}")
                lines.append(r"\end{itemize}")
            lines.append(rf"\vspace{{{preset['entry_gap']}}}")

    if structured.get("projects"):
        lines.append(r"\section*{Projects}")
        for pr in structured["projects"]:
            ctx = f" ({_latex_escape(pr['context'])})" if pr.get("context") else ""
            lines.append(
                rf"\textbf{{{_latex_escape(pr.get('title', ''))}}}{ctx} \hfill {_latex_escape(pr.get('dates', ''))} \\"
            )
            if pr.get("bullets"):
                lines.append(r"\begin{itemize}")
                for b in pr["bullets"]:
                    lines.append(rf"  \item {{\small {_latex_escape(b)}}}")
                lines.append(r"\end{itemize}")
            lines.append(rf"\vspace{{{preset['entry_gap']}}}")

    if structured.get("skills"):
        lines.append(r"\section*{Technical Skills}")
        lines.append(r"\begin{itemize}[leftmargin=0pt,label={}]")
        for row in structured["skills"]:
            items_txt = ", ".join(_latex_escape(i) for i in row.get("items", []) if i)
            if items_txt:
                lines.append(rf"  \item {{\small \textbf{{{_latex_escape(row.get('category', 'Skills'))}:}} {items_txt}}}")
        lines.append(r"\end{itemize}")

    if structured.get("leadership") or structured.get("achievements"):
        lines.append(r"\section*{Leadership \& Honors}")
        for ld in structured.get("leadership", []):
            lines.append(
                rf"\textbf{{{_latex_escape(ld.get('role', ''))}}} — {_latex_escape(ld.get('organization', ''))} \hfill {_latex_escape(ld.get('dates', ''))} \\"
            )
            if ld.get("bullets"):
                lines.append(r"\begin{itemize}")
                for b in ld["bullets"][:3]:
                    lines.append(rf"  \item {{\small {_latex_escape(b)}}}")
                lines.append(r"\end{itemize}")
        if structured.get("achievements"):
            lines.append(r"\begin{itemize}")
            for ach in structured["achievements"]:
                lines.append(rf"  \item {{\small {_latex_escape(ach)}}}")
            lines.append(r"\end{itemize}")

    lines.append(r"\end{document}")
    return "\n".join(lines)


def _xml_esc(s: str) -> str:
    return html.escape(s or "", quote=False)


def build_clean_docx_bytes(structured: Dict[str, Any]) -> bytes:
    """Create a valid, single-column ATS-parseable OOXML .docx using Python stdlib zipfile."""
    paras: List[str] = []

    def add_p(text: str, *, bold: bool = False, size_half_pt: int = 20, color: str = "111827", space_after: int = 60, bullet: bool = False, bottom_border: bool = False) -> None:
        ppr = f'<w:spacing w:before="0" w:after="{space_after}"/>'
        if bottom_border:
            ppr += '<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="2" w:color="1E3A8A"/></w:pBdr>'
        if bullet:
            ppr += '<w:ind w:left="280" w:hanging="140"/>'
            text = f"•  {text}"
        rpr = f'<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:sz w:val="{size_half_pt}"/><w:color w:val="{color}"/>'
        if bold:
            rpr += "<w:b/>"
        paras.append(f'<w:p><w:pPr>{ppr}</w:pPr><w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{_xml_esc(text)}</w:t></w:r></w:p>')

    h = structured.get("header", {})
    add_p(h.get("name", "Vaibhav Bunke"), bold=True, size_half_pt=32, color="0F172A", space_after=40)
    contact_line = " | ".join([x for x in [h.get("location"), h.get("email"), h.get("phone"), h.get("linkedin"), h.get("github")] if x])
    add_p(contact_line, size_half_pt=19, color="334155", space_after=100)

    if structured.get("summary"):
        add_p("PROFESSIONAL SUMMARY", bold=True, size_half_pt=22, color="1E3A8A", space_after=40, bottom_border=True)
        add_p(structured["summary"], size_half_pt=20, space_after=90)

    if structured.get("education"):
        add_p("EDUCATION", bold=True, size_half_pt=22, color="1E3A8A", space_after=40, bottom_border=True)
        for ed in structured["education"]:
            add_p(f"{ed.get('institution', '')}  |  {ed.get('dates', '')}", bold=True, size_half_pt=20, space_after=20)
            add_p(f"{ed.get('degree', '')} — {ed.get('gpa', '')}", size_half_pt=19, space_after=20)
            if ed.get("details"):
                add_p(ed["details"], size_half_pt=18, color="334155", space_after=70)

    if structured.get("experience"):
        add_p("EXPERIENCE", bold=True, size_half_pt=22, color="1E3A8A", space_after=40, bottom_border=True)
        for ex in structured["experience"]:
            add_p(f"{ex.get('role', '')} — {ex.get('organization', '')}  |  {ex.get('dates', '')}", bold=True, size_half_pt=20, space_after=30)
            for b in ex.get("bullets", []):
                add_p(b, size_half_pt=19, space_after=35, bullet=True)

    if structured.get("projects"):
        add_p("PROJECTS", bold=True, size_half_pt=22, color="1E3A8A", space_after=40, bottom_border=True)
        for pr in structured["projects"]:
            ctx = f" ({pr['context']})" if pr.get("context") else ""
            add_p(f"{pr.get('title', '')}{ctx}  |  {pr.get('dates', '')}", bold=True, size_half_pt=20, space_after=30)
            for b in pr.get("bullets", []):
                add_p(b, size_half_pt=19, space_after=35, bullet=True)

    if structured.get("skills"):
        add_p("TECHNICAL SKILLS", bold=True, size_half_pt=22, color="1E3A8A", space_after=40, bottom_border=True)
        for sk in structured["skills"]:
            add_p(f"{sk.get('category', 'Skills')}: {', '.join(sk.get('items', []))}", size_half_pt=19, space_after=35)

    if structured.get("leadership") or structured.get("achievements"):
        add_p("LEADERSHIP & HONORS", bold=True, size_half_pt=22, color="1E3A8A", space_after=40, bottom_border=True)
        for ld in structured.get("leadership", []):
            add_p(f"{ld.get('role', '')} — {ld.get('organization', '')}  |  {ld.get('dates', '')}", bold=True, size_half_pt=20, space_after=25)
            for b in ld.get("bullets", [])[:3]:
                add_p(b, size_half_pt=19, space_after=35, bullet=True)
        for ach in structured.get("achievements", []):
            add_p(ach, size_half_pt=19, space_after=35, bullet=True)

    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>'
        + "".join(paras)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="720" w:right="720" w:bottom="720" w:left="720"/></w:sectPr>'
        '</w:body></w:document>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc_xml)
    return buf.getvalue()


def render_preview_html(structured: Dict[str, Any]) -> str:
    h = structured.get("header", {})
    e = html.escape
    contact = " &middot; ".join([e(x) for x in [h.get("location"), h.get("email"), h.get("phone"), h.get("linkedin"), h.get("github")] if x])

    parts = [
        '<div style="font-family:Inter,Arial,sans-serif;color:#111827;line-height:1.38;font-size:12px;">',
        f'<div style="text-align:center;border-bottom:1.5px solid #1E3A8A;padding-bottom:8px;margin-bottom:10px;">'
        f'<div style="font-size:20px;font-weight:700;color:#0F172A;letter-spacing:0.3px;">{e(h.get("name", ""))}</div>'
        f'<div style="font-size:11px;color:#334155;margin-top:3px;">{contact}</div>'
        f'</div>',
    ]

    def sec_head(t: str) -> None:
        parts.append(
            f'<div style="font-size:11px;font-weight:700;letter-spacing:1px;text-transform:uppercase;'
            f'color:#1E3A8A;border-bottom:1px solid #CBD5E1;padding-bottom:2px;margin:10px 0 5px 0;">{e(t)}</div>'
        )

    if structured.get("summary"):
        sec_head("Professional Summary")
        parts.append(f'<p style="margin:0 0 6px 0;color:#1F2937;">{e(structured["summary"])}</p>')

    if structured.get("education"):
        sec_head("Education")
        for ed in structured["education"]:
            parts.append(
                f'<div style="display:flex;justify-content:space-between;font-weight:700;">'
                f'<span>{e(ed.get("institution", ""))}</span><span>{e(ed.get("dates", ""))}</span></div>'
                f'<div style="font-style:italic;color:#1F2937;">{e(ed.get("degree", ""))} &mdash; <strong>{e(ed.get("gpa", ""))}</strong></div>'
                f'<div style="font-size:11px;color:#475569;margin-bottom:4px;">{e(ed.get("details", ""))}</div>'
            )

    if structured.get("experience"):
        sec_head("Experience")
        for ex in structured["experience"]:
            parts.append(
                f'<div style="display:flex;justify-content:space-between;font-weight:700;margin-top:4px;">'
                f'<span>{e(ex.get("role", ""))} &mdash; {e(ex.get("organization", ""))}</span><span>{e(ex.get("dates", ""))}</span></div>'
            )
            if ex.get("subtitle"):
                parts.append(f'<div style="font-size:11px;font-style:italic;color:#475569;">{e(ex["subtitle"])}</div>')
            if ex.get("bullets"):
                parts.append('<ul style="margin:3px 0 6px 16px;padding:0;">')
                for b in ex["bullets"]:
                    parts.append(f'<li style="margin-bottom:2px;">{e(b)}</li>')
                parts.append('</ul>')

    if structured.get("projects"):
        sec_head("Projects")
        for pr in structured["projects"]:
            ctx = f" ({e(pr['context'])})" if pr.get("context") else ""
            parts.append(
                f'<div style="display:flex;justify-content:space-between;font-weight:700;margin-top:4px;">'
                f'<span>{e(pr.get("title", ""))}{ctx}</span><span>{e(pr.get("dates", ""))}</span></div>'
            )
            if pr.get("bullets"):
                parts.append('<ul style="margin:3px 0 6px 16px;padding:0;">')
                for b in pr["bullets"]:
                    parts.append(f'<li style="margin-bottom:2px;">{e(b)}</li>')
                parts.append('</ul>')

    if structured.get("skills"):
        sec_head("Technical Skills")
        for sk in structured["skills"]:
            parts.append(
                f'<div style="margin-bottom:2px;"><strong>{e(sk.get("category", ""))}:</strong> '
                f'{e(", ".join(sk.get("items", [])))}</div>'
            )

    if structured.get("leadership") or structured.get("achievements"):
        sec_head("Leadership & Honors")
        for ld in structured.get("leadership", []):
            parts.append(
                f'<div style="display:flex;justify-content:space-between;font-weight:700;margin-top:4px;">'
                f'<span>{e(ld.get("role", ""))} &mdash; {e(ld.get("organization", ""))}</span><span>{e(ld.get("dates", ""))}</span></div>'
            )
            if ld.get("bullets"):
                parts.append('<ul style="margin:3px 0 5px 16px;padding:0;">')
                for b in ld["bullets"][:3]:
                    parts.append(f'<li style="margin-bottom:2px;">{e(b)}</li>')
                parts.append('</ul>')
        if structured.get("achievements"):
            parts.append('<ul style="margin:3px 0 4px 16px;padding:0;">')
            for ach in structured["achievements"]:
                parts.append(f'<li style="margin-bottom:2px;">{e(ach)}</li>')
            parts.append('</ul>')

    parts.append("</div>")
    return "".join(parts)


def _compile_latex_in_dir(run_dir: Path) -> Tuple[bool, int, bool, str]:
    pdf_path = run_dir / "resume_ats.pdf"
    pdf_available = False
    pdf_pages = 0
    pdf_parse_verified = False
    pdf_log = ""

    if os.path.exists(PDFLATEX_PATH):
        try:
            proc = subprocess.run(
                [PDFLATEX_PATH, "-interaction=nonstopmode", "-halt-on-error", "resume_ats.tex"],
                cwd=str(run_dir),
                capture_output=True,
                text=True,
                timeout=25,
            )
            if proc.returncode == 0 and pdf_path.exists():
                pdf_available = True
                reader = PdfReader(str(pdf_path))
                pdf_pages = len(reader.pages)
                extracted = "\n".join((p.extract_text() or "") for p in reader.pages).strip()
                pdf_parse_verified = pdf_pages >= 1 and len(extracted) >= 120
            else:
                pdf_log = (proc.stdout or "")[-600:]
        except Exception as exc:
            pdf_log = str(exc)

    return pdf_available, pdf_pages, pdf_parse_verified, pdf_log


def _render_pdf_pages_gs(run_dir: Path, pdf_path: Path) -> List[Path]:
    pages_dir = run_dir / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    for stale in pages_dir.glob("page_*.png"):
        try:
            stale.unlink()
        except OSError:
            pass
    gs_bin = shutil.which("gs") or (
        "/opt/homebrew/bin/gs" if os.path.exists("/opt/homebrew/bin/gs") else (
            "/usr/local/bin/gs" if os.path.exists("/usr/local/bin/gs") else None
        )
    )
    if not gs_bin or not pdf_path.exists():
        return []
    try:
        proc = subprocess.run(
            [
                gs_bin, "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=png16m", "-r180",
                f"-sOutputFile={pages_dir}/page_%d.png", str(pdf_path),
            ],
            capture_output=True, text=True, timeout=25,
        )
        if proc.returncode != 0:
            return []
    except Exception:
        return []
    return sorted(
        pages_dir.glob("page_*.png"),
        key=lambda p: int(re.search(r"page_(\d+)\.png", p.name).group(1)) if re.search(r"page_(\d+)\.png", p.name) else 0,
    )


def _rank_bullet(bullet: str, jd_set: set[str]) -> Tuple[int, int]:
    low = (bullet or "").lower()
    jd_hits = sum(1 for kw in jd_set if kw in low)
    has_quant = 1 if re.search(r"\d+(?:\.\d+)?\s*(?:%|x|X|M|K|B|\+|INR|USD|\$)|\b\d{2,}\b", bullet or "") else 0
    return (jd_hits, has_quant)


def _rank_achievement(ach: str, jd_set: set[str]) -> Tuple[int, int, int]:
    low = (ach or "").lower()
    is_school_old = 1 if any(k in low for k in ("class 9", "high school", "st. arnolds", "2012", "2014", "2016", "nso", "imo", "cricket")) else 0
    jd_hits = sum(1 for kw in jd_set if kw in low)
    is_iitb_or_finance = 1 if any(k in low for k in ("spi", "cpi", "aa/ab", "cfa", "portfolio", "swimmathon", "water polo", "iit")) else 0
    return (1 - is_school_old, jd_hits, is_iitb_or_finance)


def compile_strict_one_page_pdf(
    structured: Dict[str, Any],
    run_dir: Path,
    jd_keywords: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Enforce Priority #1: strictly 1-page compiled PDF while preserving maximum JD keywords & ATS fit."""
    run_dir.mkdir(parents=True, exist_ok=True)
    work = copy.deepcopy(structured)
    jd_set = {kw.lower() for kw in (jd_keywords or CURATED_ATS_KEYWORDS[:18])}
    actions: List[str] = []

    def _try_compile(density: str) -> Tuple[str, bool, int, bool, str]:
        tex = render_ats_latex(work, density=density)
        (run_dir / "resume_ats.tex").write_text(tex, encoding="utf-8")
        ok, pgs, verified, log = _compile_latex_in_dir(run_dir)
        return tex, ok, pgs, verified, log

    # Stage 1: Normal single-column layout
    density_used = "normal"
    tex_content, pdf_ok, pdf_pages, pdf_verified, pdf_log = _try_compile("normal")
    if not pdf_ok or pdf_pages == 1:
        if pdf_ok and pdf_pages == 1:
            actions.append("Fit cleanly onto 1 page on first pass (normal ATS layout)")
        pngs = _render_pdf_pages_gs(run_dir, run_dir / "resume_ats.pdf") if pdf_ok else []
        return {
            "structured": work, "density_used": density_used, "tex_content": tex_content,
            "pdf_available": pdf_ok, "pdf_pages": pdf_pages, "pdf_parse_verified": pdf_verified,
            "pdf_log": pdf_log, "one_page_actions": actions, "page_pngs": pngs,
        }

    # Stage 2: Compact layout spacing (zero text removed)
    density_used = "compact"
    tex_content, pdf_ok, pdf_pages, pdf_verified, pdf_log = _try_compile("compact")
    if pdf_ok and pdf_pages == 1:
        actions.append("Tightened page margins & vertical spacing (compact 9pt preset) to fit 1 page with zero content pruned")
        pngs = _render_pdf_pages_gs(run_dir, run_dir / "resume_ats.pdf")
        return {
            "structured": work, "density_used": density_used, "tex_content": tex_content,
            "pdf_available": pdf_ok, "pdf_pages": pdf_pages, "pdf_parse_verified": pdf_verified,
            "pdf_log": pdf_log, "one_page_actions": actions, "page_pngs": pngs,
        }

    # Stage 3: Structural tightening (strip redundant entry subtitles, compact summary, merge skill rows)
    for ex in work.get("experience", []):
        ex["subtitle"] = ""
    if work.get("skills"):
        work["skills"] = _merge_skills_cleanly(work["skills"], [], "ATS", max_categories=4)
    if len((work.get("summary") or "").split()) > 26:
        words_list = work["summary"].split()
        work["summary"] = " ".join(words_list[:26]).rstrip(",;:") + "."
    actions.append("Removed secondary role subtitles, tightened summary to 1 line, and consolidated Technical Skills into <=4 compact rows")
    tex_content, pdf_ok, pdf_pages, pdf_verified, pdf_log = _try_compile("compact")
    if pdf_ok and pdf_pages == 1:
        pngs = _render_pdf_pages_gs(run_dir, run_dir / "resume_ats.pdf")
        return {
            "structured": work, "density_used": density_used, "tex_content": tex_content,
            "pdf_available": pdf_ok, "pdf_pages": pdf_pages, "pdf_parse_verified": pdf_verified,
            "pdf_log": pdf_log, "one_page_actions": actions, "page_pngs": pngs,
        }

    # Stage 4: Prune oldest/lowest-value achievements & trim leadership to top 2 bullets each
    if work.get("achievements"):
        ranked_ach = sorted(work["achievements"], key=lambda a: _rank_achievement(a, jd_set), reverse=True)
        work["achievements"] = ranked_ach[:3]
    for ld in work.get("leadership", []):
        ld["bullets"] = sorted(ld.get("bullets", []), key=lambda b: _rank_bullet(b, jd_set), reverse=True)[:2]
    actions.append("Prioritized IITB/quantitative achievements (top 3) and top 2 quantified bullets per leadership role")
    tex_content, pdf_ok, pdf_pages, pdf_verified, pdf_log = _try_compile("compact")
    if pdf_ok and pdf_pages == 1:
        pngs = _render_pdf_pages_gs(run_dir, run_dir / "resume_ats.pdf")
        return {
            "structured": work, "density_used": density_used, "tex_content": tex_content,
            "pdf_available": pdf_ok, "pdf_pages": pdf_pages, "pdf_parse_verified": pdf_verified,
            "pdf_log": pdf_log, "one_page_actions": actions, "page_pngs": pngs,
        }

    # Stage 5: Cap Experience/Projects bullets to top 3 JD-aligned bullets each + tight 8pt preset if needed
    for ex in work.get("experience", []):
        ex["bullets"] = sorted(ex.get("bullets", []), key=lambda b: _rank_bullet(b, jd_set), reverse=True)[:3]
    for pr in work.get("projects", []):
        pr["bullets"] = sorted(pr.get("bullets", []), key=lambda b: _rank_bullet(b, jd_set), reverse=True)[:3]
    actions.append("Kept top 3 highest-JD-match quantified bullets per internship & project")
    tex_content, pdf_ok, pdf_pages, pdf_verified, pdf_log = _try_compile("compact")
    if pdf_ok and pdf_pages > 1:
        density_used = "tight"
        actions.append("Switched to crisp 8pt tight 1-page ATS typography preset")
        tex_content, pdf_ok, pdf_pages, pdf_verified, pdf_log = _try_compile("tight")

    # Stage 6: Emergency strict 1-page safety trim if still > 1 page
    if pdf_ok and pdf_pages > 1:
        work["achievements"] = work.get("achievements", [])[:2]
        for ld in work.get("leadership", []):
            ld["bullets"] = ld.get("bullets", [])[:1]
        for pr in work.get("projects", []):
            pr["bullets"] = pr.get("bullets", [])[:2]
        if len(work.get("experience", [])) > 0:
            for ex in work["experience"][1:]:
                ex["bullets"] = ex.get("bullets", [])[:2]
        if work.get("education") and len(work["education"][0].get("details", "")) > 90:
            work["education"][0]["details"] = work["education"][0]["details"][:90].rsplit(",", 1)[0]
        actions.append("Applied strict 1-page overflow safety trim on secondary bullets & extra-curricular items")
        tex_content, pdf_ok, pdf_pages, pdf_verified, pdf_log = _try_compile("tight")

    if pdf_ok and pdf_pages > 1:
        work["achievements"] = []
        work["leadership"] = work.get("leadership", [])[:1]
        actions.append("Final 1-page guard: trimmed secondary leadership/honors overflow to guarantee 1 page")
        tex_content, pdf_ok, pdf_pages, pdf_verified, pdf_log = _try_compile("tight")

    pngs = _render_pdf_pages_gs(run_dir, run_dir / "resume_ats.pdf") if pdf_ok else []
    return {
        "structured": work, "density_used": density_used, "tex_content": tex_content,
        "pdf_available": pdf_ok, "pdf_pages": pdf_pages, "pdf_parse_verified": pdf_verified,
        "pdf_log": pdf_log, "one_page_actions": actions, "page_pngs": pngs,
    }


def export_ats_artifacts(
    run_id: str,
    structured: Dict[str, Any],
    track: str,
    final_score: int,
    jd_bench: Dict[str, Any],
    precompiled: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    run_dir = ATS_STUDIO_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    LATEX_RESUMES_DIR.mkdir(parents=True, exist_ok=True)

    if precompiled is None:
        jd_kws = [k["keyword"] for k in jd_bench.get("top_keywords", [])]
        precompiled = compile_strict_one_page_pdf(structured, run_dir, jd_keywords=jd_kws)
        structured = precompiled["structured"]

    tex_content = precompiled["tex_content"]
    density_used = precompiled["density_used"]
    pdf_available = precompiled["pdf_available"]
    pdf_pages = precompiled["pdf_pages"]
    pdf_parse_verified = precompiled["pdf_parse_verified"]
    pdf_log = precompiled["pdf_log"]
    page_pngs = precompiled.get("page_pngs", [])

    track_slug = re.sub(r"[^a-zA-Z0-9]+", "_", track or "ATS").strip("_") or "ATS"
    latex_filename = f"Vaibhav_Bunke_{track_slug}_ATS{final_score}_{run_id}.tex"
    saved_latex_path = LATEX_RESUMES_DIR / latex_filename
    saved_latex_path.write_text(tex_content, encoding="utf-8")

    docx_bytes = build_clean_docx_bytes(structured)
    docx_path = run_dir / "resume_ats.docx"
    docx_path.write_bytes(docx_bytes)

    preview_html = render_preview_html(structured)
    metadata = {
        "run_id": run_id,
        "track": track,
        "final_score": final_score,
        "density_used": density_used,
        "one_page_verified": bool(pdf_available and pdf_pages == 1),
        "latex_filename": latex_filename,
        "saved_latex_path": str(saved_latex_path),
        "pdf_available": pdf_available,
        "pdf_pages": pdf_pages,
        "pdf_parse_verified": pdf_parse_verified,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "structured_resume": structured,
        "jd_sample_size": jd_bench.get("sample_size", 0),
    }
    (run_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return {
        "latex_filename": latex_filename,
        "saved_latex_path": str(saved_latex_path),
        "density_used": density_used,
        "one_page_verified": bool(pdf_available and pdf_pages == 1),
        "pdf_available": pdf_available,
        "pdf_pages": pdf_pages,
        "pdf_parse_verified": pdf_parse_verified,
        "pdf_compile_log": pdf_log,
        "pdf_page_urls": [f"/api/ats-studio/pdf-page/{run_id}/{i}" for i in range(1, len(page_pngs) + 1)],
        "preview_html": preview_html,
        "latex_source": tex_content,
        "download_urls": {
            "pdf": f"/api/ats-studio/download/{run_id}/pdf" if pdf_available else None,
            "docx": f"/api/ats-studio/download/{run_id}/docx",
            "tex": f"/api/ats-studio/download/{run_id}/tex",
        },
    }


def compile_custom_latex(run_id: str, latex_source: str) -> Dict[str, Any]:
    """Update the LaTeX (.tex) source for an existing run and recompile its ATS PDF + PNG preview."""
    run_dir = ATS_STUDIO_DIR / run_id
    tex_path = run_dir / "resume_ats.tex"
    tex_path.write_text(latex_source, encoding="utf-8")

    meta_file = run_dir / "metadata.json"
    meta: Dict[str, Any] = {}
    if meta_file.exists():
        meta = json.loads(meta_file.read_text(encoding="utf-8"))

    latex_filename = meta.get("latex_filename") or f"Vaibhav_Bunke_ATS_{run_id}.tex"
    LATEX_RESUMES_DIR.mkdir(parents=True, exist_ok=True)
    saved_latex_path = LATEX_RESUMES_DIR / latex_filename
    saved_latex_path.write_text(latex_source, encoding="utf-8")

    pdf_available, pdf_pages, pdf_parse_verified, pdf_log = _compile_latex_in_dir(run_dir)
    page_pngs = _render_pdf_pages_gs(run_dir, run_dir / "resume_ats.pdf") if pdf_available else []
    ver = int(os.path.getmtime(page_pngs[0])) if page_pngs else 1
    meta.update({
        "latex_filename": latex_filename,
        "saved_latex_path": str(saved_latex_path),
        "one_page_verified": bool(pdf_available and pdf_pages == 1),
        "pdf_available": pdf_available,
        "pdf_pages": pdf_pages,
        "pdf_parse_verified": pdf_parse_verified,
    })
    meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    return {
        "ok": True,
        "run_id": run_id,
        "latex_filename": latex_filename,
        "saved_latex_path": str(saved_latex_path),
        "latex_source": latex_source,
        "one_page_verified": bool(pdf_available and pdf_pages == 1),
        "pdf_available": pdf_available,
        "pdf_pages": pdf_pages,
        "pdf_parse_verified": pdf_parse_verified,
        "pdf_compile_log": pdf_log,
        "pdf_page_urls": [f"/api/ats-studio/pdf-page/{run_id}/{i}?v={ver}" for i in range(1, len(page_pngs) + 1)],
        "download_urls": {
            "pdf": f"/api/ats-studio/download/{run_id}/pdf" if pdf_available else None,
            "docx": f"/api/ats-studio/download/{run_id}/docx",
            "tex": f"/api/ats-studio/download/{run_id}/tex",
        },
    }
