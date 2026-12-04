"""AI-Powered Job Extraction, TF-IDF Resume Matching, Global Eligibility & 6-Dimension Scoring Engine."""

from datetime import datetime
import json
import math
import re
from typing import Any, Dict, List, Optional, Tuple
from collections import Counter

from ..data.vaibhav_profile import DEFAULT_WEIGHTS, RESUME_TRACKS, VAIBHAV_SKILLS

INDIA_CITIES = [
    "mumbai", "bengaluru", "bangalore", "hyderabad", "pune", "gurgaon", "gurugram",
    "noida", "delhi", "new delhi", "chennai", "kolkata", "ahmedabad", "gift city", "india",
]

UAE_LOCATION_TOKENS = (
    "dubai", "uae", "u.a.e", "united arab emirates", "abu dhabi", "difc",
    "adgm", "sharjah", "dxb", "dmcc", "dubai internet city", "dubai media city",
)

COUNTRY_PATTERNS = [
    ("India", ["india", "mumbai", "bengaluru", "bangalore", "hyderabad", "pune", "gurgaon", "gurugram", "noida", "chennai", "delhi", "gift city"]),
    ("United States", ["united states", "usa", "u.s.", "new york", "san francisco", "chicago", "boston", "seattle", "austin", "california", "texas", "nyc", "menlo park", "palo alto", "stanford", "jersey city", "washington, dc", "indiana", "indianapolis", "dallas", "atlanta", "denver", "miami", "charlotte", "san jose", "san diego", "los angeles"]),
    ("United Kingdom", ["united kingdom", "uk", "london", "manchester", "edinburgh", "cambridge, uk", "oxford"]),
    ("Singapore", ["singapore"]),
    ("UAE", ["uae", "united arab emirates", "dubai", "abu dhabi"]),
    ("Hong Kong", ["hong kong"]),
    ("Switzerland", ["switzerland", "zurich", "zürich", "geneva"]),
    ("Germany", ["germany", "berlin", "munich", "frankfurt", "hamburg"]),
    ("Netherlands", ["netherlands", "amsterdam", "rotterdam"]),
    ("France", ["france", "paris"]),
    ("Ireland", ["ireland", "dublin"]),
    ("Canada", ["canada", "toronto", "vancouver", "montreal"]),
    ("Australia", ["australia", "sydney", "melbourne"]),
    ("Japan", ["japan", "tokyo"]),
]

CAREER_VERTICAL_KEYWORDS = {
    "Finance & Investment Banking": [
        "investment banking", "corporate finance", "m&a", "equity research", "capital markets",
        "financial analyst", "valuation", "credit", "treasury", "wealth", "asset management",
        "private equity", "venture capital", "portfolio", "fixed income", "investment analyst",
        "risk", "financial advisory", "fp&a", "cfa",
    ],
    "Quantitative Finance & Trading": [
        "quant", "quantitative", "trading", "trader", "market making", "statistical arbitrage",
        "alpha", "systematic", "derivatives", "hedge fund", "algorithmic", "c++", "low latency",
        "researcher", "pricing", "stochastic", "execution",
    ],
    "Consulting & Strategy": [
        "consulting", "consultant", "strategy", "business operations", "bizops", "chief of staff",
        "founder's office", "founders office", "corporate strategy", "management trainee",
        "strategic initiatives", "commercial strategy", "advisory",
    ],
    "Product Management & Operations": [
        "product manager", "product management", "apm", "associate product", "product analyst",
        "product operations", "product associate", "growth", "user research", "roadmap",
    ],
    "Fintech": [
        "fintech", "payments", "lending", "banking", "crypto", "clearing", "settlement",
        "fraud", "compliance", "billing", "checkout", "card", "underwriting",
    ],
    "AI & Business": [
        "ai", "machine learning", "data scientist", "data science", "data analyst", "analytics",
        "business intelligence", "bi analyst", "llm", "applied ai", "ai strategy", "ai product",
    ],
}

SENIOR_TITLE_EXCLUDES = [
    "director", "vp", "vice president", "managing director", "head of", "chief ",
    "principal", "staff ", "distinguished", "fellow", "senior ", "sr.", "sr ",
    "lead ", "manager", "architect", "partner",
]

# Titles explicitly NOT rejected even though prompt warns they may sound mid-level
AMBIGUOUS_TITLES = ["associate", "consultant", "specialist", "executive"]

FRESHER_TITLE_BOOSTERS = [
    "graduate", "new grad", "university grad", "campus", "fresher", "trainee",
    "intern", "internship", "off-cycle", "junior", "entry level", "entry-level",
    "analyst", "rotational", "early career", "2027",
]

NO_SPONSORSHIP_PATTERNS = [
    r"no visa sponsorship",
    r"cannot sponsor",
    r"will not sponsor",
    r"unable to sponsor",
    r"not eligible for visa sponsorship",
    r"without sponsorship",
    r"must be authorized to work in the (?:united states|us|uk|singapore|canada|eu)",
    r"authorized to work in .{0,30} without (?:the need for )?(?:visa )?sponsorship",
    r"sponsorship is not available",
    r"us citizen(?:ship)? (?:is )?required",
    r"security clearance",
    r"permanent resident",
    r"green card",
]

