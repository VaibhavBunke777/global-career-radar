"""APScheduler persistent background monitoring worker."""

import logging
from apscheduler.schedulers.background import BackgroundScheduler

from ..config import get_settings
from ..database import db_session
from .analytics import generate_weekly_intelligence_report
from .monitor import run_batch_scan, run_dubai_finance_scheduled_scan, run_expiry_and_deadline_maintenance
from .notifications import send_email_raw

logger = logging.getLogger("career_radar.scheduler")
scheduler = BackgroundScheduler(timezone="UTC")


def _job_scan_high():
    with db_session() as db:
        run_batch_scan(db, priority="high", notify=True)


def _job_scan_normal():
    with db_session() as db:
        run_batch_scan(db, priority="normal", notify=True)


def _job_scan_secondary():
    with db_session() as db:
        run_batch_scan(db, priority="secondary", notify=True)


def _job_maintenance():
    with db_session() as db:
        run_expiry_and_deadline_maintenance(db)


def _job_scan_dubai_finance():
    with db_session() as db:
        run_dubai_finance_scheduled_scan(db, notify=True)


def _job_weekly_report():
    with db_session() as db:
        rep = generate_weekly_intelligence_report(db)
        html = f"<pre style='font-family:monospace;white-space:pre-wrap'>{rep['markdown']}</pre>"
        send_email_raw("Global Career Radar — Your Weekly Career Intelligence Report", html, rep["markdown"])


def start_scheduler() -> None:
    settings = get_settings()
    if not settings.enable_scheduler or scheduler.running:
        return

    scheduler.add_job(_job_scan_high, "interval", minutes=settings.high_priority_interval_min, id="scan_high", replace_existing=True, max_instances=1)
    scheduler.add_job(_job_scan_normal, "interval", minutes=settings.normal_priority_interval_min, id="scan_normal", replace_existing=True, max_instances=1)
    scheduler.add_job(_job_scan_secondary, "interval", minutes=settings.secondary_feed_interval_min, id="scan_secondary", replace_existing=True, max_instances=1)
    scheduler.add_job(_job_scan_dubai_finance, "interval", minutes=settings.dubai_finance_interval_min, id="scan_dubai_finance", replace_existing=True, max_instances=1)
    scheduler.add_job(_job_maintenance, "interval", hours=6, id="maintenance", replace_existing=True, max_instances=1)
    scheduler.add_job(_job_weekly_report, "cron", day_of_week="sun", hour=14, minute=30, id="weekly_report", replace_existing=True)

    scheduler.start()
    logger.info("APScheduler background monitoring started.")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
