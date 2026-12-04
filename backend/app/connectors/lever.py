from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from .base import BaseConnector, ConnectorResult, RawJobPosting, build_http_client, html_to_text


def _ms_to_dt(ms: Optional[int]) -> Optional[datetime]:
    if not ms:
        return None
    try:
        return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).replace(tzinfo=None)
    except Exception:
        return None


class LeverConnector(BaseConnector):
    name = "lever"

    def fetch_jobs(self, company_name: str, config: Dict[str, Any], career_page_url: str) -> ConnectorResult:
        slug = (config.get("slug") or "").strip()
        if not slug:
            return ConnectorResult(status="skipped", error_message="Missing Lever slug")

        url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
        try:
            with build_http_client(timeout=18.0) as client:
                resp = client.get(url)
                if resp.status_code == 429:
                    return ConnectorResult(status="rate_limited", error_message="Lever rate limited (429)", http_status=429)
                if resp.status_code != 200:
                    return ConnectorResult(
                        status="error",
                        error_message=f"Lever HTTP {resp.status_code} for {slug}",
                        http_status=resp.status_code,
                    )
                data = resp.json()
        except Exception as exc:
            return ConnectorResult(status="error", error_message=f"Lever request failed: {exc}")

        if not isinstance(data, list):
            return ConnectorResult(status="error", error_message="Unexpected Lever response shape")

        postings: List[RawJobPosting] = []
        for item in data:
            job_id = str(item.get("id") or "")
            title = (item.get("text") or "").strip()
            apply_url = (item.get("hostedUrl") or item.get("applyUrl") or career_page_url).strip()
            cats = item.get("categories") or {}
            loc_name = (cats.get("location") or "").strip()
            if not loc_name and isinstance(cats.get("allLocations"), list):
                loc_name = ", ".join(cats["allLocations"])
            dept = (cats.get("department") or cats.get("team") or "").strip()
            commitment = (cats.get("commitment") or "").strip()
            workplace = (item.get("workplaceType") or "").strip().lower()

            desc_html = item.get("description") or ""
            lists_html = "".join(
                f"<h4>{lst.get('text', '')}</h4>{lst.get('content', '')}"
                for lst in (item.get("lists") or [])
            )
            additional_html = item.get("additional") or ""
            full_html = f"{desc_html}\n{lists_html}\n{additional_html}".strip()
            desc_plain = item.get("descriptionPlain") or html_to_text(full_html)
            if lists_html:
                desc_plain = f"{desc_plain}\n{html_to_text(lists_html)}".strip()

            salary_raw = ""
            sal_range = item.get("salaryRange")
            if isinstance(sal_range, dict) and (sal_range.get("min") or sal_range.get("max")):
                curr = sal_range.get("currency", "USD")
                salary_raw = f"{curr} {sal_range.get('min', '')} - {sal_range.get('max', '')} ({sal_range.get('interval', '')})".strip()

            if not title or not job_id:
                continue

            postings.append(
                RawJobPosting(
                    external_job_id=job_id,
                    title=title,
                    official_apply_url=apply_url,
                    location_raw=loc_name,
                    source_name=f"Lever ({slug})",
                    source_type="official_ats",
                    department=dept,
                    work_mode=workplace if workplace in {"remote", "hybrid", "onsite"} else "",
                    employment_type=commitment,
                    description_html=full_html,
                    description_text=desc_plain,
                    posted_at=_ms_to_dt(item.get("createdAt")),
                    salary_raw=salary_raw,
                    raw_metadata={"slug": slug},
                )
            )
        return ConnectorResult(status="success", jobs=postings, http_status=200)
