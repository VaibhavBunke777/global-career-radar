"""Natural-language job search query parser for Live Job Feed."""

import re
from typing import Any, Dict, List

COUNTRY_ALIASES = {
    "india": "India",
    "mumbai": "India",
    "bengaluru": "India",
    "bangalore": "India",
    "hyderabad": "India",
    "pune": "India",
    "delhi": "India",
    "gurgaon": "India",
    "singapore": "Singapore",
    "london": "United Kingdom",
    "uk": "United Kingdom",
    "united kingdom": "United Kingdom",
    "us": "United States",
    "usa": "United States",
    "new york": "United States",
    "nyc": "United States",
    "san francisco": "United States",
    "chicago": "United States",
    "dubai": "UAE",
    "uae": "UAE",
    "hong kong": "Hong Kong",
    "zurich": "Switzerland",
    "switzerland": "Switzerland",
    "germany": "Germany",
    "berlin": "Germany",
    "amsterdam": "Netherlands",
    "netherlands": "Netherlands",
    "paris": "France",
    "france": "France",
    "dublin": "Ireland",
    "ireland": "Ireland",
    "canada": "Canada",
    "toronto": "Canada",
    "australia": "Australia",
    "sydney": "Australia",
    "tokyo": "Japan",
    "japan": "Japan",
}

CITY_ALIASES = [
    "mumbai", "bengaluru", "bangalore", "hyderabad", "pune", "gurgaon", "delhi",
    "singapore", "london", "new york", "san francisco", "chicago", "dubai",
    "hong kong", "zurich", "berlin", "amsterdam", "paris", "dublin", "toronto", "sydney", "tokyo",
]

INDUSTRY_ALIASES = {
    "finance": "Finance & Investment Banking",
    "investment banking": "Finance & Investment Banking",
    "equity research": "Finance & Investment Banking",
    "quant": "Quantitative Finance & Trading",
    "quantitative": "Quantitative Finance & Trading",
    "trading": "Quantitative Finance & Trading",
    "hedge fund": "Quantitative Finance & Trading",
    "consulting": "Consulting & Strategy",
    "strategy": "Consulting & Strategy",
    "product": "Product Management & Operations",
    "apm": "Product Management & Operations",
    "fintech": "Fintech",
    "ai": "AI & Business",
    "data": "AI & Business",
    "tech": "Technology & AI",
}

STOPWORDS = {
    "show", "me", "all", "the", "jobs", "roles", "openings", "opportunities", "positions",
    "in", "at", "for", "with", "and", "or", "suitable", "graduates", "graduate", "grad",
    "batch", "eligible", "from", "to", "that", "accept", "accepting", "find", "list",
}


def parse_natural_language_query(query: str) -> Dict[str, Any]:
    raw = (query or "").strip()
    low = raw.lower()

    countries: List[str] = []
    for k, country_name in COUNTRY_ALIASES.items():
        if re.search(rf"\b{re.escape(k)}\b", low) and country_name not in countries:
            countries.append(country_name)

    cities: List[str] = []
    for c in CITY_ALIASES:
        if re.search(rf"\b{re.escape(c)}\b", low):
            cities.append("Bengaluru" if c == "bangalore" else c.title())

    industries: List[str] = []
    for k, ind in INDUSTRY_ALIASES.items():
        if re.search(rf"\b{re.escape(k)}\b", low) and ind not in industries:
            industries.append(ind)

    employment_type = None
    if any(w in low for w in ["intern", "internship", "off-cycle"]):
        employment_type = "internship"
    elif any(w in low for w in ["graduate program", "new grad", "rotational"]):
        employment_type = "graduate_program"

    work_mode = None
    if "remote" in low:
        work_mode = "remote"
    elif "hybrid" in low:
        work_mode = "hybrid"

    fresher_only = any(w in low for w in ["2027", "fresher", "entry level", "entry-level", "0-2", "graduate"])
    visa_only = any(w in low for w in ["visa", "sponsor", "sponsorship"])

    # Remaining meaningful role keywords
    tokens = re.findall(r"[a-z0-9\+\-]+", low)
    keywords = [
        t for t in tokens
        if t not in STOPWORDS
        and t not in COUNTRY_ALIASES
        and t not in {"2027", "fresher", "remote", "hybrid", "intern", "internship", "visa", "sponsorship"}
        and len(t) >= 2
    ]

    return {
        "raw_query": raw,
        "countries": countries,
        "cities": cities,
        "industries": industries,
        "employment_type": employment_type,
        "work_mode": work_mode,
        "fresher_only": fresher_only,
        "visa_sponsorship_only": visa_only,
        "keywords": keywords[:6],
    }
