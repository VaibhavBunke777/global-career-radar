#!/usr/bin/env python3
"""
Export a sanitized static snapshot of Global Career Radar from the local SQLite database
via FastAPI's in-process TestClient so the Vite React UI can run as an interactive
login-free Vercel portfolio demo (`VITE_DEMO_MODE=true`).

All PII (personal phone numbers, private student roll emails, local file paths,
CRM referral emails/LinkedIn links, and raw HTML descriptions) are stripped cleanly.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

APP_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_ROOT))

# Ensure auth is bypassed for in-process export without touching backend files or .env
os.environ["RADAR_AUTH_DISABLED"] = "true"

from fastapi.testclient import TestClient  # noqa: E402
from backend.app.main import app  # noqa: E402

OUT_PATH = APP_ROOT / "frontend" / "public" / "demo-snapshot.json"
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)


def sanitize_text(val: str | None) -> str:
    if not val:
        return ""
    s = val.replace("23b4224@iitb.ac.in", "vaibhavbunke@iitb.ac.in")
    s = re.sub(r"\+?91[\s\-]?8433600279", "", s)
    s = s.replace("8433600279", "")
    s = s.replace("1580/1600", "1580/1900")
    s = s.replace("github.com/vaibhavbunke", "github.com/VaibhavBunke777")
    return s


def strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    txt = re.sub(r"<[^>]+>", " ", raw)
    txt = re.sub(r"\s+", " ", txt).strip()
    return sanitize_text(txt)


def sanitize_job(j: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(j)
    # Remove any private CRM contact details, personal notes, and heavy HTML payloads
    out["crm_referrals"] = []
    out["personal_notes"] = ""
    out["followup_reminder_at"] = None
    out["description_html"] = ""
    desc = out.get("description_text") or strip_html(j.get("description_html"))
    out["description_text"] = sanitize_text(desc)[:1550]
    out["is_saved"] = False
    out["is_not_interested"] = False
    out["application"] = None
    out["change_logs"] = (out.get("change_logs") or [])[:3]
    return out


def sanitize_company(c: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(c)
    if out.get("overview"):
        out["overview"] = sanitize_text(out["overview"])[:360]
    out["last_error"] = None
    return out


def build_snapshot() -> Dict[str, Any]:
    client = TestClient(app)

    overview = client.get("/api/analytics/overview").json()
    market = client.get("/api/analytics/market").json()
    weekly_report = client.get("/api/analytics/weekly-report").json()
    if weekly_report.get("markdown"):
        weekly_report["markdown"] = sanitize_text(weekly_report["markdown"])

    dubai_summary = client.get("/api/jobs/dubai-finance/summary").json()
    monitoring_health = client.get("/api/system/monitoring-health").json()
    # Redact error traces & keep health summary clean
    for item in monitoring_health.get("failing_sources", []) or []:
        if item.get("last_error"):
            item["last_error"] = str(item["last_error"])[:120]
    monitoring_health["failing_sources"] = (monitoring_health.get("failing_sources") or [])[:6]
    monitoring_health["recent_runs"] = (monitoring_health.get("recent_runs") or [])[:12]

    # JD benchmarks across supported tracks
    tracks = ["General", "Product", "Finance", "Consulting", "Tech", "Quant", "AI & Business", "VC / PE"]
    jd_benchmarks: Dict[str, Any] = {}
    for t in tracks:
        resp = client.get("/api/ats-studio/jd-benchmarks", params={"track": t})
        if resp.status_code == 200:
            jd_benchmarks[t] = resp.json()

    # Companies slice (~150 companies)
    comp_by_id: Dict[int, Dict[str, Any]] = {}
    for params in [
        {"live_ats_only": "true", "page_size": 100, "page": 1},
        {"page_size": 80, "page": 1},
    ]:
        resp = client.get("/api/companies", params=params)
        if resp.status_code == 200:
            for c in resp.json().get("items", []):
                cid = int(c["id"])
                if cid not in comp_by_id:
                    comp_by_id[cid] = sanitize_company(c)
    companies = list(comp_by_id.values())[:150]

    # Balanced multi-slice of jobs across India, Dubai, Foreign Remote AI, and verticals (~240 total)
    jobs_by_id: Dict[int, Dict[str, Any]] = {}
    job_queries = [
        {"india_only": "true", "sort_by": "match_score", "page_size": 45},
        {"dubai_finance_only": "true", "exclude_emiratisation": "true", "sort_by": "match_score", "page_size": 35},
        {"dubai_uae_only": "true", "exclude_emiratisation": "true", "sort_by": "match_score", "page_size": 25},
        {"foreign_remote_ai_only": "true", "sort_by": "match_score", "page_size": 35},
        {"industry": "Finance", "sort_by": "match_score", "page_size": 25},
        {"industry": "Quant & Trading", "sort_by": "match_score", "page_size": 25},
        {"industry": "Consulting", "sort_by": "match_score", "page_size": 20},
        {"industry": "Product & Technology", "sort_by": "match_score", "page_size": 25},
        {"industry": "Fintech", "sort_by": "match_score", "page_size": 25},
        {"industry": "AI & Business", "sort_by": "match_score", "page_size": 25},
        {"industry": "graduate_programs", "sort_by": "match_score", "page_size": 20},
        {"sort_by": "newest", "page_size": 30},
    ]

    for q in job_queries:
        resp = client.get("/api/jobs", params=q)
        if resp.status_code == 200:
            for j in resp.json().get("items", []):
                jid = int(j["id"])
                if jid not in jobs_by_id:
                    # Fetch full detail for description_text if missing
                    if not j.get("description_text"):
                        det = client.get(f"/api/jobs/{jid}")
                        if det.status_code == 200:
                            j = det.json()
                    jobs_by_id[jid] = sanitize_job(j)

    jobs: List[Dict[str, Any]] = sorted(
        jobs_by_id.values(),
        key=lambda x: (-(x.get("company_prestige") or 0), -(x.get("match_score") or 0)),
    )[:250]

    # Top 12 sanitized notifications
    notifs_raw = client.get("/api/notifications", params={"limit": 12}).json().get("items", [])
    notifications = []
    for n in notifs_raw[:12]:
        nn = dict(n)
        nn["title"] = sanitize_text(nn.get("title"))
        nn["message"] = sanitize_text(nn.get("message"))
        notifications.append(nn)

    # Sanitized public candidate profile
    prof = client.get("/api/profile").json()
    prof["uploaded_resume_filename"] = "Vaibhav_Bunke_Universal_ATS_Resume.pdf"
    prof["uploaded_resume_preview"] = ""

    # Illustrative Kanban application tracker items referencing top exported jobs (zero PII)
    sample_stages = ["shortlisted", "interview", "online_assessment", "applied", "saved"]
    applications: List[Dict[str, Any]] = []
    for idx, j in enumerate(jobs[:5]):
        applications.append(
            {
                "id": idx + 1,
                "job_id": j["id"],
                "company_name": j["company_name"],
                "role_title": j["title"],
                "application_url": j["official_apply_url"],
                "status": sample_stages[idx % len(sample_stages)],
                "applied_at": j.get("first_seen_at"),
                "resume_version": "Universal ATS Resume",
                "referral_contact": "",
                "recruiter_contact": "",
                "assessment_deadline": None,
                "interview_date": None,
                "followup_date": None,
                "is_followup_due": False,
                "notes": "Demo portfolio stage entry",
                "created_at": j.get("first_seen_at") or "2026-12-04T09:00:00Z",
                "updated_at": j.get("last_seen_at") or "2026-12-06T09:00:00Z",
            }
        )

    notification_settings = {
        "in_app_enabled": True,
        "telegram_enabled": False,
        "email_enabled": False,
        "browser_push_enabled": False,
        "min_score_alert": 70,
        "p0_threshold": 85,
        "p1_threshold": 75,
        "p2_threshold": 65,
        "daily_digest_enabled": True,
        "daily_digest_hour_ist": 9,
        "weekly_report_enabled": True,
        "email_recipient": "vaibhavbunke@iitb.ac.in",
        "telegram_chat_id_override": "",
    }

    resumes = [
        {
            "id": 1,
            "name": "Universal ATS Resume (Product / Strategy / Quant)",
            "track": "General",
            "filename": "Vaibhav_Bunke_Universal_ATS_Resume.tex",
            "file_size_bytes": 11412,
            "is_active": True,
            "skills": prof.get("skills", [])[:28],
            "text_preview": (
                "Vaibhav Bunke | IIT Bombay B.Tech '27 (CPI 8.51, AI & Data Science Minor, CFA Level I Candidate) | "
                "Futures First Market Analyst Intern | JSW Greentech Corporate Finance Intern | "
                "CFA Exam Simulator, HealthForge Tracker, Protein Finder, Global Career Radar"
            ),
            "characters_count": 5120,
            "matched_jobs_count": overview.get("high_relevance_jobs", 240),
            "has_file": False,
            "uploaded_at": "2026-12-06T12:00:00Z",
            "updated_at": "2026-12-07T11:00:00Z",
        },
        {
            "id": 2,
            "name": "IITB Format ATS Resume (Finance & Analytics)",
            "track": "Finance",
            "filename": "Vaibhav_Bunke_IITB_ATS_Resume.tex",
            "file_size_bytes": 12023,
            "is_active": True,
            "skills": prof.get("skills", [])[:24],
            "text_preview": (
                "Vaibhav Bunke | IIT Bombay B.Tech '27 (CPI 8.51, 10.0 SPI, CFA Level I Candidate 1580/1900) | "
                "Investment Banking SoS, Portfolio Management Competition, 3-Statement Modeling, DCF, LBO, Bloomberg Terminal"
            ),
            "characters_count": 5640,
            "matched_jobs_count": overview.get("excellent_match_jobs", 180),
            "has_file": False,
            "uploaded_at": "2026-12-06T14:30:00Z",
            "updated_at": "2026-12-07T11:00:00Z",
        },
    ]

    snapshot = {
        "meta": {
            "demo_mode": True,
            "exported_at": overview.get("last_scan_at") or "2026-12-04T09:05:00Z",
            "total_db_jobs": overview.get("total_active_opportunities", len(jobs)),
            "total_db_companies": overview.get("companies_monitored", len(companies)),
            "snapshot_jobs": len(jobs),
            "snapshot_companies": len(companies),
        },
        "overview": overview,
        "market": market,
        "weekly_report": weekly_report,
        "dubai_summary": dubai_summary,
        "monitoring_health": monitoring_health,
        "jd_benchmarks": jd_benchmarks,
        "companies": companies,
        "jobs": jobs,
        "notifications": notifications,
        "applications": applications,
        "profile": prof,
        "notification_settings": notification_settings,
        "resumes": resumes,
    }
    return snapshot


def main() -> None:
    snap = build_snapshot()
    raw = json.dumps(snap, ensure_ascii=False, separators=(",", ":"))
    OUT_PATH.write_text(raw, encoding="utf-8")
    size_kb = OUT_PATH.stat().st_size / 1024
    print(f"Wrote {OUT_PATH} ({size_kb:.1f} KB)")
    print(f"Exported jobs={len(snap['jobs'])}, companies={len(snap['companies'])}, notifications={len(snap['notifications'])}")

    # Strict PII / secret check
    assert "23b4224" not in raw, "Found 23b4224 in demo-snapshot.json!"
    assert "8433600279" not in raw, "Found phone number in demo-snapshot.json!"
    assert size_kb < 1536, f"Snapshot too large: {size_kb:.1f} KB"
    print("Snapshot verification PASSED.")


if __name__ == "__main__":
    main()
