#!/usr/bin/env python3
"""Standalone CLI for Global Career Radar seeding, live scanning, maintenance & GitHub Actions."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.database import Base, db_session, engine, ensure_schema_migrations
from app.models import Company
from app.services.analytics import compute_overview_metrics, generate_weekly_intelligence_report
from app.services.monitor import enforce_india_focus_cleanup, rescore_all_active_jobs, run_batch_scan, run_expiry_and_deadline_maintenance, scan_company, seed_database


def main():
    parser = argparse.ArgumentParser(description="Global Career Radar CLI Monitor")
    parser.add_argument("--seed", action="store_true", help="Initialize tables and seed 520+ employers & profile")
    parser.add_argument("--cleanup-india", action="store_true", help="Enforce researched India hiring policy on stored jobs")
    parser.add_argument("--scan-foreign-remote", action="store_true", help="Scan all foreign_remote_ai ATS & feed sources")
    parser.add_argument("--scan-priority", type=str, default=None, help="high | normal | secondary | all")
    parser.add_argument("--limit", type=int, default=None, help="Max companies to scan")
    parser.add_argument("--no-notify", action="store_true", help="Suppress Telegram/Email dispatch during initial bulk seed")
    parser.add_argument("--maintenance", action="store_true", help="Run deadline & expiry cleanup")
    parser.add_argument("--rescore", action="store_true", help="Re-score all active jobs")
    parser.add_argument("--report", action="store_true", help="Print Weekly Intelligence Report summary")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations()

    with db_session() as db:
        if args.seed:
            seeded = seed_database(db)
            print(f"[SEED] {json.dumps(seeded)}")

        if args.cleanup_india:
            cleaned = enforce_india_focus_cleanup(db)
            print(f"[CLEANUP_INDIA] {json.dumps(cleaned)}")

        if args.scan_foreign_remote:
            comps = db.query(Company).filter(Company.hires_from_india_policy == "foreign_remote_ai").all()
            fr_summary = {"scanned": 0, "success": 0, "new_jobs": 0}
            for c in comps:
                r = scan_company(db, c, notify=not args.no_notify)
                fr_summary["scanned"] += 1
                if r.get("status") == "success":
                    fr_summary["success"] += 1
                    fr_summary["new_jobs"] += r.get("new_jobs", 0)
            print(f"[SCAN_FOREIGN_REMOTE] {json.dumps(fr_summary)}")

        if args.scan_priority:
            prio = None if args.scan_priority == "all" else args.scan_priority
            res = run_batch_scan(db, priority=prio, limit=args.limit, notify=not args.no_notify)
            print(f"[SCAN] {json.dumps(res['summary'])}")

        if args.maintenance:
            m = run_expiry_and_deadline_maintenance(db)
            print(f"[MAINTENANCE] {json.dumps(m)}")

        if args.rescore:
            cnt = rescore_all_active_jobs(db)
            print(f"[RESCORE] Re-scored {cnt} active jobs")

        if args.report:
            rep = generate_weekly_intelligence_report(db)
            print(rep["markdown"])

        overview = compute_overview_metrics(db)
        print(f"[OVERVIEW] {json.dumps(overview)}")


if __name__ == "__main__":
    main()
