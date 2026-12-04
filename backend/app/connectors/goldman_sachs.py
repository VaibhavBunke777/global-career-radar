from typing import Any, Dict, List

from .base import BaseConnector, ConnectorResult, RawJobPosting, build_http_client

GET_ROLES_QUERY = """query GetRoles($searchQueryInput: RoleSearchQueryInput!) {
  roleSearch(searchQueryInput: $searchQueryInput) {
    totalCount
    items {
      roleId
      jobTitle
      division
      locations { city country state }
      corporateTitle
      jobFunction
      status
      externalSource { sourceId }
    }
  }
}"""


class GoldmanSachsConnector(BaseConnector):
    """Connector for Goldman Sachs Higher public GraphQL roles endpoint."""

    name = "goldman_sachs"

    def fetch_jobs(self, company_name: str, config: Dict[str, Any], career_page_url: str) -> ConnectorResult:
        search_terms = config.get("search_terms")
        if not isinstance(search_terms, list) or not search_terms:
            search_terms = ["Dubai", "Abu Dhabi", "Mumbai", "Bengaluru"]
        max_jobs = int(config.get("max_jobs", 80))
        page_size = 25

        postings: List[RawJobPosting] = []
        seen_role_ids: set[str] = set()
        endpoint = "https://api-higher.gs.com/gateway/api/v1/graphql"

        try:
            with build_http_client(timeout=18.0) as client:
                for term in search_terms:
                    term_str = str(term or "").strip()
                    if not term_str:
                        continue
                    page_number = 0
                    fetched_term = 0
                    while fetched_term < max_jobs:
                        payload = {
                            "operationName": "GetRoles",
                            "variables": {
                                "searchQueryInput": {
                                    "page": {"pageSize": page_size, "pageNumber": page_number},
                                    "sort": {"sortStrategy": "RELEVANCE", "sortOrder": "DESC"},
                                    "filters": [],
                                    "experiences": ["EARLY_CAREER", "PROFESSIONAL"],
                                    "searchTerm": term_str,
                                }
                            },
                            "query": GET_ROLES_QUERY,
                        }
                        resp = client.post(
                            endpoint,
                            json=payload,
                            headers={"Content-Type": "application/json"},
                        )
                        if resp.status_code == 429:
                            if postings:
                                break
                            return ConnectorResult(
                                status="rate_limited",
                                error_message="Goldman Sachs Higher GraphQL rate limited (429)",
                                http_status=429,
                            )
                        if resp.status_code != 200:
                            if postings:
                                break
                            return ConnectorResult(
                                status="error",
                                error_message=f"Goldman Sachs GraphQL HTTP {resp.status_code}",
                                http_status=resp.status_code,
                            )

                        role_search = (resp.json().get("data") or {}).get("roleSearch") or {}
                        items = role_search.get("items") or []
                        if not items:
                            break

                        for item in items:
                            role_id = str(item.get("roleId") or "").strip()
                            title = (item.get("jobTitle") or "").strip()
                            if not role_id or not title or role_id in seen_role_ids:
                                continue
                            seen_role_ids.add(role_id)

                            locs = item.get("locations") or []
                            loc_parts: List[str] = []
                            for loc in locs:
                                if not isinstance(loc, dict):
                                    continue
                                city = (loc.get("city") or "").strip()
                                country = (loc.get("country") or "").strip()
                                combined = ", ".join(p for p in (city, country) if p)
                                if combined and combined not in loc_parts:
                                    loc_parts.append(combined)
                            loc_raw = "; ".join(loc_parts) or term_str

                            ext_src = item.get("externalSource") or {}
                            source_id = str(ext_src.get("sourceId") or role_id.split("_")[0]).strip()
                            apply_url = f"https://higher.gs.com/roles/{source_id}" if source_id else career_page_url

                            division = (item.get("division") or "").strip()
                            job_func = (item.get("jobFunction") or "").strip()
                            corp_title = (item.get("corporateTitle") or "").strip()
                            dept = division or job_func

                            desc_lines = [
                                f"Division: {division}" if division else "",
                                f"Job Function: {job_func}" if job_func else "",
                                f"Corporate Title: {corp_title}" if corp_title else "",
                                f"Locations: {loc_raw}" if loc_raw else "",
                            ]
                            desc_text = "\n".join(line for line in desc_lines if line)

                            postings.append(
                                RawJobPosting(
                                    external_job_id=role_id,
                                    title=title,
                                    official_apply_url=apply_url,
                                    location_raw=loc_raw,
                                    source_name="Goldman Sachs Higher",
                                    source_type="official_ats",
                                    department=dept,
                                    description_text=desc_text,
                                    raw_metadata={"roleId": role_id, "corporateTitle": corp_title, "searchTerm": term_str},
                                )
                            )

                        fetched_term += len(items)
                        total_count = int(role_search.get("totalCount") or 0)
                        page_number += 1
                        if (total_count and page_number * page_size >= total_count) or len(items) < page_size:
                            break
        except Exception as exc:
            if not postings:
                return ConnectorResult(status="error", error_message=f"Goldman Sachs GraphQL request failed: {exc}")

        return ConnectorResult(status="success", jobs=postings, http_status=200)
