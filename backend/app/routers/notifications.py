import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import Notification, NotificationSetting, User
from ..schemas import NotificationSettingsUpdate
from ..services.notifications import send_email_raw, send_telegram_raw

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


def _serialize_notif(n: Notification) -> dict:
    return {
        "id": n.id,
        "job_id": n.job_id,
        "priority": n.priority,
        "category": n.category,
        "title": n.title,
        "message": n.message,
        "channels_sent": json.loads(n.channels_sent_json or "[]"),
        "is_read": n.is_read,
        "created_at": n.created_at.isoformat(),
    }


@router.get("")
def list_notifications(
    unread_only: bool = False,
    priority: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = Query(default=60, ge=1, le=200),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Notification)
    if unread_only:
        q = q.filter(Notification.is_read == False)
    if priority:
        q = q.filter(Notification.priority == priority)
    if category:
        q = q.filter(Notification.category == category)

    unread_count = db.query(Notification).filter(Notification.is_read == False).count()
    items = q.order_by(Notification.created_at.desc()).limit(limit).all()
    return {"unread_count": unread_count, "items": [_serialize_notif(n) for n in items]}


@router.post("/{notif_id}/read")
def mark_read(notif_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter(Notification.id == notif_id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.is_read = True
    db.commit()
    return {"ok": True}


@router.post("/read-all")
def mark_all_read(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.is_read == False).update({"is_read": True})
    db.commit()
    return {"ok": True}


@router.get("/settings")
def get_notif_settings(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(NotificationSetting).first()
    if not s:
        s = NotificationSetting()
        db.add(s)
        db.commit()
        db.refresh(s)
    return {
        "in_app_enabled": s.in_app_enabled,
        "telegram_enabled": s.telegram_enabled,
        "email_enabled": s.email_enabled,
        "browser_push_enabled": s.browser_push_enabled,
        "min_score_alert": s.min_score_alert,
        "p0_threshold": s.p0_threshold,
        "p1_threshold": s.p1_threshold,
        "p2_threshold": s.p2_threshold,
        "daily_digest_enabled": s.daily_digest_enabled,
        "daily_digest_hour_ist": s.daily_digest_hour_ist,
        "weekly_report_enabled": s.weekly_report_enabled,
        "email_recipient": s.email_recipient,
        "telegram_chat_id_override": s.telegram_chat_id_override,
    }


@router.patch("/settings")
def update_notif_settings(payload: NotificationSettingsUpdate, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(NotificationSetting).first()
    if not s:
        s = NotificationSetting()
        db.add(s)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(s, k, v)
    db.commit()
    db.refresh(s)
    return get_notif_settings(_user, db)


@router.post("/test-telegram")
def test_telegram(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(NotificationSetting).first()
    chat_override = s.telegram_chat_id_override if s else ""
    msg = (
        "🚨 <b>GLOBAL CAREER RADAR — TEST ALERT</b>\n"
        "Your Telegram instant alert pipeline is connected and active for Vaibhav Bunke (IIT Bombay '27)."
    )
    return send_telegram_raw(msg, apply_url="https://github.com/VaibhavBunke777", chat_id_override=chat_override)


@router.post("/test-email")
def test_email(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(NotificationSetting).first()
    rec = s.email_recipient if s else ""
    return send_email_raw(
        "Global Career Radar — SMTP Test Alert",
        "<p>Your Global Career Radar email notification channel is active.</p>",
        "Your Global Career Radar email notification channel is active.",
        recipient_override=rec,
    )
