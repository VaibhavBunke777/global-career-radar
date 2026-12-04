"""Market Intelligence Analytics & Weekly Global Career Intelligence Report Generator."""

from collections import Counter
from datetime import timedelta
from typing import Any, Dict, List
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Application, Company, Job, Notification, ScanRun, utcnow


def compute_overview_metrics(db: Session) -> Dict[str, Any]:
    now = utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    soon_cutoff = now + timedelta(days=7)

    total_active = db.query(Job).filter(Job.is_active == True).count()
    new_today = db.query(Job).filter(Job.is_active == True, Job.first_seen_at >= today_start).count()
    high_match = db.query(Job).filter(Job.is_active == True, Job.match_score >= 70, Job.eligibility_status != "likely_ineligible").count()
    excellent_match = db.query(Job).filter(Job.is_active == True, Job.match_score >= 85, Job.eligibility_status != "likely_ineligible").count()
    companies_total = db.query(Company).count()
    live_ats_companies = db.query(Company).filter(Company.ats_type != "direct_portal").count()
    active_monitors = db.query(Company).filter(Company.monitoring_status == "active").count()
    intl_active = db.query(Job).filter(Job.is_active == True, Job.is_international == True).count()
    india_active = db.query(Job).filter(Job.is_active == True, (Job.is_india == True) | (Job.remote_from_india == True)).count()
    india_high_match = db.query(Job).filter(Job.is_active == True, (Job.is_india == True) | (Job.remote_from_india == True), Job.match_score >= 70, Job.eligibility_status != "likely_ineligible").count()
    foreign_remote_ai = db.query(Job).filter(Job.is_active == True, Job.is_foreign_remote_ai == True).count()
    dubai_finance_active = db.query(Job).filter(Job.is_active == True, Job.is_dubai_finance == True, Job.is_emiratisation_only == False).count()
    dubai_finance_new_today = db.query(Job).filter(Job.is_active == True, Job.is_dubai_finance == True, Job.is_emiratisation_only == False, Job.first_seen_at >= today_start).count()
    verify_elig = db.query(Job).filter(Job.is_active == True, Job.eligibility_status == "potentially_eligible", Job.match_score >= 70).count()
    apps_submitted = db.query(Application).filter(Application.status.notin_(["Discovered", "Shortlisted", "Withdrawn"])).count()
    upcoming_deadlines = db.query(Job).filter(Job.is_active == True, Job.deadline_at != None, Job.deadline_at <= soon_cutoff).count()
    unread_alerts = db.query(Notification).filter(Notification.is_read == False).count()

    last_scan = db.query(ScanRun).order_by(ScanRun.started_at.desc()).first()

    return {
        "total_active_opportunities": total_active,
        "new_jobs_today": new_today,
        "high_relevance_jobs": high_match,
        "excellent_match_jobs": excellent_match,
        "companies_monitored": companies_total,
        "live_ats_sources": live_ats_companies,
        "active_monitors": active_monitors,
        "india_opportunities": india_active,
        "india_high_match": india_high_match,
        "foreign_remote_ai_opportunities": foreign_remote_ai,
        "dubai_finance_opportunities": dubai_finance_active,
        "dubai_finance_new_today": dubai_finance_new_today,
        "international_opportunities": intl_active,
        "jobs_requiring_verification": verify_elig,
        "applications_submitted": apps_submitted,
        "upcoming_deadlines": upcoming_deadlines,
        "unread_notifications": unread_alerts,
        "last_scan_at": last_scan.started_at.isoformat() if last_scan else None,
        "last_scan_status": last_scan.status if last_scan else "idle",
    }


def compute_market_analytics(db: Session) -> Dict[str, Any]:
    active_jobs = db.query(Job).filter(Job.is_active == True).all()

    # Discovery timeline (last 14 days)
    now = utcnow()
    day_counts: Counter = Counter()
    for i in range(13, -1, -1):
        day_str = (now - timedelta(days=i)).strftime("%Y-%m-%d")
        day_counts[day_str] = 0
    for j in active_jobs:
        if j.first_seen_at:
            d = j.first_seen_at.strftime("%Y-%m-%d")
            if d in day_counts:
                day_counts[d] += 1
    jobs_over_time = [{"date": k, "count": v} for k, v in day_counts.items()]

    by_industry = Counter(j.industry for j in active_jobs)
    by_country = Counter(j.country for j in active_jobs)
    by_company = Counter(j.company_name for j in active_jobs)
    fresher_by_company = Counter(j.company_name for j in active_jobs if j.match_score >= 70 and j.eligibility_status != "likely_ineligible")

    india_count = sum(1 for j in active_jobs if j.is_india)
    intl_count = sum(1 for j in active_jobs if j.is_international)
    high_match_count = sum(1 for j in active_jobs if j.match_score >= 70)
    disclosed_salaries = sum(1 for j in active_jobs if j.salary_raw and j.salary_raw != "Not disclosed")

    apps = db.query(Application).all()
    app_statuses = Counter(a.status for a in apps)
    total_apps = len(apps)
    interviews = sum(app_statuses.get(s, 0) for s in ["Interview", "Offer"])
    assessments = sum(app_statuses.get(s, 0) for s in ["Online Assessment", "Interview", "Offer"])

    return {
        "jobs_over_time": jobs_over_time,
        "jobs_by_industry": [{"name": k, "count": v} for k, v in by_industry.most_common(12)],
        "jobs_by_country": [{"name": k, "count": v} for k, v in by_country.most_common(14)],
        "most_active_recruiters": [{"name": k, "count": v} for k, v in by_company.most_common(12)],
        "top_fresher_hirers": [{"name": k, "count": v} for k, v in fresher_by_company.most_common(12)],
        "india_vs_international": {
            "india": india_count,
            "international": intl_count,
            "remote_from_india": sum(1 for j in active_jobs if j.remote_from_india),
        },
        "high_match_count": high_match_count,
        "salaries_disclosed_count": disclosed_salaries,
        "application_funnel": {
            "total": total_apps,
            "by_status": dict(app_statuses),
            "assessment_rate_pct": round((assessments / total_apps * 100), 1) if total_apps else 0.0,
            "interview_rate_pct": round((interviews / total_apps * 100), 1) if total_apps else 0.0,
        },
    }


