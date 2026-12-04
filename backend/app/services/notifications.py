"""Real-Time Multi-Channel Notification Engine (In-App SSE, Telegram Bot, SMTP Email)."""

import asyncio
from datetime import datetime, timedelta, timezone
import json
import smtplib
from email.message import EmailMessage
from typing import Any, Dict, List, Optional
import httpx
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Job, Notification, NotificationSetting, utcnow

IST_OFFSET = timedelta(hours=5, minutes=30)


class LiveEventBroker:
    """In-memory pub/sub queue for Server-Sent Events (SSE) in the dashboard."""

    def __init__(self) -> None:
        self._subscribers: List[asyncio.Queue] = []

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subscribers.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        if q in self._subscribers:
            self._subscribers.remove(q)

    def publish_sync(self, event_type: str, data: Dict[str, Any]) -> None:
        payload = {"type": event_type, "data": data, "ts": datetime.now(timezone.utc).isoformat()}
        for q in list(self._subscribers):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                pass


event_broker = LiveEventBroker()


def _format_ist(dt: Optional[datetime]) -> str:
    base = dt or utcnow()
    ist = base + IST_OFFSET
    return ist.strftime("%d %B %Y, %I:%M %p IST")


def _format_date(dt: Optional[datetime]) -> str:
    if not dt:
        return "Not verified"
    return (dt + IST_OFFSET).strftime("%d %B %Y")


def classify_notification_priority(job: Job, is_followed_company: bool, settings_row: NotificationSetting) -> Optional[str]:
    if is_followed_company and job.match_score >= 55 and job.eligibility_status != "likely_ineligible":
        return "P0" if job.match_score >= 80 else "P1"

    p0_t = settings_row.p0_threshold if settings_row.p0_threshold is not None else 85
    p1_t = settings_row.p1_threshold if settings_row.p1_threshold is not None else 70
    p2_t = settings_row.p2_threshold if settings_row.p2_threshold is not None else 55

    if job.match_score < p2_t:
        return None
    if job.match_score >= p0_t and job.eligibility_status == "confirmed_eligible":
        return "P0"
    if job.match_score >= p1_t and job.eligibility_status != "likely_ineligible":
        return "P1"
    if job.match_score >= p2_t and job.eligibility_status != "likely_ineligible":
        return "P2"
    return None


def build_telegram_message(job: Job) -> str:
    why_list = json.loads(job.why_matches_json or "[]")
    why_lines = "\n".join(f"• {w}" for w in why_list[:3]) or "• Matches candidate profile"
    grad_label = job.graduation_year_eligibility or "Requires verification"
    posted_label = _format_date(job.posted_at) if job.posted_at else "Not disclosed (newly detected)"
    deadline_label = _format_date(job.deadline_at) if job.deadline_at else "Not specified."
    loc_label = job.location_raw or job.country or "Not disclosed"
    status_label = {
        "newly_published": "Newly Posted",
        "newly_discovered": "Newly Discovered",
        "reposted": "Reopened / Reposted",
        "updated": "Updated",
    }.get(job.lifecycle_status, "Active")

    return (
        f"🚨 <b>NEW OPPORTUNITY DETECTED</b>\n"
        f"<b>Company:</b> {job.company_name}\n"
        f"<b>Role:</b> {job.title}\n"
        f"<b>Location:</b> {loc_label}\n"
        f"<b>Category:</b> {job.industry}\n"
        f"<b>Experience:</b> {job.experience_text}\n"
        f"<b>Graduation eligibility:</b> {grad_label}\n"
        f"<b>Eligibility Status:</b> {job.eligibility_status.replace('_', ' ').title()}\n"
        f"<b>Match Score:</b> {job.match_score}/100 ({job.match_tier})\n"
        f"<b>Application Status:</b> {status_label}\n"
        f"<b>Posted:</b> {posted_label}\n\n"
        f"<b>Why this matches:</b>\n{why_lines}\n\n"
        f"<b>Deadline:</b> {deadline_label}\n"
        f"<b>Source:</b> {job.source_name}\n"
        f"<b>Detected at:</b> {_format_ist(job.first_seen_at)}"
    )


def send_telegram_raw(text: str, apply_url: Optional[str] = None, chat_id_override: str = "") -> Dict[str, Any]:
    cfg = get_settings()
    token = (cfg.telegram_bot_token or "").strip()
    chat_id = (chat_id_override or cfg.telegram_chat_id or "").strip()
    if not token or not chat_id:
        return {
            "ok": False,
            "error": "Telegram not configured. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env (create bot via @BotFather).",
        }
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload: Dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if apply_url:
        payload["reply_markup"] = {
            "inline_keyboard": [[{"text": "APPLY ON OFFICIAL CAREER PAGE", "url": apply_url}]]
        }
    try:
        with httpx.Client(timeout=10.0) as client:
            r = client.post(url, json=payload)
            if r.status_code == 200 and r.json().get("ok"):
                return {"ok": True}
            return {"ok": False, "error": f"Telegram API HTTP {r.status_code}: {r.text[:250]}"}
    except Exception as exc:
        return {"ok": False, "error": f"Telegram request failed: {exc}"}