SPONSORSHIP_YES_PATTERNS = [
    r"visa sponsorship (?:is )?available",
    r"we (?:provide|offer|support) visa sponsorship",
    r"sponsorship (?:provided|offered|supported)",
    r"relocation (?:and visa )?(?:assistance|support|package)",
    r"open to international",
    r"global mobility",
]

SKILL_ALIASES = {s.lower(): s for s in VAIBHAV_SKILLS}


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9\+\#]{2,}", (text or "").lower())


def _tfidf_cosine(doc_a: str, doc_b: str) -> float:
    tok_a = _tokenize(doc_a)
    tok_b = _tokenize(doc_b)
    if not tok_a or not tok_b:
        return 0.0
    tf_a = Counter(tok_a)
    tf_b = Counter(tok_b)
    vocab = set(tf_a.keys()) | set(tf_b.keys())
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for term in vocab:
        # Sublinear TF weighting with slight boost for domain terms
        wa = (1.0 + math.log(tf_a[term])) if tf_a[term] > 0 else 0.0
        wb = (1.0 + math.log(tf_b[term])) if tf_b[term] > 0 else 0.0
        dot += wa * wb
        norm_a += wa * wa
        norm_b += wb * wb
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (math.sqrt(norm_a) * math.sqrt(norm_b))


def parse_location_intelligence(location_raw: str, desc_text: str, company_hq: str = "") -> Dict[str, Any]:
    loc_low = (location_raw or "").lower()
    combined = f"{location_raw} {desc_text[:1500]}".lower()

    first_seg = re.split(r"[;,]", loc_low)[0].strip() if loc_low else ""
    first_seg_is_uae = bool(first_seg) and (
        any(re.search(rf"\b{re.escape(kw)}\b", first_seg) for kw in UAE_LOCATION_TOKENS)
        or bool(re.search(r"\bae\s*-", first_seg))
    )

    country = "Unknown"
    if first_seg_is_uae:
        country = "UAE"
    else:
        for c_name, keywords in COUNTRY_PATTERNS:
            if any(re.search(rf"\b{re.escape(kw)}\b", loc_low) for kw in keywords):
                country = c_name
                break

    if country == "Unknown":
        for c_name, keywords in COUNTRY_PATTERNS:
            if any(re.search(rf"\b{re.escape(kw)}\b", combined[:600]) for kw in keywords):
                country = c_name
                break

    if country == "Unknown" and ("remote" in loc_low or "anywhere" in loc_low or "global" in loc_low):
        country = "Global / Remote"

    city = ""
    if location_raw:
        first_part = location_raw.split(";")[0].split(",")[0].strip()
        if first_part and first_part.lower() not in {"remote", "hybrid", "onsite"}:
            city = first_part[:110]

    is_india = country == "India" or (
        "indiana" not in loc_low
        and any(re.search(rf"\b{re.escape(c)}\b", loc_low) for c in INDIA_CITIES)
    )
    is_dubai_uae = (
        country == "UAE"
        or any(re.search(rf"\b{re.escape(kw)}\b", loc_low) for kw in UAE_LOCATION_TOKENS)
        or bool(re.search(r"\bae\s*-", loc_low))
    )
    is_international = (not is_india) and country not in {"Unknown"}

    work_mode = "onsite"
    if "remote" in loc_low or "work from home" in combined[:800] or "distributed" in loc_low:
        work_mode = "remote"
    elif "hybrid" in loc_low or "hybrid" in combined[:800]:
        work_mode = "hybrid"

    remote_from_india = False
    restricted_local_remote = any(
        p in combined[:1200]
        for p in [
            "us only", "u.s. only", "united states only", "usa only", "north america only",
            "americas only", "canada only", "uk only", "europe only", "eu only",
            "eea only", "latam only", "australia only", "must be located in the united states",
            "must reside in the us", "must live in the u.s.", "based in the united states",
            "eligible to work in the united states", "remote - us", "remote (us)", "remote, us",
        ]
    )
    if work_mode == "remote" and not restricted_local_remote:
        if is_india or any(
            p in combined[:1200]
            for p in [
                "remote - india", "remote (india)", "anywhere in the world", "worldwide",
                "global remote", "apac", "asia", "work from anywhere", "anywhere",
                "distributed", "home based", "global / remote", "remote - global",
                "emea / apac", "international remote",
            ]
        ) or country in {"Global / Remote", "Unknown"}:
            remote_from_india = True

    return {
        "country": country,
        "city": city,
        "is_india": is_india,
        "is_dubai_uae": is_dubai_uae,
        "is_international": is_international,
        "work_mode": work_mode,
        "remote_from_india": remote_from_india,
    }


