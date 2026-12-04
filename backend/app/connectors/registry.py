from typing import Dict
from .base import BaseConnector
from .greenhouse import GreenhouseConnector
from .lever import LeverConnector
from .ashby import AshbyConnector
from .smartrecruiters import SmartRecruitersConnector
from .workday import WorkdayConnector
from .public_feeds import PublicFeedConnector
from .career_page_jsonld import CareerPageJsonLdConnector
from .oracle_hcm import OracleHcmConnector
from .goldman_sachs import GoldmanSachsConnector
from .workable import WorkableConnector

CONNECTORS: Dict[str, BaseConnector] = {
    "greenhouse": GreenhouseConnector(),
    "lever": LeverConnector(),
    "ashby": AshbyConnector(),
    "smartrecruiters": SmartRecruitersConnector(),
    "workday": WorkdayConnector(),
    "public_feed": PublicFeedConnector(),
    "career_page_jsonld": CareerPageJsonLdConnector(),
    "oracle_hcm": OracleHcmConnector(),
    "goldman_sachs": GoldmanSachsConnector(),
    "workable": WorkableConnector(),
}


def get_connector(ats_type: str) -> BaseConnector | None:
    return CONNECTORS.get((ats_type or "").strip().lower())
