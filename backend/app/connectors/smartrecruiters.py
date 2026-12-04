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


class SmartRecruitersConnector(BaseConnector):
    name = "smartrecruiters"

    def fetch_jobs(self, company_name: str, config: Dict[str, Any], career_page_url: str) -> ConnectorResult:
        slug = (config.get("slug") or "").strip()
        if not slug:
            return ConnectorResult(status="skipped", error_message="Missing SmartRecruiters slug")

        max_items = int(config.get("max_jobs", config.get("max_items", 120)))
        countries_cfg = config.get("countries")
        if isinstance(countries_cfg, list) and len(countries_cfg) > 0:
            country_codes = [str(c).strip().lower() for c in countries_cfg if str(c).strip()]
        else:
            single = (config.get("country") or "").strip().lower()
            country_codes = [single] if single else [""]

        postings: List[RawJobPosting] = []
        seen_ids: set[str] = set()
        last_error: Optional[ConnectorResult] = None
        any_success = False

        try:
            with build_http_client(timeout=18.0) as client:
                for country in country_codes:
                    url = f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit={min(max_items, 100)}"
                    if country:
                        url += f"&country={country}"
                    resp = client.get(url)
                    if resp.status_code == 429:
                        last_error = ConnectorResult(
                            status="rate_limited",
                            error_message="SmartRecruiters rate limited",
                            http_status=429,
                        )
                        continue
                    if resp.status_code != 200:
                        last_error = ConnectorResult(
                            status="error",
                            error_message=f"SmartRecruiters HTTP {resp.status_code} for {slug}",
                            http_status=resp.status_code,
                        )
                        continue
                    any_success = True
                    data = resp.json()
                    for item in data.get("content", []):
                        job_id = str(item.get("id") or "")
                        title = (item.get("name") or "").strip()
                        if not title or not job_id or job_id in seen_ids:
                            continue
                        seen_ids.add(job_id)

                        loc = item.get("location") or {}
                        loc_parts = [p for p in [loc.get("city"), loc.get("region"), loc.get("country")] if p]
                        loc_raw = ", ".join(loc_parts)
                        if loc.get("remote"):
                            loc_raw = f"{loc_raw} (Remote)".strip()

                        dept = (item.get("department") or {}).get("label", "")
                        exp_level = (item.get("experienceLevel") or {}).get("label", "")
                        emp_type = (item.get("typeOfEmployment") or {}).get("label", "")
                        apply_url = f"https://jobs.smartrecruiters.com/{slug}/{job_id}"

                        desc_text = f"Experience Level: {exp_level}. Employment: {emp_type}. Department: {dept}.".strip()
                        postings.append(
                            RawJobPosting(
                                external_job_id=job_id,
                                title=title,
                                official_apply_url=apply_url,
                                location_raw=loc_raw,
                                source_name=f"SmartRecruiters ({slug})",
                                source_type="official_ats",
                                department=dept,
                                work_mode="remote" if loc.get("remote") else "",
                                employment_type=emp_type,
                                description_text=desc_text,
                                posted_at=_parse_iso(item.get("releasedDate")),
                                raw_metadata={"slug": slug, "experience_level": exp_level, "country": country},
                            )
                        )
        except Exception as exc:
            if not postings:
                return ConnectorResult(status="error", error_message=f"SmartRecruiters request failed: {exc}")

        if not any_success and last_error is not None:
            return last_error
        return ConnectorResult(status="success", jobs=postings, http_status=200)