def extract_experience(title: str, desc_text: str) -> Tuple[Optional[float], Optional[float], str]:
    text = f"{title}\n{desc_text}".lower()
    # Look for explicit ranges like "0-2 years", "1 to 3 years", "2+ years of experience"
    ranges = re.findall(r"(\d+)\s*(?:-|–|to)\s*(\d+)\s*\+?\s*years?(?:\s+of)?(?:\s+\w+){0,3}\s*(?:experience|exp)?", text)
    mins = []
    maxs = []
    for a, b in ranges:
        ia, ib = int(a), int(b)
        if 0 <= ia <= ib <= 20:
            mins.append(float(ia))
            maxs.append(float(ib))

    plus_matches = re.findall(r"(?:minimum|at least|requires?)?\s*(\d+)\s*\+\s*years?(?:\s+of)?(?:\s+\w+){0,3}\s*(?:experience|exp)", text)
    for p in plus_matches:
        ip = int(p)
        if 0 <= ip <= 20:
            mins.append(float(ip))
            maxs.append(float(max(ip + 2, ip)))

    exact_matches = re.findall(r"(?:minimum|at least)\s+(\d+)\s+years?\s+(?:of\s+)?experience", text)
    for e in exact_matches:
        ie = int(e)
        if 0 <= ie <= 20:
            mins.append(float(ie))

    if mins:
        exp_min = min(mins)
        exp_max = max(maxs) if maxs else exp_min
        if exp_min == exp_max:
            exp_text = f"{int(exp_min)}+ years"
        else:
            exp_text = f"{int(exp_min)}–{int(exp_max)} years"
        return exp_min, exp_max, exp_text

    if any(k in text for k in ["no prior experience", "0 years", "fresh graduate", "fresher", "new graduate", "currently enrolled", "pursuing a bachelor"]):
        return 0.0, 1.0, "0–1 years (Fresher / Student)"

    return None, None, "Not specified"


def extract_graduation_eligibility(title: str, desc_text: str) -> str:
    combined = f"{title} {desc_text}".lower()
    years_mentioned = set(re.findall(r"\b(2024|2025|2026|2027|2028)\b", combined))
    if "2027" in years_mentioned:
        return "2027 Batch Explicitly Eligible"
    if years_mentioned & {"2024", "2025"} and "2027" not in years_mentioned:
        return f"Mentions {', '.join(sorted(years_mentioned))} — verify 2027 eligibility"
    if any(k in combined for k in ["final year", "final-year", "graduating", "university graduate", "new grad", "penultimate", "bachelor", "undergraduate"]):
        return "Graduating Students Eligible — verify 2027 intake"
    return "Requires verification"


def extract_salary(salary_raw_hint: str, desc_text: str) -> str:
    if salary_raw_hint and salary_raw_hint.strip():
        return salary_raw_hint.strip()[:150]
    m = re.search(r"(\$|₹|£|€|SGD|AED)\s?\d[\d,]*(?:\.\d+)?\s?(?:k|K|M|LPA|lpa)?(?:\s*(?:-|–|to)\s*(?:\$|₹|£|€|SGD|AED)?\s?\d[\d,]*(?:\.\d+)?\s?(?:k|K|M|LPA|lpa)?)?", desc_text or "")
    if m:
        return m.group(0).strip()[:120]
    return "Not disclosed"


def extract_skills(title: str, desc_text: str, custom_skills: List[str]) -> Tuple[List[str], List[str], List[str]]:
    combined_low = f"{title}\n{desc_text}".lower()
    all_known = list(dict.fromkeys(VAIBHAV_SKILLS + (custom_skills or [])))
    user_set = {s.lower() for s in all_known}

    # Also detect standard market skills even if Vaibhav doesn't list them, so gap analysis is honest
    market_skills = list(dict.fromkeys(all_known + [
        "Java", "Golang", "Rust", "Scala", "Kubernetes", "AWS", "GCP", "Azure",
        "Spark", "Snowflake", "Looker", "dbt", "Terraform", "Swift", "Kotlin",
        "Ruby", "PHP", "C#", ".NET", "CFA", "CA", "FRM", "MBA", "Series 7",
        "Bloomberg Terminal", "Excel", "PowerPoint", "SQL", "Python", "C++",
    ]))

    required: List[str] = []
    matched: List[str] = []
    missing: List[str] = []
    for sk in market_skills:
        sk_low = sk.lower()
        # Careful word boundary for short terms like R, C++, AI
        if sk_low in {"c++", "c++20", "c#"}:
            found = sk_low in combined_low
        else:
            found = bool(re.search(rf"\b{re.escape(sk_low)}\b", combined_low))
        if found:
            required.append(sk)
            if sk_low in user_set or (sk_low == "excel" and "excel vba" in user_set) or (sk_low == "cfa" and "cfa level i" in user_set):
                matched.append(sk)
            else:
                missing.append(sk)

    return required[:18], matched[:15], missing[:10]


def detect_emiratisation_only(title: str, desc_text: str) -> bool:
    title_low = (title or "").lower()
    desc_low = (desc_text or "").lower()

    if any(
        re.search(pat, title_low)
        for pat in (
            r"\bemirat(?:i|is|isation|ization|ised|ized)\b",
            r"\buae nationals?\b",
            r"\bnafis\b",
        )
    ):
        return True

    if re.search(r"\bhema\b", title_low) and any(
        re.search(pat, desc_low) for pat in (r"\bemirat(?:i|isation|ization)\b", r"\buae nationals?\b")
    ):
        return True

    return any(
        re.search(pat, desc_low)
        for pat in (
            r"\buae nationals?\s+only\b",
            r"\bonly\s+(?:for\s+)?uae nationals?\b",
            r"\bemirat(?:isation|ization|ised|ized)\s+(?:role|position|program|programme|initiative|requirement)\b",
            r"\bfamily book\b",
            r"\bkhulasat al qaid\b",
            r"\bopen\s+(?:exclusively|only)\s+to\s+emirati",
            r"\bmust\s+(?:be\s+a\s+)?(?:uae|emirati)\s+national\b",
        )
    )


