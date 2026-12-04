from datetime import datetime, timedelta, timezone
import re
import time
from typing import Any, Dict, List, Optional
from .base import BaseConnector, ConnectorResult, RawJobPosting, build_http_client, html_to_text


def _parse_posted_on(text: str) -> Optional[datetime]:
    if not text:
        return None
    low = text.lower().strip()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if "today" in low:
        return now
    if "yesterday" in low:
        return now - timedelta(days=1)
    m = re.search(r"(\d+)\+?\s+days?\s+ago", low)
    if m:
        return now - timedelta(days=int(m.group(1)))
    return None


class WorkdayConnector(BaseConnector):
    name = "workday"

    def fetch_jobs(self, company_name: str, config: Dict[str, Any], career_page_url: str) -> ConnectorResult:
        host = (config.get("host") or "").strip()
        tenant = (config.get("tenant") or "").strip()
        site = (config.get("site") or "").strip()
        if not host or not tenant or not site:
            return ConnectorResult(status="skipped", error_message="Missing Workday host/tenant/site")

        max_jobs = int(config.get("max_jobs", 100))
        search_india_first = bool(config.get("search_india_first", False))
        india_only_query = bool(config.get("india_only_query", False))
        cxs_url = f"https://{host}/wday/cxs/{tenant}/{site}/jobs"
        postings: List[RawJobPosting] = []
        seen_paths = set()
        detail_fetches = 0

        explicit_queries = config.get("search_queries")
        if isinstance(explicit_queries, list) and len(explicit_queries) > 0:
            search_queries = [str(q) for q in explicit_queries]
        elif india_only_query:
            search_queries = ["India"]
        elif search_india_first:
            search_queries = ["India", ""]
        else:
            search_queries = [""]

        try:
            with build_http_client(timeout=20.0) as client:
                for q_idx, search_text in enumerate(search_queries):
                    if q_idx > 0 and len(search_queries) > 1:
                        time.sleep(0.35)
                    offset = 0
                    limit = 20
                    per_query_cap = 100 if search_text == "India" else max_jobs
                    while offset < per_query_cap:
                        resp = client.post(
                            cxs_url,
                            json={"appliedFacets": {}, "limit": limit, "offset": offset, "searchText": search_text},
                            headers={"Content-Type": "application/json"},
                        )
                        if resp.status_code == 429:
                            if postings:
                                break
                            return ConnectorResult(status="rate_limited", error_message="Workday rate limited (429)", http_status=429)
                        if resp.status_code != 200:
                            if postings:
                                break
                            return ConnectorResult(
                                status="error",
                                error_message=f"Workday HTTP {resp.status_code} for {tenant}/{site}",
                                http_status=resp.status_code,
                            )
                        data = resp.json()
                        batch = data.get("jobPostings") or []
                        if not batch:
                            break

                        for item in batch:
                            title = (item.get("title") or "").strip()
                            ext_path = (item.get("externalPath") or "").strip()
                            if not title or not ext_path or ext_path in seen_paths:
                                continue
                            seen_paths.add(ext_path)

                            bullet_fields = item.get("bulletFields") or []
                            job_id = str(bullet_fields[0]) if bullet_fields else ext_path.split("/")[-1]
                            loc_raw = (item.get("locationsText") or "").strip()
                            if search_text == "India" and not loc_raw:
                                loc_raw = "India"
                            elif search_text.lower() == "dubai" and not loc_raw:
                                loc_raw = "Dubai, UAE"
                            posted_on = (item.get("postedOn") or "").strip()
                            apply_url = f"https://{host}/en-US/{site}{ext_path}"

                            desc_text = ""
                            low_title = title.lower()
                            is_promising = any(
                                k in low_title
                                for k in [
                                    "analyst", "intern", "graduate", "trainee", "associate", "quant",
                                    "trading", "product", "strategy", "consulting", "risk", "research",
                                    "fresher", "campus", "university", "junior", "data",
                                    "finance", "financial", "treasury", "banking", "markets", "business",
                                    "credit", "investment", "valuation", "wealth", "structuring", "pricing",
                                    "audit", "compliance",
                                ]
                            )
                            if is_promising and detail_fetches < 20:
                                detail_fetches += 1
                                try:
                                    det = client.get(f"https://{host}/wday/cxs/{tenant}/{site}{ext_path}")
                                    if det.status_code == 200:
                                        info = det.json().get("jobPostingInfo") or {}
                                        desc_text = html_to_text(info.get("jobDescription") or "")
                                        if info.get("externalUrl"):
                                            apply_url = info["externalUrl"]
                                except Exception:
                                    pass

                            postings.append(
                                RawJobPosting(
                                    external_job_id=job_id,
                                    title=title,
                                    official_apply_url=apply_url,
                                    location_raw=loc_raw,
                                    source_name=f"Workday ({tenant})",
                                    source_type="official_ats",
                                    description_text=desc_text,
                                    posted_at=_parse_posted_on(posted_on),
                                    raw_metadata={"tenant": tenant, "site": site, "postedOn": posted_on},
                                )
                            )

                        offset += len(batch)
                        total = data.get("total", 0)
                        if offset >= total or len(batch) < limit:
                            break
        except Exception as exc:
            if not postings:
                return ConnectorResult(status="error", error_message=f"Workday request failed: {exc}")

        return ConnectorResult(status="success", jobs=postings, http_status=200)