def send_email_raw(subject: str, html_body: str, text_body: str, recipient_override: str = "") -> Dict[str, Any]:
    cfg = get_settings()
    host = (cfg.smtp_host or "").strip()
    port = int(cfg.smtp_port or 465)
    user = (cfg.smtp_user or "").strip()
    password = (cfg.smtp_password or "").strip()
    recipient = (recipient_override or cfg.email_to or user).strip()
    sender = (cfg.email_from or user).strip()

    if not user or not password or not recipient:
        return {
            "ok": False,
            "error": "Email SMTP not configured. Set SMTP_USER, SMTP_PASSWORD (Gmail App Password), and EMAIL_TO in .env.",
        }

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = recipient
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=15) as server:
                server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.starttls()
                server.login(user, password)
                server.send_message(msg)
        return {"ok": True, "recipient": recipient}
    except Exception as exc:
        return {"ok": False, "error": f"SMTP delivery failed: {exc}"}


def dispatch_job_notification(
    db: Session,
    job: Job,
    is_followed_company: bool,
    category: str = "new_job",
    settings_row: Optional[NotificationSetting] = None,
) -> Optional[Notification]:
    if not settings_row:
        settings_row = db.query(NotificationSetting).first()
    if not settings_row:
        settings_row = NotificationSetting()

    priority = classify_notification_priority(job, is_followed_company, settings_row)
    if not priority:
        return None

    channels_sent: List[str] = []
    title = f"[{priority}] {job.company_name} — {job.title} ({job.match_score}/100)"
    why_list = json.loads(job.why_matches_json or "[]")
    msg_summary = (
        f"{job.location_raw or job.country} | {job.experience_text} | "
        f"{job.eligibility_status.replace('_', ' ').title()} | "
        f"{why_list[0] if why_list else 'Matches profile'}"
    )

    # 1. In-App Notification
    if settings_row.in_app_enabled:
        channels_sent.append("in_app")

    # 2. Telegram Immediate for P0/P1 (respecting min_score_alert)
    if (
        settings_row.telegram_enabled
        and priority in ("P0", "P1")
        and (job.match_score >= settings_row.min_score_alert or is_followed_company)
    ):
        tg_res = send_telegram_raw(
            build_telegram_message(job),
            apply_url=job.official_apply_url,
            chat_id_override=settings_row.telegram_chat_id_override,
        )
        if tg_res.get("ok"):
            channels_sent.append("telegram")

    # 3. Email Immediate for P0 (or followed company)
    if settings_row.email_enabled and priority == "P0":
        why_html = "".join(f"<li>{w}</li>" for w in why_list[:4])
        html = f"""
        <div style="font-family:Inter,Arial,sans-serif;background:#0b0e14;color:#e5e7eb;padding:24px;border-radius:8px;">
          <div style="color:#10b981;font-weight:700;font-size:12px;letter-spacing:1px;">GLOBAL CAREER RADAR • P0 IMMEDIATE ALERT</div>
          <h2 style="color:#ffffff;margin:8px 0 4px;">{job.company_name} — {job.title}</h2>
          <p style="color:#9ca3af;margin:0 0 16px;">{job.location_raw or job.country} • Match Score: <strong style="color:#10b981;">{job.match_score}/100</strong> • {job.eligibility_status.replace('_',' ').title()}</p>
          <ul style="color:#d1d5db;line-height:1.6;">{why_html}</ul>
          <p style="margin-top:20px;"><a href="{job.official_apply_url}" style="background:#2563eb;color:#fff;padding:10px 18px;border-radius:6px;text-decoration:none;font-weight:600;">Apply on Official Career Page →</a></p>
          <p style="color:#6b7280;font-size:12px;margin-top:16px;">Source: {job.source_name} • Detected: {_format_ist(job.first_seen_at)}</p>
        </div>
        """
        em_res = send_email_raw(
            f"🚨 [{job.match_score}/100] {job.company_name}: {job.title}",
            html,
            build_telegram_message(job),
            recipient_override=settings_row.email_recipient,
        )
        if em_res.get("ok"):
            channels_sent.append("email")

    notif = Notification(
        job_id=job.id,
        priority=priority,
        category="followed_company" if is_followed_company and category == "new_job" else category,
        title=title[:250],
        message=msg_summary,
        channels_sent_json=json.dumps(channels_sent),
        is_read=False,
    )
    db.add(notif)
    db.flush()

    event_broker.publish_sync(
        "notification",
        {
            "id": notif.id,
            "job_id": job.id,
            "priority": priority,
            "category": notif.category,
            "title": notif.title,
            "message": notif.message,
            "official_apply_url": job.official_apply_url,
            "match_score": job.match_score,
        },
    )
    return notif


def create_system_notification(db: Session, category: str, title: str, message: str, priority: str = "P1") -> Notification:
    notif = Notification(
        job_id=None,
        priority=priority,
        category=category,
        title=title[:250],
        message=message,
        channels_sent_json=json.dumps(["in_app"]),
        is_read=False,
    )
    db.add(notif)
    db.flush()
    event_broker.publish_sync("system_alert", {"id": notif.id, "title": notif.title, "message": notif.message})
    return notif