def assess_work_authorization(
    loc_info: Dict[str, Any],
    desc_text: str,
    title: str = "",
) -> Tuple[str, str, str, str, str, str]:
    """Return (work_auth_text, citizenship, visa_sponsorship, relocation, eligibility_status, eligibility_reason)."""
    text_low = (desc_text or "").lower()
    is_india = loc_info["is_india"]
    is_dubai_uae = bool(loc_info.get("is_dubai_uae"))
    country = loc_info["country"]
    remote_from_india = loc_info["remote_from_india"]

    no_sponsor = any(re.search(p, text_low) for p in NO_SPONSORSHIP_PATTERNS)
    yes_sponsor = any(re.search(p, text_low) for p in SPONSORSHIP_YES_PATTERNS)
    relocation = "yes" if ("relocation" in text_low and "no relocation" not in text_low) else "unknown"

    citizenship = "Not specified"
    if "us citizen" in text_low or "u.s. citizen" in text_low or "citizenship required" in text_low:
        citizenship = "Local citizenship / clearance required"
    elif "singapore citizen" in text_low or "singapore pr" in text_low:
        citizenship = "Preference for Singapore citizens/PR noted"

    if is_dubai_uae and detect_emiratisation_only(title, desc_text):
        return (
            "UAE Nationals Only (Emiratisation) — ineligible for non-Emirati applicants",
            "UAE Nationals Only (Emiratisation)",
            "no",
            "no",
            "likely_ineligible",
            "Role is restricted to UAE Nationals under UAE Emiratisation policy.",
        )

    if is_india:
        return (
            "India-based role — eligible for Indian citizens/residents",
            "Open to Indian residents",
            "not_required",
            relocation,
            "confirmed_eligible",
            "Role is located in India.",
        )

    if remote_from_india:
        return (
            "Remote role accessible from India",
            "Global / India remote",
            "not_required",
            "no",
            "confirmed_eligible",
            "Remote position open to international / India-based applicants.",
        )

    if no_sponsor:
        return (
            f"Requires existing work authorization in {country}; sponsorship unavailable",
            citizenship if citizenship != "Not specified" else f"{country} work authorization required",
            "no",
            "no",
            "likely_ineligible",
            f"Posting states local work authorization in {country} is required without visa sponsorship.",
        )

    if is_dubai_uae:
        if yes_sponsor:
            return (
                "Dubai / UAE role — employer visa sponsorship & relocation indicated",
                "International applicants eligible (UAE Employment Visa)",
                "yes",
                relocation if relocation != "unknown" else "yes",
                "potentially_eligible",
                "Dubai / UAE role with visa sponsorship/relocation signals.",
            )
        return (
            "Dubai / UAE role — UAE firms routinely sponsor Indian graduates (verify visa package)",
            "Open to international hires (verify UAE visa sponsorship)",
            "unknown",
            relocation,
            "potentially_eligible",
            "Dubai / UAE role — UAE financial firms commonly sponsor Indian graduates; verify role-level visa & 2027 eligibility.",
        )

    if yes_sponsor:
        return (
            f"Visa sponsorship / global mobility indicated for {country}",
            "International applicants eligible",
            "yes",
            relocation if relocation != "unknown" else "yes",
            "potentially_eligible",
            f"International role in {country} indicating sponsorship/relocation support — verify 2027 intake rules.",
        )

    return (
        "Unknown — work authorization not disclosed in posting",
        citizenship,
        "unknown",
        relocation,
        "potentially_eligible",
        f"Located in {country}; visa sponsorship for Indian graduates is not stated and requires verification.",
    )


def assess_foreign_remote_ai(
    *,
    title: str,
    department: str,
    desc_text: str,
    loc_info: Dict[str, Any],
    emp_type: str,
    company_policy: str,
    visa_sp: str,
) -> Dict[str, Any]:
    """Classify and score remote foreign opportunities suited for AI-assisted high-income execution."""
    text_low = f"{title} {department} {desc_text[:2200]}".lower()

    category_rules = [
        (
            "AI Training & Evaluation",
            ["rlhf", "llm", "ai trainer", "model evaluation", "annotation", "red team", "prompt", "labeling", "rubric", "expert reviewer", "benchmark", "reasoning", "training data"],
            "Use structured LLM rubric evaluation, chain-of-thought verification & domain reasoning checks.",
        ),
        (
            "Data, Quant & Analytics",
            ["data", "analytics", "sql", "bi ", "tableau", "python", "quant", "modeling", "forecast", "metrics", "etl", "ml ", "machine learning"],
            "Accelerate SQL/Python pipelines, EDA, statistical modeling & automated dashboards using AI coding tools.",
        ),
        (
            "Research, Finance & Strategy",
            ["research", "finance", "financial", "analyst", "strategy", "consulting", "valuation", "market", "equity", "investment", "due diligence", "macro", "writer", "technical writer"],
            "Use AI synthesis for rapid market sizing, competitor teardowns, financial memo drafting & model checks.",
        ),
        (
            "AI-Assisted Dev & Automation",
            ["software", "engineer", "developer", "full stack", "fullstack", "backend", "frontend", "typescript", "react", "automation", "workflow", "api", "nocode", "low-code", "zapier"],
            "Ship production code, API integrations & workflow automations 3–5x faster with AI pair programming.",
        ),
        (
            "Product, Growth & Ops",
            ["product", "growth", "operations", "ops", "marketing", "seo", "customer success", "solutions", "community", "project manager"],
            "Leverage AI for PRDs, funnel analytics, lifecycle copy, automation playbooks & rapid prototyping.",
        ),
        (
            "Content, Design & Media AI",
            ["content", "video", "design", "ui", "ux", "figma", "copywriter", "media", "creative", "social"],
            "Produce high-output visual, UI & media deliverables combining Figma + generative AI workflows.",
        ),
    ]

    best_cat = "Product, Growth & Ops"
    best_hits = 0
    best_playbook = "Combine Python/SQL scripting and LLM productivity workflows to deliver global remote output."
    for cat_name, kws, playbook in category_rules:
        hits = sum(1 for kw in kws if kw in text_low)
        if hits > best_hits:
            best_hits = hits
            best_cat = cat_name
            best_playbook = playbook

    # Score AI-execution leverage (0-100)
    score = 52
    score += min(28, best_hits * 7)
    if loc_info["work_mode"] == "remote":
        score += 10
    if any(k in text_low for k in ["contract", "freelance", "hourly", "part-time", "intern", "async", "asynchronous", "usd", "$"]):
        score += 6
    if any(k in text_low for k in ["ai", "llm", "automation", "python", "data", "analytics", "research"]):
        score += 6
    # Physical/in-person tasks cannot be done remotely with AI
    if any(k in text_low for k in ["warehouse", "forklift", "on-site only", "in-person", "receptionist", "driver", "physical presence"]):
        score = min(score, 25)

    ai_score = max(0, min(100, score))

    is_remote_accessible = (
        loc_info["work_mode"] == "remote"
        and (loc_info["remote_from_india"] or loc_info["is_india"])
        and visa_sp != "no"
    )
    is_foreign = company_policy != "indian_firm"
    is_foreign_remote_ai = bool(is_remote_accessible and is_foreign and ai_score >= 60)

    return {
        "is_foreign_remote_ai": is_foreign_remote_ai,
        "ai_leverage_score": ai_score,
        "ai_income_category": best_cat,
        "ai_workflow_playbook": best_playbook,
    }