def generate_weekly_intelligence_report(db: Session) -> Dict[str, Any]:
    now = utcnow()
    week_ago = now - timedelta(days=7)

    best_10 = (
        db.query(Job)
        .filter(Job.is_active == True, Job.is_not_interested == False, Job.eligibility_status != "likely_ineligible")
        .order_by(Job.match_score.desc(), Job.first_seen_at.desc())
        .limit(10)
        .all()
    )

    surging_companies = (
        db.query(Company)
        .filter(Company.velocity_7d > 0)
        .order_by(Company.velocity_7d.desc(), Company.fresher_jobs_count.desc())
        .limit(10)
        .all()
    )

    deadlines = (
        db.query(Job)
        .filter(Job.is_active == True, Job.deadline_at != None, Job.deadline_at >= now)
        .order_by(Job.deadline_at.asc())
        .limit(8)
        .all()
    )

    grad_programs = (
        db.query(Job)
        .filter(Job.is_active == True, Job.employment_type == "graduate_program", Job.match_score >= 65)
        .order_by(Job.match_score.desc())
        .limit(8)
        .all()
    )

    recommended_to_follow = (
        db.query(Company)
        .filter(Company.is_followed == False, Company.fresher_jobs_count >= 2)
        .order_by(Company.fresher_jobs_count.desc(), Company.prestige_score.desc())
        .limit(8)
        .all()
    )

    new_this_week = db.query(Job).filter(Job.first_seen_at >= week_ago).count()

    next_actions = [
        f"Review and apply to your top {min(5, len(best_10))} opportunities (85+ / 70+ match scores) via official career URLs.",
        "Check International Opportunities marked 'Potentially Eligible' to verify 2027 visa sponsorship rules before applying.",
        "Upload your latest domain-tailored resume in Settings if you customized bullets for Quant, Finance, Product, or Consulting.",
    ]
    if recommended_to_follow:
        names = ", ".join(c.name for c in recommended_to_follow[:3])
        next_actions.append(f"Consider following high-velocity fresher hirers: {names}.")

    md_lines = [
        f"# Your Global Career Intelligence Report",
        f"Generated: {now.strftime('%Y-%m-%d %H:%M UTC')} | New vacancies discovered past 7 days: **{new_this_week}**",
        "",
        "## 1. Top 10 Best Opportunities Discovered",
    ]
    for idx, j in enumerate(best_10, 1):
        md_lines.append(f"{idx}. **{j.company_name} — {j.title}** ({j.match_score}/100 | {j.location_raw or j.country} | {j.eligibility_status.replace('_', ' ').title()}) — [Apply Official]({j.official_apply_url})")

    md_lines.append("\n## 2. Companies Hiring Actively (7-Day Velocity)")
    for c in surging_companies:
        md_lines.append(f"- **{c.name}** ({c.industry}): {c.velocity_7d} new roles this week | {c.fresher_jobs_count} fresher-matched roles ({c.velocity_trend})")

    md_lines.append("\n## 3. New Graduate Programs")
    if grad_programs:
        for g in grad_programs:
            md_lines.append(f"- **{g.company_name}** — {g.title} ({g.match_score}/100)")
    else:
        md_lines.append("- No new tagged graduate programs detected this cycle; check standard Analyst & Intern roles.")

    md_lines.append("\n## 4. Recommended Companies to Follow")
    for c in recommended_to_follow:
        md_lines.append(f"- **{c.name}** ({c.fresher_jobs_count} matching roles)")

    md_lines.append("\n## 5. Suggested Next Actions")
    for act in next_actions:
        md_lines.append(f"- {act}")

    return {
        "title": "Your Global Career Intelligence Report",
        "generated_at": now.isoformat(),
        "new_this_week": new_this_week,
        "best_10": [
            {
                "id": j.id,
                "company": j.company_name,
                "title": j.title,
                "location": j.location_raw or j.country,
                "match_score": j.match_score,
                "eligibility_status": j.eligibility_status,
                "official_apply_url": j.official_apply_url,
            }
            for j in best_10
        ],
        "active_companies": [
            {
                "id": c.id,
                "name": c.name,
                "industry": c.industry,
                "velocity_7d": c.velocity_7d,
                "fresher_jobs_count": c.fresher_jobs_count,
                "velocity_trend": c.velocity_trend,
            }
            for c in surging_companies
        ],
        "upcoming_deadlines": [
            {
                "id": d.id,
                "company": d.company_name,
                "title": d.title,
                "deadline_at": d.deadline_at.isoformat() if d.deadline_at else None,
            }
            for d in deadlines
        ],
        "graduate_programs": [
            {"id": g.id, "company": g.company_name, "title": g.title, "match_score": g.match_score}
            for g in grad_programs
        ],
        "recommended_to_follow": [
            {"id": c.id, "name": c.name, "industry": c.industry, "fresher_jobs_count": c.fresher_jobs_count}
            for c in recommended_to_follow
        ],
        "next_actions": next_actions,
        "markdown": "\n".join(md_lines),
    }
