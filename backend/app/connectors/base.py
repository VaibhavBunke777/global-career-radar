from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
import httpx
from bs4 import BeautifulSoup

DEFAULT_HEADERS = {
    "User-Agent": "GlobalCareerRadar/1.0 (+personal-job-discovery-monitor)",
    "Accept-Encoding": "gzip, deflate",
    "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
}


def build_http_client(timeout: float = 15.0) -> httpx.Client:
    return httpx.Client(
        timeout=httpx.Timeout(timeout),
        headers=DEFAULT_HEADERS,
        follow_redirects=True,
    )


def html_to_text(html: str) -> str:
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)


@dataclass
class RawJobPosting:
    external_job_id: str
    title: str
    official_apply_url: str
    location_raw: str
    source_name: str
    source_type: str = "official_ats"  # official_ats | career_page | secondary_feed
    company_name_override: Optional[str] = None
    department: str = ""
    work_mode: str = ""  # remote | hybrid | onsite | ""
    employment_type: str = ""
    description_html: str = ""
    description_text: str = ""
    posted_at: Optional[datetime] = None
    deadline_at: Optional[datetime] = None
    salary_raw: str = ""
    salary_min_usd: Optional[float] = None
    salary_max_usd: Optional[float] = None
    raw_metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ConnectorResult:
    status: str  # success | error | rate_limited | skipped
    jobs: List[RawJobPosting] = field(default_factory=list)
    error_message: Optional[str] = None
    http_status: Optional[int] = None


class BaseConnector:
    name: str = "base"

    def fetch_jobs(self, company_name: str, config: Dict[str, Any], career_page_url: str) -> ConnectorResult:
        raise NotImplementedError