DUBAI_FINANCE_CATEGORIES: List[Tuple[str, List[str]]] = [
    (
        "Trading, Quant & Markets",
        [
            "trading", "trader", "quant", "quantitative", "market making", "derivatives",
            "commodities", "commodity", "energy trading", "structuring", "sales & trading",
            "sales, trading", "execution", "global markets", "markets sales", "markets operations",
            "liquidity", "alpha", "stochastic", "pricing", "brokerage", "forex", "fx ",
            "cfd", "crypto markets", "market analyst", "front office",
        ],
    ),
    (
        "Finance, Banking & Valuation",
        [
            "financial analyst", "finance", "investment banking", "m&a", "valuation",
            "private equity", "venture capital", "asset management", "wealth management",
            "equity research", "corporate finance", "fp&a", "treasury", "capital markets",
            "fixed income", "portfolio", "credit officer", "loan portfolio", "corporate banking",
            "banking", "banker", "fund", "accountant", "accounting", "audit", "tax",
            "investor relations", "underwriting", "cfa", "trade finance",
        ],
    ),
    (
        "Business & Strategy Analyst",
        [
            "business analyst", "strategy analyst", "commercial analyst", "market analyst",
            "bizops", "business operations", "management consulting", "consultant",
            "corporate strategy", "group strategy", "operations analyst", "client service",
            "client services", "advisory", "deals", "transformation", "chief of staff",
            "commercial graduate", "business insights", "insights analyst", "graduate scheme",
            "graduate programme", "graduate program", "program analyst", "service analyst",
        ],
    ),
    (
        "Data, Risk & Compliance",
        [
            "data analyst", "data scientist", "bi analyst", "business intelligence",
            "analytics", "risk analyst", "risk officer", "credit risk", "market risk",
            "operational risk", "risk management", "compliance", "aml", "kyc", "cdd",
            "due diligence", "financial crime", "mlro", "fraud", "regulatory",
            "assurance analyst",
        ],
    ),
    (
        "Fintech & Product",
        [
            "fintech", "payments", "product analyst", "product manager", "apm",
            "digital banking", "cards", "clearing", "settlement", "billing",
            "lending", "wallet operations", "blockchain", "digital assets", "crypto",
        ],
    ),
]

DUBAI_EXPLICIT_ALLOW_TITLE_TOKENS = (
    "finance", "financial", "trading", "trader", "quant", "analyst", "investment",
    "treasury", "risk", "valuation", "m&a", "wealth", "banking", "banker",
)

DUBAI_HARD_EXCLUDE_TITLE_TOKENS = (
    "animator", "barista", "chef", "driver", "receptionist", "nurse", "fire & safety",
    "events intern", "real estate agent", "customer care", "teller", "talent acquisition",
    "recruiter", "people partner", "brand marketing", "social media", "graphic designer",
    "copywriter", "legal counsel", "attorney", "facilities", "security guard",
    "account manager", "sales executive", "business development representative",
    "communications manager", "administrative assistant",
)

DUBAI_POSITIVE_TITLE_DEPT_TOKENS = (
    "analyst", "finance", "financial", "trading", "trader", "quant", "quantitative",
    "bank", "banking", "banker", "treasury", "investment", "wealth", "asset management",
    "equity", "credit", "risk", "valuation", "m&a", "strategy", "consulting",
    "consultant", "business", "commercial", "fintech", "payments", "markets",
    "compliance", "aml", "kyc", "cdd", "mlro", "audit", "tax", "accountant",
    "accounting", "data", "analytics", "bi ", "product", "graduate", "structuring",
    "pricing", "operations", "advisory", "deals", "brokerage", "underwriting",
)


