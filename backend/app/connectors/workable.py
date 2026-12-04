from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .base import BaseConnector, ConnectorResult, RawJobPosting, build_http_client, html_to_text

PROMISING_KEYWORDS = (
    "analyst",
    "finance",
    "financial",
    "trading",
    "trader",
    "quant",
    "risk",
    "business",
    "strategy",
    "data",
    "graduate",
    "intern",
    "dubai",
)


def _parse_iso(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    except Exception:
        return None


def _format_location(item: Dict[str, Any]) -> str:
    parts: List[str] = []
    loc = item.get("location")
    if isinstance(loc, dict):
        primary = ", ".join(str(loc.get(k) or "").strip() for k in ("city", "region", "country") if loc.get(k))
        if primary:
            parts.append(primary)
    for extra in item.get("locations") or []:
        if isinstance(extra, dict):
            s = ", ".join(str(extra.get(k) or "").strip() for k in ("city", "region", "country") if extra.get(k))
        else:
            s = str(extra or "").strip()
        if s and s not in parts:
            parts.append(s)
    return "; ".join(parts)


class WorkableConnector(BaseConnector):
    """Connector for Workable public v3 jobs endpoint."""

    name = "workable"

    def fetch_jobs(self, company_name: str, config: Dict[str, Any], career_page_url: str) -> ConnectorResult:
        slug = (config.get("slug") or "").strip()
        if not slug:
            return ConnectorResult(status="skipped", error_message="Missing Workable slug")

        url = f"https://apply.workable.com/api/v3/accounts/{slug}/jobs"
        postings: List[RawJobPosting] = []
        detail_fetches = 0

        try:
            with build_http_client(timeout=18.0) as client:
                resp = client.post(
                    url,
                    json={"query": "", "location": [], "department": [], "worktype": [], "remote": []},
                    headers={"Content-Type": "application/json"},
                )
                if resp.status_code == 429:
                    return ConnectorResult(status="rate_limited", error_message="Workable rate limited (429)", http_status=429)
                if resp.status_code != 200:
                    return ConnectorResult(
                        status="error",
                        error_message=f"Workable HTTP {resp.status_code} for {slug}",
                        http_status=resp.status_code,
                    )
                results = resp.json().get("results") or []

                for item in results:
                    shortcode = str(item.get("shortcode") or item.get("id") or "").strip()
                    title = (item.get("title") or "").strip()
                    if not shortcode or not title:
                        continue

                    loc_raw = _format_location(item)
                    apply_url = f"https://apply.workable.com/{slug}/j/{shortcode}/"

                    dept_val = item.get("department")
                    if isinstance(dept_val, list):
                        dept = ", ".join(str(x).strip() for x in dept_val if x)
                    else:
                        dept = str(dept_val or "").strip()

                    emp_type = str(item.get("type") or "").strip()
                    work_mode = "remote" if item.get("remote") else ""
                    desc_html = ""
                    desc_text = f"Department: {dept}. Type: {emp_type}.".strip()

                    if detail_fetches < 12 and any(k in f"{title} {loc_raw}".lower() for k in PROMISING_KEYWORDS):
                        detail_fetches += 1
                        try:
                            dr = client.get(f"https://apply.workable.com/api/v2/accounts/{slug}/jobs/{shortcode}")
                            if dr.status_code == 200:
                                det = dr.json()
                                parts = [
                                    str(det.get("description") or ""),
                                    str(det.get("requirements") or ""),
                                    str(det.get("benefits") or ""),
                                ]
                                joined_html = "\n".join(p for p in parts if p.strip())
                                if joined_html:
                                    desc_html = joined_html
                                    parsed = html_to_text(joined_html)
                                    if parsed:
                                        desc_text = parsed
                        except Exception:
                            pass

                    postings.append(
                        RawJobPosting(
                            external_job_id=shortcode,
                            title=title,
                            official_apply_url=apply_url,
                            location_raw=loc_raw,
                            source_name=f"Workable ({slug})",
                            source_type="official_ats",
                            department=dept,
                            work_mode=work_mode,
                            employment_type=emp_type,
                            description_html=desc_html,
                            description_text=desc_text,
                            posted_at=_parse_iso(item.get("published")),
                            raw_metadata={"slug": slug, "shortcode": shortcode},
                        )
                    )
        except Exception as exc:
            if not postings:
                return ConnectorResult(status="error", error_message=f"Workable request failed: {exc}")

        return ConnectorResult(status="success", jobs=postings, http_status=200)
