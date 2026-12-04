import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
from bs4 import BeautifulSoup
from .base import BaseConnector, ConnectorResult, RawJobPosting, build_http_client, html_to_text


def _is_allowed_by_robots(url: str) -> bool:
    try:
        parsed = urlparse(url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        rp = RobotFileParser()
        with build_http_client(timeout=6.0) as client:
            r = client.get(robots_url)
            if r.status_code != 200:
                return True
            rp.parse(r.text.splitlines())
            return rp.can_fetch("GlobalCareerRadar", url)
    except Exception:
        return True


def _parse_iso(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    except Exception:
        return None


class CareerPageJsonLdConnector(BaseConnector):
    """Respectful HTML scanner that extracts public Schema.org JobPosting JSON-LD if allowed by robots.txt."""

    name = "career_page_jsonld"

    def fetch_jobs(self, company_name: str, config: Dict[str, Any], career_page_url: str) -> ConnectorResult:
        target_url = (config.get("url") or career_page_url).strip()
        if not target_url:
            return ConnectorResult(status="skipped", error_message="Missing career page URL")

        if not _is_allowed_by_robots(target_url):
            return ConnectorResult(status="skipped", error_message="Disallowed by robots.txt")

        try:
            with build_http_client(timeout=15.0) as client:
                resp = client.get(target_url)
                if resp.status_code in (403, 429):
                    return ConnectorResult(
                        status="rate_limited",
                        error_message=f"Portal returned HTTP {resp.status_code}; manual portal monitoring recommended",
                        http_status=resp.status_code,
                    )
                if resp.status_code != 200:
                    return ConnectorResult(
                        status="error",
                        error_message=f"Portal HTTP {resp.status_code}",
                        http_status=resp.status_code,
                    )
                html = resp.text
        except Exception as exc:
            return ConnectorResult(status="error", error_message=f"Portal fetch failed: {exc}")

        soup = BeautifulSoup(html, "html.parser")
        postings: List[RawJobPosting] = []

        for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
            try:
                payload = json.loads(script.string or "{}")
            except Exception:
                continue
            items = payload if isinstance(payload, list) else [payload]
            for obj in items:
                if not isinstance(obj, dict):
                    continue
                if obj.get("@type") == "JobPosting":
                    title = (obj.get("title") or "").strip()
                    if not title:
                        continue
                    apply_url = (obj.get("url") or target_url).strip()
                    loc_obj = obj.get("jobLocation") or {}
                    loc_raw = ""
                    if isinstance(loc_obj, dict):
                        addr = loc_obj.get("address") or {}
                        if isinstance(addr, dict):
                            loc_raw = ", ".join(
                                p for p in [addr.get("addressLocality"), addr.get("addressRegion"), addr.get("addressCountry")] if p
                            )
                    desc_html = obj.get("description") or ""
                    postings.append(
                        RawJobPosting(
                            external_job_id=str(obj.get("identifier") or apply_url)[:180],
                            title=title,
                            official_apply_url=apply_url,
                            location_raw=loc_raw,
                            source_name=f"{company_name} Career Page",
                            source_type="career_page",
                            description_html=desc_html,
                            description_text=html_to_text(desc_html),
                            posted_at=_parse_iso(obj.get("datePosted")),
                            deadline_at=_parse_iso(obj.get("validThrough")),
                        )
                    )

        if not postings:
            return ConnectorResult(
                status="skipped",
                error_message="Portal uses dynamic JS/protected API without public JSON-LD; official career link preserved",
                http_status=200,
            )

        return ConnectorResult(status="success", jobs=postings, http_status=200)