def assess_dubai_finance(
    *,
    title: str,
    department: str,
    company_industry: str,
    desc_text: str,
    loc_info: Dict[str, Any],
    is_emiratisation_only: bool,
) -> Dict[str, Any]:
    if not loc_info.get("is_dubai_uae"):
        return {"is_dubai_finance": False, "dubai_role_category": ""}

    title_low = (title or "").lower()
    dept_low = (department or "").lower()
    title_dept = f"{title_low} {dept_low}"
    desc_low = (desc_text or "")[:1800].lower()

    has_explicit_allow = any(tok in title_low for tok in DUBAI_EXPLICIT_ALLOW_TITLE_TOKENS)
    if not has_explicit_allow and any(tok in title_low for tok in DUBAI_HARD_EXCLUDE_TITLE_TOKENS):
        return {"is_dubai_finance": False, "dubai_role_category": ""}

    best_cat = ""
    best_score = 0
    for cat_name, kws in DUBAI_FINANCE_CATEGORIES:
        td_hits = sum(1 for kw in kws if kw in title_dept)
        desc_hits = sum(1 for kw in kws if kw in desc_low)
        cat_score = td_hits * 3 + desc_hits
        if cat_score > best_score:
            best_score = cat_score
            best_cat = cat_name

    has_title_dept_signal = any(tok in title_dept for tok in DUBAI_POSITIVE_TITLE_DEPT_TOKENS)
    is_target_industry = company_industry in {
        "Finance & Investment Banking",
        "Quantitative Finance & Trading",
        "Fintech",
        "Consulting & Strategy",
    }

    if not has_title_dept_signal and not (is_target_industry and best_score >= 2):
        return {"is_dubai_finance": False, "dubai_role_category": ""}

    if best_score == 0:
        best_cat = "Business & Strategy Analyst"

    return {
        "is_dubai_finance": True,
        "dubai_role_category": best_cat,
    }


