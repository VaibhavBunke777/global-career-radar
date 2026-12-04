from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from .base import BaseConnector, ConnectorResult, RawJobPosting, build_http_client, html_to_text


def _parse_iso(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    except Exception:
        return None


class AshbyConnector(BaseConnector):
    name = "ashby"

    def fetch_jobs(self, company_name: str, config: Dict[str, Any], career_page_url: str) -> ConnectorResult:
        slug = (config.get("slug") or "").strip()
        if not slug:
            return ConnectorResult(status="skipped", error_message="Missing Ashby slug")

        url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"
        try:
            with build_http_client(timeout=18.0) as client:
                resp = client.get(url)
                if resp.status_code == 429:
                    return ConnectorResult(status="rate_limited", error_message="Ashby rate limited (429)", http_status=429)
                if resp.status_code != 200:
                    return ConnectorResult(
                        status="error",
                        error_message=f"Ashby HTTP {resp.status_code} for {slug}",
                        http_status=resp.status_code,
                    )
                data = resp.json()
        except Exception as exc:
            return ConnectorResult(status="error", error_message=f"Ashby request failed: {exc}")

        postings: List[RawJobPosting] = []
        for item in data.get("jobs", []):
            if item.get("isListed") is False:
                continue
            job_id = str(item.get("id") or "")
            title = (item.get("title") or "").strip()
            apply_url = (item.get("jobUrl") or item.get("applyUrl") or career_page_url).strip()

            loc = (item.get("location") or "").strip()
            sec_locs = item.get("secondaryLocations") or []
            if sec_locs:
                extra = [s.get("location", "") for s in sec_locs if isinstance(s, dict) and s.get("location")]
                if extra:
                    loc = f"{loc}; {', '.join(extra[:3])}".strip("; ")

            dept = (item.get("department") or item.get("team") or "").strip()
            work_mode = "remote" if item.get("isRemote") else (item.get("workplaceType") or "").lower()
            emp_type = (item.get("employmentType") or "").strip()
            desc_html = item.get("descriptionHtml") or ""
            desc_plain = item.get("descriptionPlain") or html_to_text(desc_html)

            salary_raw = ""
            comp = item.get("compensation")
            if isinstance(comp, dict):
                summary = comp.get("compensationTierSummary") or comp.get("scrapeableCompensationSalarySummary")
                if summary:
                    salary_raw = str(summary).strip()

            if not title or not job_id:
                continue

            postings.append(
                RawJobPosting(
                    external_job_id=job_id,
                    title=title,
                    official_apply_url=apply_url,
                    location_raw=loc,
                    source_name=f"Ashby ({slug})",
                    source_type="official_ats",
                    department=dept,
                    work_mode=work_mode if work_mode in {"remote", "hybrid", "onsite"} else "",
                    employment_type=emp_type,
                    description_html=desc_html,
                    description_text=desc_plain,
                    posted_at=_parse_iso(item.get("publishedAt")),
                    salary_raw=salary_raw,
                    raw_metadata={"slug": slug},
                )
            )
        return ConnectorResult(status="success", jobs=postings, http_status=200)
