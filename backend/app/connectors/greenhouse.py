from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from .base import BaseConnector, ConnectorResult, RawJobPosting, build_http_client, html_to_text


def _parse_iso_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    except Exception:
        return None


class GreenhouseConnector(BaseConnector):
    name = "greenhouse"

    def fetch_jobs(self, company_name: str, config: Dict[str, Any], career_page_url: str) -> ConnectorResult:
        board_token = (config.get("board_token") or config.get("slug") or "").strip()
        if not board_token:
            return ConnectorResult(status="skipped", error_message="Missing Greenhouse board_token")

        url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true"
        try:
            with build_http_client(timeout=18.0) as client:
                resp = client.get(url)
                if resp.status_code == 429:
                    return ConnectorResult(status="rate_limited", error_message="Greenhouse rate limited (429)", http_status=429)
                if resp.status_code != 200:
                    return ConnectorResult(
                        status="error",
                        error_message=f"Greenhouse HTTP {resp.status_code} for {board_token}",
                        http_status=resp.status_code,
                    )
                data = resp.json()
        except Exception as exc:
            return ConnectorResult(status="error", error_message=f"Greenhouse request failed: {exc}")

        postings: List[RawJobPosting] = []
        for item in data.get("jobs", []):
            job_id = str(item.get("id") or "")
            title = (item.get("title") or "").strip()
            apply_url = (item.get("absolute_url") or career_page_url).strip()
            loc_obj = item.get("location") or {}
            loc_name = (loc_obj.get("name") or "").strip()
            depts = [d.get("name", "") for d in (item.get("departments") or []) if d.get("name")]
            dept = ", ".join(depts)
            desc_html = item.get("content") or ""
            # Greenhouse returns entity-escaped HTML inside JSON
            import html as html_lib
            desc_html = html_lib.unescape(desc_html)
            desc_text = html_to_text(desc_html)
            posted_at = _parse_iso_dt(item.get("first_published") or item.get("updated_at"))

            if not title or not job_id:
                continue

            postings.append(
                RawJobPosting(
                    external_job_id=job_id,
                    title=title,
                    official_apply_url=apply_url,
                    location_raw=loc_name,
                    source_name=f"Greenhouse ({board_token})",
                    source_type="official_ats",
                    department=dept,
                    description_html=desc_html,
                    description_text=desc_text,
                    posted_at=posted_at,
                    raw_metadata={"board_token": board_token},
                )
            )
        return ConnectorResult(status="success", jobs=postings, http_status=200)