def score_and_analyze_job(
    *,
    title: str,
    company_name: str,
    company_industry: str,
    company_prestige: int,
    department: str,
    location_raw: str,
    employment_type_raw: str,
    desc_text: str,
    salary_raw_hint: str,
    profile: Dict[str, Any],
    company_policy: str = "india_office",
) -> Dict[str, Any]:
    weights = profile.get("weights") or DEFAULT_WEIGHTS
    max_exp = int(profile.get("max_experience_years", 2))
    stretch_exp = int(profile.get("allow_stretch_years", 3))
    intl_enabled = bool(profile.get("international_enabled", True))
    custom_skills = profile.get("skills") or VAIBHAV_SKILLS
    uploaded_resume_text = profile.get("uploaded_resume_text") or ""

    title_low = (title or "").lower()
    combined_low = f"{title} {department} {company_industry} {desc_text}".lower()

    # 1. Employment type classification
    emp_type = "full_time"
    if any(k in title_low or k in (employment_type_raw or "").lower() for k in ["intern", "internship", "summer analyst", "off-cycle", "co-op"]):
        emp_type = "internship"
    elif any(k in title_low for k in ["graduate program", "rotational", "new grad", "university grad", "graduate trainee", "management trainee", "campus"]):
        emp_type = "graduate_program"

    # 2. Location & Work Authorization
    loc_info = parse_location_intelligence(location_raw, desc_text)
    is_emiratisation_only = bool(loc_info.get("is_dubai_uae")) and detect_emiratisation_only(title, desc_text)
    work_auth_text, citizenship, visa_sp, reloc, elig_status, elig_reason = assess_work_authorization(
        loc_info, desc_text, title=title
    )

    # 3. Experience & Seniority
    exp_min, exp_max, exp_text = extract_experience(title, desc_text)
    grad_elig = extract_graduation_eligibility(title, desc_text)
    salary_raw = extract_salary(salary_raw_hint, desc_text)

    # 4. Skills & Best Resume Track Matching
    req_skills, matched_skills, missing_skills = extract_skills(title, desc_text, custom_skills)
    jd_corpus = f"{title} {department} {desc_text[:3000]}"
    active_tracks = profile.get("resume_tracks") or RESUME_TRACKS
    track_scores: Dict[str, float] = {}
    for track_name, track_text in active_tracks.items():
        if track_text:
            track_scores[track_name] = _tfidf_cosine(jd_corpus, track_text)
    if uploaded_resume_text:
        track_scores["Uploaded Custom Resume"] = _tfidf_cosine(jd_corpus, uploaded_resume_text)
    best_track = max(track_scores, key=track_scores.get) if track_scores else "Finance"
    best_sim = track_scores.get(best_track, 0.0)

    # 5. Dimension 1: Career-Interest Alignment (0.0 - 1.0)
    vertical_hits: Dict[str, int] = {}
    for vert, kws in CAREER_VERTICAL_KEYWORDS.items():
        hits = sum(1 for kw in kws if re.search(rf"\b{re.escape(kw)}\b", f"{title_low} {department.lower()} {desc_text[:1200].lower()}"))
        if hits:
            vertical_hits[vert] = hits

    best_vert_hits = max(vertical_hits.values()) if vertical_hits else 0
    matched_vertical = max(vertical_hits, key=vertical_hits.get) if vertical_hits else company_industry

    # Also check target role keywords directly in title
    target_role_hit = any(
        k in title_low
        for k in [
            "analyst", "quant", "trader", "trading", "product", "apm", "strategy",
            "consulting", "consultant", "investment", "finance", "risk", "research",
            "data", "associate", "trainee", "graduate", "intern", "operations",
            "founder", "chief of staff", "fintech", "business", "software", "ml", "ai",
        ]
    )
    if best_vert_hits >= 4 or (target_role_hit and best_vert_hits >= 2):
        dim_interest = 0.96
    elif target_role_hit or best_vert_hits >= 2:
        dim_interest = 0.80
    elif best_vert_hits == 1:
        dim_interest = 0.60
    else:
        # Unrelated roles (e.g. Facilities, Nurse, Janitor, Counsel, HR Payroll, Senior Plumbing)
        dim_interest = 0.18

    # Penalize purely non-target specialized fields
    if any(k in title_low for k in ["recruiter", "talent acquisition", "counsel", "attorney", "nurse", "chef", "driver", "electrician", "payroll", "receptionist", "security guard"]):
        dim_interest = 0.10

    # 6. Dimension 2: Fresher / Experience Eligibility (0.0 - 1.0)
    # IMPORTANT: Never reject just for Associate / Consultant / Specialist / Executive in title!
    has_senior_title = any(tok in title_low for tok in SENIOR_TITLE_EXCLUDES)
    has_fresher_booster = any(tok in title_low for tok in FRESHER_TITLE_BOOSTERS)
    has_ambiguous_title = any(tok in title_low for tok in AMBIGUOUS_TITLES)

    disqualifiers: List[str] = []
    why_matches: List[str] = []

    if exp_min is not None:
        if exp_min <= max_exp and not has_senior_title:
            dim_exp = 1.0 if exp_min <= 1 else 0.88
            why_matches.append(f"Requires {exp_text}, compatible with fresh graduates (0–{max_exp} yrs).")
        elif exp_min <= stretch_exp and not has_senior_title:
            dim_exp = 0.68
            disqualifiers.append(f"Prefers {exp_text} (slightly above fresher 0–2 yr baseline).")
        else:
            dim_exp = 0.10 if exp_min >= 5 else 0.28
            disqualifiers.append(f"Requires {exp_text}, exceeding fresher / 2027 graduate range.")
    else:
        if has_senior_title:
            dim_exp = 0.12
            disqualifiers.append("Senior/managerial title indicating substantial prior experience.")
        elif has_fresher_booster:
            dim_exp = 0.95
            why_matches.append("Explicitly geared toward fresh graduates / analysts / early-career candidates.")
        elif has_ambiguous_title:
            dim_exp = 0.76
            why_matches.append("Title is Associate/Consultant/Specialist without senior barriers; verify experience level.")
        else:
            dim_exp = 0.62

    # Downgrade overall eligibility if experience or seniority clearly disqualifies
    if (exp_min is not None and exp_min >= 4) or (has_senior_title and not has_fresher_booster):
        elig_status = "likely_ineligible"
        elig_reason = disqualifiers[0] if disqualifiers else "Role targets experienced/senior hires."
    elif grad_elig.startswith("Mentions 2024") or grad_elig.startswith("Mentions 2025"):
        if "2027" not in combined_low:
            disqualifiers.append(grad_elig)
            if elig_status == "confirmed_eligible":
                elig_status = "potentially_eligible"
                elig_reason = grad_elig

    # 7. Dimension 3: Academic Qualification Compatibility (0.0 - 1.0)
    if any(k in combined_low for k in ["phd required", "doctorate required", "mba required", "ca/cpa mandatory", "master's degree required"]):
        if "bachelor" not in combined_low and "undergraduate" not in combined_low:
            dim_acad = 0.35
            disqualifiers.append("Posting indicates advanced degree (MBA/PhD/Master's) preference.")
        else:
            dim_acad = 0.85
            why_matches.append("Accepts Bachelor's/undergraduate quantitative or analytical backgrounds.")
    elif any(k in combined_low for k in ["bachelor", "b.tech", "undergraduate", "engineering", "quantitative", "economics", "finance", "mathematics", "computer science", "2027"]):
        dim_acad = 0.95
        why_matches.append("Aligns with IIT Bombay B.Tech + AI & Data Science Minor + CFA L1 profile.")
    else:
        dim_acad = 0.78

    if "2027" in grad_elig and "Explicitly" in grad_elig:
        dim_acad = 1.0
        why_matches.append("2027 graduating batch explicitly eligible.")

    # 8. Dimension 4: Skills & Resume Match (0.0 - 1.0)
    skill_ratio = (len(matched_skills) / max(len(req_skills), 1)) if req_skills else 0.55
    sim_scaled = min(1.0, best_sim * 2.3)
    dim_skills = min(1.0, 0.55 * sim_scaled + 0.45 * skill_ratio)
    if matched_skills:
        why_matches.append(f"Matches {len(matched_skills)} key profile skills ({', '.join(matched_skills[:5])}); best resume: {best_track}.")
    if missing_skills:
        disqualifiers.append(f"Unmatched skills mentioned in JD: {', '.join(missing_skills[:5])}.")

    # 9. Dimension 5: Geography & Work Authorization Eligibility (0.0 - 1.0)
    if loc_info["is_india"] or loc_info["remote_from_india"]:
        dim_geo = 1.0
        why_matches.append("Directly accessible from India (India office or India-compatible remote).")
    elif not intl_enabled and loc_info["is_international"]:
        dim_geo = 0.15
        disqualifiers.append("International location while international opportunities toggle is off.")
    elif elig_status == "likely_ineligible":
        dim_geo = 0.15
        if is_emiratisation_only:
            disqualifiers.append("UAE Nationals Only (Emiratisation) — ineligible for Indian/international applicants.")
        elif visa_sp == "no":
            disqualifiers.append(work_auth_text)
    elif loc_info["is_dubai_uae"] and not is_emiratisation_only and visa_sp != "no":
        dim_geo = 0.85 if visa_sp == "yes" else 0.82
        why_matches.append("Target Dubai / UAE financial hub location (DIFC/ADGM/Dubai).")
    elif visa_sp == "yes":
        dim_geo = 0.85
        why_matches.append(f"International opportunity ({loc_info['country']}) with sponsorship/relocation signals.")
    else:
        dim_geo = 0.45
        disqualifiers.append(f"International location ({loc_info['country']}) — Indian applicant / visa sponsorship eligibility requires verification.")

    # 10. Dimension 6: Compensation & Prestige (0.0 - 1.0)
    dim_comp = min(1.0, max(0.4, (company_prestige or 70) / 100.0))

    # Weighted Sum -> 0-100
    w_int = float(weights.get("career_interest", 25))
    w_exp = float(weights.get("experience_eligibility", 25))
    w_aca = float(weights.get("academic_compatibility", 15))
    w_skl = float(weights.get("skills_resume_match", 15))
    w_geo = float(weights.get("geography_authorization", 15))
    w_cmp = float(weights.get("compensation_prestige", 5))
    total_w = max(w_int + w_exp + w_aca + w_skl + w_geo + w_cmp, 1.0)

    raw_score = (
        w_int * dim_interest
        + w_exp * dim_exp
        + w_aca * dim_acad
        + w_skl * dim_skills
        + w_geo * dim_geo
        + w_cmp * dim_comp
    ) / total_w * 100.0

    # India-first domestic boost for eligible non-senior roles
    if (loc_info["is_india"] or loc_info["remote_from_india"]) and dim_exp > 0.20 and dim_interest >= 0.50:
        raw_score += 6.0

    # Safety clamp: senior, Emiratisation-only, or no-sponsorship jobs shouldn't surface as Excellent Match
    if dim_exp <= 0.20:
        raw_score = min(raw_score, 48.0)
    if is_emiratisation_only:
        raw_score = min(raw_score, 44.0)
    if visa_sp == "no" and not loc_info["is_india"] and not loc_info["remote_from_india"]:
        raw_score = min(raw_score, 44.0)

    final_score = int(round(max(0.0, min(100.0, raw_score))))
    if final_score >= 85:
        tier = "EXCELLENT MATCH"
    elif final_score >= 70:
        tier = "STRONG MATCH"
    elif final_score >= 55:
        tier = "POSSIBLE MATCH"
    else:
        tier = "LOW MATCH"

    breakdown = {
        "career_interest": round(dim_interest * 100),
        "experience_eligibility": round(dim_exp * 100),
        "academic_compatibility": round(dim_acad * 100),
        "skills_resume_match": round(dim_skills * 100),
        "geography_authorization": round(dim_geo * 100),
        "compensation_prestige": round(dim_comp * 100),
    }

    if not why_matches:
        why_matches.append(f"Listed by {company_name} in {matched_vertical}.")

    ai_remote_info = assess_foreign_remote_ai(
        title=title,
        department=department,
        desc_text=desc_text,
        loc_info=loc_info,
        emp_type=emp_type,
        company_policy=company_policy,
        visa_sp=visa_sp,
    )
    dubai_info = assess_dubai_finance(
        title=title,
        department=department,
        company_industry=company_industry,
        desc_text=desc_text,
        loc_info=loc_info,
        is_emiratisation_only=is_emiratisation_only,
    )

    return {
        "industry_detected": matched_vertical,
        "country": loc_info["country"],
        "city": loc_info["city"],
        "is_india": loc_info["is_india"],
        "is_dubai_uae": loc_info["is_dubai_uae"],
        "is_emiratisation_only": is_emiratisation_only,
        "is_international": loc_info["is_international"],
        "work_mode": loc_info["work_mode"],
        "employment_type": emp_type,
        "salary_raw": salary_raw,
        "experience_min_years": exp_min,
        "experience_max_years": exp_max,
        "experience_text": exp_text,
        "graduation_year_eligibility": grad_elig,
        "min_qualification": "Bachelor's / B.Tech (verify specific branch)" if "bachelor" in combined_low or "degree" in combined_low else "Not specified",
        "required_skills": req_skills,
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "recommended_resume_track": best_track,
        "work_authorization_text": work_auth_text,
        "citizenship_restrictions": citizenship,
        "visa_sponsorship": visa_sp,
        "relocation_supported": reloc,
        "remote_from_india": loc_info["remote_from_india"],
        "eligibility_status": elig_status,
        "eligibility_reason": elig_reason,
        "match_score": final_score,
        "match_tier": tier,
        "score_breakdown": breakdown,
        "why_matches": why_matches[:6],
        "disqualifying_factors": disqualifiers[:6],
        **ai_remote_info,
        **dubai_info,
    }
