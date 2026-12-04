from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import NotificationSetting, User
from ..services.analytics import compute_market_analytics, compute_overview_metrics, generate_weekly_intelligence_report
from ..services.notifications import send_email_raw

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/overview")
def get_overview(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return compute_overview_metrics(db)


@router.get("/market")
def get_market(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return compute_market_analytics(db)


@router.get("/weekly-report")
def get_weekly_report(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return generate_weekly_intelligence_report(db)


@router.post("/weekly-report/email")
def email_weekly_report(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rep = generate_weekly_intelligence_report(db)
    s = db.query(NotificationSetting).first()
    rec = s.email_recipient if s else ""
    html = f"<pre style='font-family:monospace;white-space:pre-wrap;background:#0b0e14;color:#e5e7eb;padding:20px'>{rep['markdown']}</pre>"
    return send_email_raw("Your Global Career Intelligence Report", html, rep["markdown"], recipient_override=rec)
