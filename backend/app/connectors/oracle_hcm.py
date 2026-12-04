from datetime import datetime
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from .base import BaseConnector, ConnectorResult, RawJobPosting, build_http_client, html_to_text

PROMISING_KEYWORDS = (
    "analyst",
    "finance",
    "financial",
    "trading",
    "trader",
    "quant",
    "strategy",
    "business",
    "graduate",
    "intern",
    "treasury",
    "markets",
    "banking",
    "risk",
    "credit",
    "investment",
    "valuation",
    "dubai",
)


def _parse_oracle_date(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        return datetime.strptime(val.strip()[:10], "%Y-%m-%d")
    except Exception:
        return None


def _combine_locations(req: Dict[str, Any]) -> str:
    parts: List[str] = []
    primary = (req.get("PrimaryLocation") or "").strip()
    if primary:
        parts.append(primary)
    for sec in req.get("secondaryLocations") or []:
        if isinstance(sec, dict):
            loc_name = (sec.get("Name") or sec.get("LocationName") or sec.get("GeographyName") or "").strip()
        else:
            loc_name = str(sec or "").strip()
        if loc_name and loc_name not in parts:
            parts.append(loc_name)
    return "; ".join(parts)


class OracleHcmConnector(BaseConnector):
    """Connector for Oracle Fusion Cloud Recruiting Candidate Experience REST API."""

    name = "oracle_hcm"

    def fetch_jobs(self, company_name: str, config: Dict[str, Any], career_page_url: str) -> ConnectorResult:
        host = (config.get("host") or "").strip()
        site = (config.get("site") or "CX_1").strip()
        if not host:
            return ConnectorResult(status="skipped", error_message="Missing Oracle HCM host")

        keywords = config.get("keywords")
        if not isinstance(keywords, list) or not keywords:
            keywords = [""]

        max_jobs = int(config.get("max_jobs", 80))
        detail_limit = int(config.get("detail_limit", 16))
        page_size = 25

        postings: List[RawJobPosting] = []
        seen_ids: set[str] = set()
        detail_fetches = 0

        try:
            with build_http_client(timeout=18.0) as client:
                for kw in keywords:
                    kw_str = str(kw or "").strip()
                    offset = 0
                    fetched_for_kw = 0
                    while fetched_for_kw < max_jobs:
                        # Build finder inline without httpx params={} encoding so ';' and '=' stay intact
                        finder = f"findReqs;siteNumber={site},limit={page_size},offset={offset}"
                        if kw_str:
                            finder += f",keyword={quote(kw_str)}"
                        url = (
                            f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
                            f"?onlyData=true&expand=requisitionList.secondaryLocations&finder={finder}"
                        )
                        resp = client.get(url)
                        if resp.status_code == 429:
                            if postings:
                                break
                            return ConnectorResult(
                                status="rate_limited",
                                error_message=f"Oracle HCM rate limited (429) for {host}",
                                http_status=429,
                            )
                        if resp.status_code != 200:
                            if postings:
                                break
                            return ConnectorResult(
                                status="error",
                                error_message=f"Oracle HCM HTTP {resp.status_code} for {host}/{site}",
                                http_status=resp.status_code,
                            )

                        items = resp.json().get("items") or []
                        if not items:
                            break
                        reqs = items[0].get("requisitionList") or []
                        if not reqs:
                            break

                        for req in reqs:
                            req_id = str(req.get("Id") or "").strip()
                            title = (req.get("Title") or "").strip()
                            if not req_id or not title or req_id in seen_ids:
                                continue
                            seen_ids.add(req_id)

                            loc_raw = _combine_locations(req)
                            apply_url = f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{req_id}"
                            short_desc = html_to_text(req.get("ShortDescriptionStr") or "")
                            desc_html = ""
                            desc_text = short_desc

                            check_str = f"{title} {loc_raw}".lower()
                            is_promising = any(k in check_str for k in PROMISING_KEYWORDS)
                            if is_promising and detail_fetches < detail_limit:
                                detail_fetches += 1
                                try:
                                    durl = (
                                        f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails"
                                        f"?expand=all&onlyData=true&finder=ById;Id=%22{quote(req_id)}%22,siteNumber={site}"
                                    )
                                    dr = client.get(durl)
                                    if dr.status_code == 200:
                                        ditems = dr.json().get("items") or []
                                        if ditems:
                                            di = ditems[0]
                                            parts_html = [
                                                str(di.get("ExternalDescriptionStr") or ""),
                                                str(di.get("ExternalResponsibilitiesStr") or ""),
                                                str(di.get("ExternalQualificationsStr") or ""),
                                            ]
                                            joined_html = "\n".join(p for p in parts_html if p.strip())
                                            if joined_html:
                                                desc_html = joined_html
                                                parsed = html_to_text(joined_html)
                                                if parsed:
                                                    desc_text = parsed
                                except Exception:
                                    pass

                            dept = (req.get("Organization") or req.get("Department") or "").strip()
                            work_mode = "remote" if "remote" in loc_raw.lower() else ""
                            postings.append(
                                RawJobPosting(
                                    external_job_id=req_id,
                                    title=title,
                                    official_apply_url=apply_url,
                                    location_raw=loc_raw,
                                    source_name=f"Oracle HCM ({company_name})",
                                    source_type="official_ats",
                                    department=dept,
                                    work_mode=work_mode,
                                    description_html=desc_html,
                                    description_text=desc_text,
                                    posted_at=_parse_oracle_date(req.get("PostedDate")),
                                    raw_metadata={"host": host, "site": site, "keyword": kw_str},
                                )
                            )

                        fetched_for_kw += len(reqs)
                        offset += page_size
                        total_count = int(items[0].get("TotalJobsCount") or 0)
                        if (total_count and offset >= total_count) or len(reqs) < page_size:
                            break
        except Exception as exc:
            if not postings:
                return ConnectorResult(status="error", error_message=f"Oracle HCM request failed: {exc}")

        return ConnectorResult(status="success", jobs=postings, http_status=200)
