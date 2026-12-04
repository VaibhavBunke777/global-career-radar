import asyncio
import json
import os
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Depends, Query
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..config import APP_ROOT, get_settings
from ..database import db_session, get_db
from ..models import Company, ScanRun, User
from ..services.monitor import (
    get_live_refresh_status,
    run_batch_scan,
    run_expiry_and_deadline_maintenance,
    run_live_refresh,
    should_start_live_refresh,
)
from ..services.notifications import event_broker
from ..services.scheduler import scheduler

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    companies_cnt = db.query(Company).count()
    active_ats = db.query(Company).filter(Company.monitoring_status == "active").count()
    failed_sources = db.query(Company).filter(Company.consecutive_failures > 0).count()
    return {
        "status": "ok",
        "scheduler_running": scheduler.running,
        "companies_count": companies_cnt,
        "active_ats_connectors": active_ats,
        "sources_with_warnings": failed_sources,
    }


@router.get("/monitoring-health")
def monitoring_health(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    recent_runs = db.query(ScanRun).order_by(ScanRun.started_at.desc()).limit(40).all()
    failing_companies = (
        db.query(Company)
        .filter(Company.ats_type != "direct_portal", Company.consecutive_failures > 0)
        .order_by(Company.consecutive_failures.desc())
        .all()
    )
    settings = get_settings()
    return {
        "scheduler_running": scheduler.running,
        "intervals_minutes": {
            "high_priority": settings.high_priority_interval_min,
            "normal_priority": settings.normal_priority_interval_min,
            "secondary_feed": settings.secondary_feed_interval_min,
            "dubai_finance": settings.dubai_finance_interval_min,
        },
        "integrations_configured": {
            "telegram": bool(settings.telegram_bot_token and settings.telegram_chat_id),
            "email_smtp": bool(settings.smtp_user and settings.smtp_password),
            "llm_key": bool(settings.gemini_api_key or settings.openai_api_key),
        },
        "failing_sources": [
            {
                "id": c.id,
                "name": c.name,
                "ats_type": c.ats_type,
                "status": c.monitoring_status,
                "consecutive_failures": c.consecutive_failures,
                "last_error": c.last_error,
            }
            for c in failing_companies
        ],
        "recent_runs": [
            {
                "id": r.id,
                "source_name": r.source_name,
                "ats_type": r.ats_type,
                "started_at": r.started_at.isoformat(),
                "status": r.status,
                "jobs_fetched": r.jobs_fetched,
                "new_jobs": r.new_jobs,
                "updated_jobs": r.updated_jobs,
                "expired_jobs": r.expired_jobs,
                "duration_ms": r.duration_ms,
                "error_message": r.error_message,
            }
            for r in recent_runs
        ],
    }


def _bg_scan(priority: Optional[str], limit: Optional[int]):
    with db_session() as db:
        run_batch_scan(db, priority=priority, limit=limit, notify=True)


def _bg_live_refresh(scope: str, limit: int):
    with db_session() as db:
        run_live_refresh(db, scope=scope, limit=limit, notify=True)


@router.get("/refresh-status")
def refresh_status(_user: User = Depends(get_current_user)):
    return get_live_refresh_status()


@router.post("/refresh-latest")
def trigger_refresh_latest(
    background_tasks: BackgroundTasks,
    scope: str = Query(default="latest", pattern="^(latest|india|foreign_remote|dubai_finance|all)$"),
    limit: int = Query(default=40, ge=5, le=200),
    force: bool = Query(default=True),
    min_age_seconds: int = Query(default=120, ge=0, le=3600),
    sync: bool = Query(default=False),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    can_start, reason = should_start_live_refresh(force=force, min_age_seconds=min_age_seconds)
    if not can_start:
        return {
            "ok": True,
            "started": False,
            "reason": reason,
            "status": get_live_refresh_status(),
        }
    if sync:
        res = run_live_refresh(db, scope=scope, limit=limit, notify=True)
        return {"ok": True, "started": True, "reason": "completed", **res}
    background_tasks.add_task(_bg_live_refresh, scope, limit)
    return {
        "ok": True,
        "started": True,
        "reason": "started",
        "message": f"Live refresh started (scope={scope}, boards={limit})",
        "status": get_live_refresh_status(),
    }


@router.post("/scan-now")
def trigger_scan_now(
    background_tasks: BackgroundTasks,
    priority: Optional[str] = Query(default="high"),
    limit: Optional[int] = Query(default=20),
    sync: bool = Query(default=False),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prio = None if priority == "all" else priority
    if sync:
        return run_batch_scan(db, priority=prio, limit=limit, notify=True)
    background_tasks.add_task(_bg_scan, prio, limit)
    return {"ok": True, "message": f"Background scan started (priority={priority}, limit={limit})"}


@router.post("/maintenance")
def trigger_maintenance(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return run_expiry_and_deadline_maintenance(db)


@router.get("/backup-db")
def download_backup(_user: User = Depends(get_current_user)):
    db_file = APP_ROOT / "data" / "career_radar.db"
    if not os.path.exists(db_file):
        return {"error": "SQLite database file not found (cloud PostgreSQL uses managed snapshots)."}
    return FileResponse(path=str(db_file), filename="career_radar_backup.db", media_type="application/octet-stream")


@router.get("/events")
async def sse_events(_user: User = Depends(get_current_user)):
    queue = event_broker.subscribe()

    async def stream():
        try:
            yield f"data: {json.dumps({'type': 'connected'})}\n\n"
            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield f"data: {json.dumps(msg)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            event_broker.unsubscribe(queue)

    return StreamingResponse(stream(), media_type="text/event-stream")
