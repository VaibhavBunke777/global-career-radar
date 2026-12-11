"""Candidate profile & multi-track resume corpus for Vaibhav Bunke (IIT Bombay '27)."""

DEFAULT_WEIGHTS = {
    "career_interest": 25,
    "experience_eligibility": 25,
    "academic_compatibility": 15,
    "skills_resume_match": 15,
    "geography_authorization": 15,
    "compensation_prestige": 5,
}

DEFAULT_TARGET_INDUSTRIES = [
    "Finance & Investment Banking",
    "Quantitative Finance & Trading",
    "Consulting & Strategy",
    "Product Management & Operations",
    "Fintech",
    "AI & Business Strategy",
    "Data Analytics & BI",
    "Venture Capital & Private Equity",
    "Risk Management & Research",
    "Corporate Finance & Advisory",
]

DEFAULT_TARGET_ROLES = [
    "Graduate Analyst",
    "Graduate Trainee",
    "Management Trainee",
    "Analyst",
    "Junior Analyst",
    "Entry-Level Associate",
    "Business Analyst",
    "Product Analyst",
    "Product Associate",
    "Associate Product Manager",
    "Junior Product Manager",
    "Strategy Analyst",
    "Consulting Analyst",
    "Investment Banking Analyst",
    "Equity Research Analyst",
    "Quantitative Research Intern",
    "Quantitative Researcher",
    "Quantitative Trading Intern",
    "Quantitative Trader",
    "Financial Analyst",
    "Risk Analyst",
    "Treasury Analyst",
    "Trading Analyst",
    "Operations Analyst",
    "Corporate Finance Analyst",
    "Data Analyst",
    "Graduate Rotational Program",
    "New Graduate",
    "University Graduate",
    "Off-Cycle Intern",
    "Founders Office",
    "Chief of Staff Associate",
]

VAIBHAV_SKILLS = [
    "Python", "C++", "C++20", "SQL", "PostgreSQL", "TypeScript", "React", "FastAPI",
    "Pandas", "NumPy", "SciPy", "Statsmodels", "Scikit-learn", "PyTorch", "QuantLib",
    "Financial Modeling", "3-Statement Modeling", "DCF Valuation", "LBO Modeling", "M&A",
    "Comparable Company Analysis", "Corporate Finance", "Equity Research", "Fixed Income",
    "Derivatives", "Options Greeks", "Black-Scholes", "Statistical Arbitrage",
    "Market Microstructure", "Limit Order Book", "Monte Carlo Simulation", "VaR", "CVaR",
    "GARCH", "Time Series", "Portfolio Optimization", "CFA Level I",
    "Product Management", "PRD", "User Research", "Figma", "RICE", "JTBD",
    "A/B Testing", "Funnel Analysis", "Cohort Analysis", "North Star Metric", "Agile",
    "Management Consulting", "MECE", "Market Sizing", "TAM SAM SOM", "GTM Strategy",
    "Unit Economics", "CAC LTV", "ESG Analytics", "Excel VBA", "Tableau", "PowerBI",
    "Docker", "Redis", "Git", "Distributed Systems", "Machine Learning", "Data Science",
]

