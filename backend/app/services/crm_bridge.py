"""Read-only bridge to Vaibhav's existing Mission Placements CRM SQLite database."""

import os
import sqlite3
from typing import Dict, List
from ..config import get_settings


def _normalized_key(name: str) -> str:
    return "".join(ch for ch in (name or "").lower() if ch.isalnum())


def load_crm_referral_counts() -> Dict[str, int]:
    """Return mapping of normalized company name -> count of referral leads in pipeline.db (read-only)."""
    settings = get_settings()
    db_path = settings.crm_db_path
    counts: Dict[str, int] = {}
    if not db_path or not os.path.exists(db_path):
        return counts
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        cur = conn.cursor()
        rows = cur.execute("SELECT company, COUNT(*) FROM leads GROUP BY company").fetchall()
        conn.close()
        for comp, cnt in rows:
            if comp:
                key = _normalized_key(comp)
                counts[key] = counts.get(key, 0) + int(cnt or 0)
    except Exception:
        return counts
    return counts


def get_company_referral_leads(company_name: str, limit: int = 12) -> List[Dict]:
    """Return read-only list of referral contacts from existing CRM matching company_name."""
    settings = get_settings()
    db_path = settings.crm_db_path
    if not db_path or not os.path.exists(db_path) or not company_name:
        return []
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        # Match by prefix/contains cleanly
        token = company_name.split("(")[0].strip()
        rows = cur.execute(
            """
            SELECT lead_id, company, contact_name, designation, email, linkedin_url, domain, tier, target_resume, status, notes
            FROM leads
            WHERE lower(company) LIKE ?
            ORDER BY CASE tier WHEN 'Tier 1' THEN 1 WHEN 'Tier 2' THEN 2 ELSE 3 END
            LIMIT ?
            """,
            (f"%{token.lower()}%", limit),
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception:
        return []
