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


WORLDWIDE_TOKENS = ("anywhere", "worldwide", "global", "india", "apac", "asia")


def _is_worldwide_or_india_geo(geo_str: str) -> bool:
    low = (geo_str or "").strip().lower()
    if not low or low == "remote":
        return True
    return any(tok in low for tok in WORLDWIDE_TOKENS)


class PublicFeedConnector(BaseConnector):
    """Legitimate public worldwide remote feeds (Himalayas, Jobicy, Remotive, Arbeitnow)."""

    name = "public_feed"

    def fetch_jobs(self, company_name: str, config: Dict[str, Any], career_page_url: str) -> ConnectorResult:
        feed = (config.get("feed") or "remotive").strip().lower()
        if feed == "himalayas":
            return self._fetch_himalayas(config)
        if feed == "jobicy":
            return self._fetch_jobicy(config)
        if feed == "remotive":
            return self._fetch_remotive(config)
        if feed == "arbeitnow":
            return self._fetch_arbeitnow(config)
        if feed == "devglobaljobs_uae":
            return self._fetch_devglobaljobs_uae(config)
        return ConnectorResult(status="skipped", error_message=f"Unknown public feed: {feed}")

    def _fetch_himalayas(self, config: Dict[str, Any]) -> ConnectorResult:
        max_jobs = int(config.get("limit", 120))
        postings: List[RawJobPosting] = []
        try:
            with build_http_client(timeout=18.0) as client:
                for offset in range(0, max_jobs, 50):
                    resp = client.get(f"https://himalayas.app/jobs/api?limit=50&offset={offset}")
                    if resp.status_code != 200:
                        if postings:
                            break
                        return ConnectorResult(status="error", error_message=f"Himalayas HTTP {resp.status_code}", http_status=resp.status_code)
                    batch = resp.json().get("jobs") or []
                    if not batch:
                        break
                    for item in batch:
                        restrictions = item.get("locationRestrictions") or []
                        if isinstance(restrictions, list) and len(restrictions) > 0:
                            joined = " ".join(str(x) for x in restrictions).lower()
                            if not any(tok in joined for tok in WORLDWIDE_TOKENS):
                                continue
                            loc_raw = f"Remote ({', '.join(str(x) for x in restrictions[:3])})"
                        else:
                            loc_raw = "Remote (Worldwide)"

                        title = (item.get("title") or "").strip()
                        comp = (item.get("companyName") or "").strip()
                        url_out = (item.get("applicationLink") or item.get("guid") or "").strip()
                        guid = str(item.get("guid") or url_out)
                        if not title or not url_out or not guid:
                            continue

                        sal_min = item.get("minSalary")
                        sal_max = item.get("maxSalary")
                        curr = item.get("currency") or "USD"
                        period = item.get("salaryPeriod") or "yearly"
                        salary_raw = ""
                        if sal_min or sal_max:
                            salary_raw = f"{curr} {sal_min or ''}–{sal_max or ''} ({period})".strip()

                        pub = item.get("pubDate")
                        posted_at = None
                        try:
                            if pub:
                                posted_at = datetime.fromtimestamp(float(pub), tz=timezone.utc).replace(tzinfo=None)
                        except Exception:
                            posted_at = None

                        desc_html = item.get("description") or item.get("excerpt") or ""
                        cats = item.get("parentCategories") or item.get("categories") or []
                        dept = ", ".join(str(x) for x in cats[:3]) if isinstance(cats, list) else ""
                        postings.append(
                            RawJobPosting(
                                external_job_id=f"himalayas-{guid[-140:]}",
                                title=title,
                                company_name_override=comp or None,
                                official_apply_url=url_out,
                                location_raw=loc_raw,
                                source_name="Himalayas Worldwide Remote",
                                source_type="secondary_feed",
                                department=dept,
                                work_mode="remote",
                                employment_type=(item.get("employmentType") or "full_time").strip(),
                                description_html=desc_html,
                                description_text=html_to_text(desc_html),
                                posted_at=posted_at,
                                salary_raw=salary_raw,
                            )
                        )
        except Exception as exc:
            if not postings:
                return ConnectorResult(status="error", error_message=f"Himalayas error: {exc}")
        return ConnectorResult(status="success", jobs=postings, http_status=200)

    def _fetch_jobicy(self, config: Dict[str, Any]) -> ConnectorResult:
        count = int(config.get("limit", 50))
        url = f"https://jobicy.com/api/v2/remote-jobs?count={min(count, 50)}"
        try:
            with build_http_client(timeout=18.0) as client:
                resp = client.get(url)
                if resp.status_code != 200:
                    return ConnectorResult(status="error", error_message=f"Jobicy HTTP {resp.status_code}", http_status=resp.status_code)
                data = resp.json()
        except Exception as exc:
            return ConnectorResult(status="error", error_message=f"Jobicy error: {exc}")

        postings: List[RawJobPosting] = []
        for item in data.get("jobs", []):
            geo = (item.get("jobGeo") or "").strip()
            if not _is_worldwide_or_india_geo(geo):
                continue
            title = (item.get("jobTitle") or "").strip()
            comp = (item.get("companyName") or "").strip()
            url_out = (item.get("url") or "").strip()
            job_id = str(item.get("id") or "")
            if not title or not url_out or not job_id:
                continue

            sal_min = item.get("salaryMin")
            sal_max = item.get("salaryMax")
            curr = item.get("salaryCurrency") or "USD"
            period = item.get("salaryPeriod") or "yearly"
            salary_raw = ""
            if sal_min or sal_max:
                salary_raw = f"{curr} {sal_min or ''}–{sal_max or ''} ({period})".strip()

            desc_html = item.get("jobDescription") or item.get("jobExcerpt") or ""
            ind = item.get("jobIndustry")
            dept = ", ".join(ind[:2]) if isinstance(ind, list) else str(ind or "")
            jtype = item.get("jobType")
            emp_type = ", ".join(jtype[:2]) if isinstance(jtype, list) else str(jtype or "full_time")

            postings.append(
                RawJobPosting(
                    external_job_id=f"jobicy-{job_id}",
                    title=title,
                    company_name_override=comp or None,
                    official_apply_url=url_out,
                    location_raw=f"Remote ({geo or 'Worldwide'})",
                    source_name="Jobicy Worldwide Remote",
                    source_type="secondary_feed",
                    department=dept,
                    work_mode="remote",
                    employment_type=emp_type,
                    description_html=desc_html,
                    description_text=html_to_text(desc_html),
                    posted_at=_parse_iso(item.get("pubDate")),
                    salary_raw=salary_raw,
                )
            )
        return ConnectorResult(status="success", jobs=postings, http_status=200)

    def _fetch_remotive(self, config: Dict[str, Any]) -> ConnectorResult:
        limit = int(config.get("limit", 80))
        worldwide_only = bool(config.get("worldwide_only", False))
        url = f"https://remotive.com/api/remote-jobs?limit={limit}"
        try:
            with build_http_client(timeout=18.0) as client:
                resp = client.get(url)
                if resp.status_code != 200:
                    return ConnectorResult(status="error", error_message=f"Remotive HTTP {resp.status_code}", http_status=resp.status_code)
                data = resp.json()
        except Exception as exc:
            return ConnectorResult(status="error", error_message=f"Remotive error: {exc}")

        postings: List[RawJobPosting] = []
        for item in data.get("jobs", []):
            loc_raw = (item.get("candidate_required_location") or "Worldwide").strip()
            if worldwide_only and not _is_worldwide_or_india_geo(loc_raw):
                continue
            title = (item.get("title") or "").strip()
            comp = (item.get("company_name") or "").strip()
            url_out = (item.get("url") or "").strip()
            job_id = str(item.get("id") or "")
            if not title or not url_out or not job_id:
                continue
            desc_html = item.get("description") or ""
            postings.append(
                RawJobPosting(
                    external_job_id=f"remotive-{job_id}",
                    title=title,
                    company_name_override=comp or None,
                    official_apply_url=url_out,
                    location_raw=f"Remote ({loc_raw})",
                    source_name="Remotive Public API",
                    source_type="secondary_feed",
                    department=(item.get("category") or "").strip(),
                    work_mode="remote",
                    employment_type=(item.get("job_type") or "full_time").strip(),
                    description_html=desc_html,
                    description_text=html_to_text(desc_html),
                    posted_at=_parse_iso(item.get("publication_date")),
                    salary_raw=(item.get("salary") or "").strip(),
                )
            )
        return ConnectorResult(status="success", jobs=postings, http_status=200)

    def _fetch_arbeitnow(self, config: Dict[str, Any]) -> ConnectorResult:
        url = "https://www.arbeitnow.com/api/job-board-api"
        try:
            with build_http_client(timeout=18.0) as client:
                resp = client.get(url)
                if resp.status_code != 200:
                    return ConnectorResult(status="error", error_message=f"Arbeitnow HTTP {resp.status_code}", http_status=resp.status_code)
                data = resp.json()
        except Exception as exc:
            return ConnectorResult(status="error", error_message=f"Arbeitnow error: {exc}")

        postings: List[RawJobPosting] = []
        for item in (data.get("data") or [])[:80]:
            title = (item.get("title") or "").strip()
            comp = (item.get("company_name") or "").strip()
            url_out = (item.get("url") or "").strip()
            slug = str(item.get("slug") or "")
            if not title or not url_out or not slug:
                continue
            desc_html = item.get("description") or ""
            created = item.get("created_at")
            posted_at = None
            if isinstance(created, (int, float)):
                posted_at = datetime.fromtimestamp(created, tz=timezone.utc).replace(tzinfo=None)
            postings.append(
                RawJobPosting(
                    external_job_id=f"arbeitnow-{slug[:100]}",
                    title=title,
                    company_name_override=comp or None,
                    official_apply_url=url_out,
                    location_raw=(item.get("location") or "").strip(),
                    source_name="Arbeitnow Public API",
                    source_type="secondary_feed",
                    work_mode="remote" if item.get("remote") else "",
                    description_html=desc_html,
                    description_text=html_to_text(desc_html),
                    posted_at=posted_at,
                )
            )
        return ConnectorResult(status="success", jobs=postings, http_status=200)

    def _fetch_devglobaljobs_uae(self, config: Dict[str, Any]) -> ConnectorResult:
        max_jobs = int(config.get("limit", 150))
        postings: List[RawJobPosting] = []
        offset = 0
        page_limit = 100
        try:
            with build_http_client(timeout=18.0) as client:
                while len(postings) < max_jobs:
                    resp = client.get(
                        f"https://devglobaljobs.com/api/v1/jobs?country=ae&limit={page_limit}&offset={offset}"
                    )
                    if resp.status_code == 429:
                        if postings:
                            break
                        return ConnectorResult(status="rate_limited", error_message="DevGlobalJobs rate limited (429)", http_status=429)
                    if resp.status_code != 200:
                        if postings:
                            break
                        return ConnectorResult(
                            status="error",
                            error_message=f"DevGlobalJobs HTTP {resp.status_code}",
                            http_status=resp.status_code,
                        )
                    payload = resp.json()
                    batch = payload.get("jobs") or []
                    if not batch:
                        break
                    for item in batch:
                        job_id = str(item.get("id") or "").strip()
                        title = (item.get("title") or "").strip()
                        url_out = (item.get("url") or "").strip()
                        if not job_id or not title or not url_out:
                            continue

                        org = (item.get("organization") or "").strip() or None
                        loc_raw = (item.get("location") or "Dubai, United Arab Emirates").strip()
                        cat = str(item.get("category") or "").strip()
                        skill_cat = str(item.get("skillCategory") or "").strip()
                        dept = skill_cat or cat
                        desc_html = str(item.get("descriptionExcerpt") or "")
                        salary_val = item.get("salary")
                        salary_raw = str(salary_val).strip() if salary_val else ""

                        postings.append(
                            RawJobPosting(
                                external_job_id=f"devglobaljobs-{job_id}",
                                title=title,
                                company_name_override=org,
                                official_apply_url=url_out,
                                location_raw=loc_raw,
                                source_name="DevGlobalJobs UAE Feed",
                                source_type="secondary_feed",
                                department=dept,
                                work_mode="remote" if cat.lower() == "remote" else "",
                                employment_type=str(item.get("jobType") or "full_time").strip(),
                                description_html=desc_html,
                                description_text=html_to_text(desc_html),
                                posted_at=_parse_iso(item.get("postedAt")),
                                deadline_at=_parse_iso(item.get("closingDate")),
                                salary_raw=salary_raw,
                            )
                        )
                        if len(postings) >= max_jobs:
                            break

                    meta = payload.get("meta") or {}
                    if not meta.get("hasMore") or len(batch) < page_limit:
                        break
                    offset += len(batch)
        except Exception as exc:
            if not postings:
                return ConnectorResult(status="error", error_message=f"DevGlobalJobs error: {exc}")
        return ConnectorResult(status="success", jobs=postings, http_status=200)