RESUME_TRACKS = {
    "Quant": (
        "Vaibhav Bunke IIT Bombay BTech 2027 CPI 8.51 Minor AI Data Science C-MInDS CFA Level I Candidate. "
        "Quantitative Research Intern Futures First statistical arbitrage volatility trading intraday L2 order book alpha signals Sharpe 2.84 "
        "vectorized backtesting engine C++ Python GARCH stochastic volatility delta-neutral options spreads. "
        "Quantitative Finance Risk Intern JSW Greentech 10000-path Monte Carlo simulation 99% VaR Conditional VaR Equity IRR 31%. "
        "High-Frequency Order Book Dynamics Limit Order Book LOB simulator C++20 Avellaneda-Stoikov market making VPIN order flow toxicity. "
        "Algorithmic Portfolio Optimization Hierarchical Risk Parity HRP Black-Litterman cross-sectional factor alphas momentum volatility quality Information Ratio. "
        "Skills C++ Python TypeScript SQL PostgreSQL R NumPy Pandas SciPy Statsmodels Scikit-learn PyTorch QuantLib Numba Bloomberg Excel VBA "
        "Probability Random Processes Linear Algebra Statistical Inference Stochastic Calculus Derivatives Pricing."
    ),
    "Finance": (
        "Vaibhav Bunke IIT Bombay BTech 2027 CPI 8.51 Minor AI Data Science CFA Level I Candidate. "
        "Investment Trading Analyst Intern Futures First sovereign yield curves interest rate swaps central bank policy cross-asset scenario modeling rates energy derivatives hedging. "
        "Corporate Finance Valuation Intern JSW Greentech EV commercial strategy 100 electric buses capex INR 1180M 20:80 equity-to-debt financing debt covenants Equity IRR 31% 1.8x DSCR ESG 3-statement model. "
        "CFA Level I Financial Modeling Exam Engine full-stack platform Time Value of Money TVM Fixed Income FSA Equity Derivatives. "
        "Corporate Valuation LBO M&A Strategy Discounted Cash Flow DCF Leveraged Buyout LBO Comparable Company Analysis CCA MOIC IRR sensitivity analysis WACC. "
        "3-Statement Modeling Accretion Dilution Fixed Income Yield Curves Duration Convexity Options Greeks CAPM Bloomberg Terminal Visible Alpha PowerBI Think-Cell Tableau Python SQL."
    ),
    "Consulting": (
        "Vaibhav Bunke IIT Bombay BTech 2027 CPI 8.51 Minor AI Data Science CFA Level I Candidate. "
        "Strategic Market Analyst Intern Futures First macroeconomic indicators central bank policies C-suite strategy reports cross-asset scenario modeling Python Excel. "
        "Corporate Finance Strategy Intern JSW Greentech EV commercial strategy feasibility models capex INR 1180M equity-to-debt financing ESG impact metrics. "
        "Corporate Valuation M&A Strategy DCF LBO CCA post-merger operational synergies cross-border acquisition thesis sensitivity analysis. "
        "Market Entry Strategy Wealth Advisory Go-to-Market GTM TAM SAM SOM market sizing consumer segmentation competitor benchmarking. "
        "Manager of Operations Tatva IIT Bombay 0.4M INR budget vendor SLA negotiation procurement cost reduction 45-member team. "
        "Institute Interview Coordinator Placement Office IIT Bombay 20+ global management consultancies 1500+ interview rounds. "
        "MECE structuring profitability framework cost-benefit analysis greenfield feasibility value chain benchmarking."
    ),
    "Product": (
        "Vaibhav Bunke IIT Bombay BTech 2027 CPI 8.51 Minor AI Data Science C-MInDS. "
        "Product Market Analyst Intern Futures First authored Product Requirements Documents PRDs telemetry specs real-time portfolio risk dashboards "
        "user research journey mapping 30+ traders RICE prioritization DAU funnel analytics instrumentation. "
        "Product Operations Commercial Intern JSW Greentech IoT telematics battery fleet monitoring MVP unit economics TCO models user stories agile sprint backlogs. "
        "FinTech Wealth Product Roadmap UX Architecture JTBD Jobs-to-be-Done Figma wireframes onboarding KYC A/B experimentation North Star metric D30 retention CSAT NPS. "
        "User Segmentation Behavioral Recommendation Engine Python K-Means PCA 50000 profiles conversion uplift churn reduction. "
        "Live shipped products HealthForge App CFA Exam Simulator Protein Finder Manager of Operations QR ticketing system."
    ),
    "Tech": (
        "Vaibhav Bunke IIT Bombay BTech 2027 CPI 8.51 Minor AI Data Science C-MInDS. "
        "Software Engineering Intern Data Systems Futures First asynchronous market data ingestion pipeline C++ Python 5M daily ticks sub-ms latency "
        "PostgreSQL query optimization Redis caching multithreaded order book reconcilers. "
        "Data Science Automation Intern JSW Greentech XGBoost LSTM predictive telemetry 94.2% accuracy Docker FastAPI sub-40ms p95 latency. "
        "Distributed Key-Value Store Raft Consensus C++17 Write-Ahead Logging WAL POSIX sockets 12000 QPS. "
        "Deep Learning Multimodal Search Retrieval Engine Sentence-Transformers FAISS PyTorch ONNX Runtime FastAPI. "
        "Languages C++ Python TypeScript JavaScript SQL PostgreSQL React Vite Tailwind FastAPI Flask Docker Redis Kafka Linux Git."
    ),
}

DEFAULT_CANDIDATE_PROFILE = {
    "full_name": "Vaibhav Bunke",
    "institution": "Indian Institute of Technology Bombay (IIT Bombay)",
    "degree": "B.Tech.",
    "branch": "Environmental Science and Engineering",
    "minor": "Artificial Intelligence and Data Science (C-MInDS)",
    "graduation_year": 2027,
    "cpi": 8.51,
    "experience_level": "Fresher / Entry-level / 2027 Graduate",
    "geographic_base": "India",
    "target_industries": DEFAULT_TARGET_INDUSTRIES,
    "target_roles": DEFAULT_TARGET_ROLES,
    "skills": VAIBHAV_SKILLS,
    "resume_tracks": RESUME_TRACKS,
    "weights": DEFAULT_WEIGHTS,
    "notification_threshold": 70,
    "max_experience_years": 2,
    "allow_stretch_years": 3,
    "international_enabled": True,
}
