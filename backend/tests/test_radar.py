"""Comprehensive automated test suite for Global Career Radar."""

import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings
from app.connectors.base import ConnectorResult, RawJobPosting
from app.connectors.greenhouse import GreenhouseConnector
from app.data.vaibhav_profile import DEFAULT_CANDIDATE_PROFILE
from app.database import Base, get_db
from app.main import app
from app.models import Company, Job, NotificationSetting
from app.services.intelligence import score_and_analyze_job
from app.services.monitor import scan_company, seed_database
from app.services.nl_search import parse_natural_language_query
from app.services.notifications import build_telegram_message, classify_notification_priority


@pytest.fixture()
def test_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()
    seed_database(db)
    yield db
    db.close()


def test_500_plus_companies_seeded(test_db):
    total = test_db.query(Company).count()
    live_ats = test_db.query(Company).filter(Company.ats_type != "direct_portal").count()
    assert total >= 500, f"Expected >= 500 companies, got {total}"
    assert live_ats >= 60, f"Expected >= 60 live ATS connectors, got {live_ats}"


def test_scoring_and_eligibility_rules():
    # 1. Fresher India Finance Analyst -> Confirmed Eligible & High Score
    res_india = score_and_analyze_job(
        title="Investment Banking & Financial Analyst (2027 Graduate)",
        company_name="Goldman Sachs",
        company_industry="Finance & Investment Banking",
        company_prestige=98,
        department="Global Investment Research",
        location_raw="Mumbai, India",
        employment_type_raw="Full-time",
        desc_text="Open to 2027 B.Tech graduates with 0-1 years experience. Strong DCF, 3-statement financial modeling, Python, SQL, and CFA interest.",
        salary_raw_hint="",
        profile=DEFAULT_CANDIDATE_PROFILE,
    )
    assert res_india["match_score"] >= 85
    assert res_india["eligibility_status"] == "confirmed_eligible"
    assert res_india["salary_raw"] == "Not disclosed"  # Never fabricated!

    # 2. Associate with 0-1 yr -> MUST NOT be auto-rejected just for "Associate"
    res_assoc = score_and_analyze_job(
        title="Associate Consultant",
        company_name="Bain & Company",
        company_industry="Consulting & Strategy",
        company_prestige=98,
        department="Strategy",
        location_raw="Gurugram, India",
        employment_type_raw="Full-time",
        desc_text="Seeking final-year undergraduate students (0-2 years experience) with strong MECE structuring, market sizing, and Excel modeling.",
        salary_raw_hint="",
        profile=DEFAULT_CANDIDATE_PROFILE,
    )
    assert res_assoc["match_score"] >= 75
    assert res_assoc["eligibility_status"] == "confirmed_eligible"

    # 3. Senior 8+ years -> Rejected / Low Score / Likely Ineligible
    res_senior = score_and_analyze_job(
        title="Vice President, Corporate Finance",
        company_name="Barclays",
        company_industry="Finance & Investment Banking",
        company_prestige=94,
        department="IB",
        location_raw="Mumbai, India",
        employment_type_raw="Full-time",
        desc_text="Requires 8+ years of investment banking deal execution experience and MBA.",
        salary_raw_hint="",
        profile=DEFAULT_CANDIDATE_PROFILE,
    )
    assert res_senior["match_score"] < 55
    assert res_senior["eligibility_status"] == "likely_ineligible"

    # 4. US role with no sponsorship -> Likely Ineligible
    res_us_no_sp = score_and_analyze_job(
        title="Quantitative Analyst",
        company_name="Point72",
        company_industry="Quantitative Finance & Trading",
        company_prestige=95,
        department="Quant",
        location_raw="New York, USA",
        employment_type_raw="Full-time",
        desc_text="0-2 years experience. Candidates must be authorized to work in the United States without visa sponsorship.",
        salary_raw_hint="",
        profile=DEFAULT_CANDIDATE_PROFILE,
    )
    assert res_us_no_sp["eligibility_status"] == "likely_ineligible"
    assert res_us_no_sp["visa_sponsorship"] == "no"
    assert res_us_no_sp["match_score"] < 55

    # 5. Singapore role without explicit sponsorship disclosure -> Potentially Eligible (verify)
    res_sg = score_and_analyze_job(
        title="Quantitative Trading Analyst",
        company_name="Jump Trading",
        company_industry="Quantitative Finance & Trading",
        company_prestige=97,
        department="Trading",
        location_raw="Singapore",
        employment_type_raw="Full-time",
        desc_text="Fresh graduates welcome (0-2 years). Python, C++, probability, stochastic calculus.",
        salary_raw_hint="",
        profile=DEFAULT_CANDIDATE_PROFILE,
    )
    assert res_sg["eligibility_status"] == "potentially_eligible"
    assert res_sg["is_international"] is True

    # 6. Indiana, USA must NOT be misclassified as India
    res_indiana = score_and_analyze_job(
        title="GTM Strategy Analyst",
        company_name="Salesforce",
        company_industry="Product Management & Operations",
        company_prestige=93,
        department="Strategy",
        location_raw="Indiana - Indianapolis",
        employment_type_raw="Full-time",
        desc_text="0-2 years experience.",
        salary_raw_hint="",
        profile=DEFAULT_CANDIDATE_PROFILE,
    )
    assert res_indiana["is_india"] is False
    assert res_indiana["country"] == "United States"


def test_dedup_change_detection_and_2_miss_expiry(test_db):
    comp = test_db.query(Company).filter(Company.ats_type == "greenhouse").first()
    assert comp is not None

    job1 = RawJobPosting(
        external_job_id="EXT-101",
        title="Junior Quant Researcher",
        official_apply_url="https://example.com/jobs/101",
        location_raw="Mumbai, India",
        source_name="Greenhouse (test)",
        description_text="0-1 years experience. Python and C++.",
    )
    job2 = RawJobPosting(
        external_job_id="EXT-102",
        title="Product Analyst",
        official_apply_url="https://example.com/jobs/102",
        location_raw="Bengaluru, India",
        source_name="Greenhouse (test)",
        description_text="0-2 years experience. SQL and A/B testing.",
    )

    with patch("app.services.monitor.get_connector") as mock_get:
        class MockConn:
            def fetch_jobs(self, *_args):
                return ConnectorResult(status="success", jobs=[job1, job2])

        mock_get.return_value = MockConn()
        r1 = scan_company(test_db, comp, notify=False)
        assert r1["new_jobs"] == 2

        # Rescan identical -> zero duplicates
        r2 = scan_company(test_db, comp, notify=False)
        assert r2["new_jobs"] == 0
        assert test_db.query(Job).filter(Job.company_id == comp.id).count() == 2

        # Update description on job1 + drop job2 (1st miss)
        job1_upd = RawJobPosting(
            external_job_id="EXT-101",
            title="Junior Quant Researcher",
            official_apply_url="https://example.com/jobs/101",
            location_raw="Mumbai, India",
            source_name="Greenhouse (test)",
            description_text="0-1 years experience. Python, C++20, and Limit Order Book modeling.",
        )

        class MockConn2:
            def fetch_jobs(self, *_args):
                return ConnectorResult(status="success", jobs=[job1_upd])

        mock_get.return_value = MockConn2()
        r3 = scan_company(test_db, comp, notify=False)
        assert r3["updated_jobs"] == 1
        assert r3["expired_jobs"] == 0  # 1st miss shouldn't expire yet

        # 2nd consecutive miss -> job2 expires!
        r4 = scan_company(test_db, comp, notify=False)
        assert r4["expired_jobs"] == 1
        j2 = test_db.query(Job).filter(Job.external_job_id == "EXT-102").first()
        assert j2.is_expired is True
        assert j2.is_active is False


def test_nl_search_and_telegram_formatting(test_db):
    parsed = parse_natural_language_query(
        "Show me all finance analyst jobs in Singapore and London suitable for 2027 graduates"
    )
    assert "Singapore" in parsed["countries"]
    assert "United Kingdom" in parsed["countries"]
    assert parsed["fresher_only"] is True
    assert "Finance & Investment Banking" in parsed["industries"]

    j = Job(
        company_id=1,
        fingerprint="fp-test",
        title="Analyst - Global Investment Research",
        company_name="Goldman Sachs",
        industry="Finance & Investment Banking",
        location_raw="Mumbai, India",
        country="India",
        official_apply_url="https://higher.gs.com/123",
        source_name="Official Goldman Sachs Careers",
        experience_text="0–2 years",
        graduation_year_eligibility="2027 Batch Explicitly Eligible",
        eligibility_status="confirmed_eligible",
        match_score=94,
        match_tier="EXCELLENT MATCH",
        why_matches_json='["Strong alignment with finance interests"]',
    )
    s = NotificationSetting()
    assert classify_notification_priority(j, False, s) == "P0"
    msg = build_telegram_message(j)
    assert "Goldman Sachs" in msg
    assert "94/100" in msg


def test_live_greenhouse_connector_real_fetch():
    conn = GreenhouseConnector()
    res = conn.fetch_jobs("Jane Street", {"board_token": "janestreet"}, "https://www.janestreet.com")
    assert res.status == "success"
    assert len(res.jobs) > 10
    assert res.jobs[0].official_apply_url.startswith("http")


def test_api_endpoints_zero_login_resumes_india_and_crud(test_db):
    import io, zipfile
    from app.config import get_settings

    def override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    # Zero-login default mode: immediate access without login cookie!
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["auth_required"] is False

    # Opt-in auth enforcement check
    settings = get_settings()
    prev_auth = settings.radar_auth_required
    try:
        settings.radar_auth_required = True
        assert client.get("/api/jobs").status_code == 401
        r_login = client.post("/api/auth/login", json={"username": "vaibhav", "password": "career-radar-2027"})
        assert r_login.status_code == 200
    finally:
        settings.radar_auth_required = prev_auth

    # Overview, Companies, Weekly Report
    ov = client.get("/api/analytics/overview")
    assert ov.status_code == 200
    assert "india_opportunities" in ov.json()
    comps = client.get("/api/companies?page_size=10").json()
    assert comps["total"] >= 400
    all_comps = client.get("/api/companies?include_excluded=true&page_size=10").json()
    assert all_comps["total"] >= 500
    rep = client.get("/api/analytics/weekly-report").json()
    assert rep["title"] == "Your Global Career Intelligence Report"

    # India-only job filter
    ind_jobs = client.get("/api/jobs?india_only=true&page_size=10")
    assert ind_jobs.status_code == 200

    # Grouped-by-firm endpoint collapses N roles under 1 firm card
    comp_a = test_db.query(Company).filter(Company.hires_from_india_policy != "excluded_local_only").first()
    for idx in range(3):
        test_db.add(
            Job(
                company_id=comp_a.id,
                external_job_id=f"GRP-{idx}",
                fingerprint=f"grp-fp-{idx}",
                title=f"Graduate Analyst {idx}",
                company_name=comp_a.name,
                industry=comp_a.industry,
                location_raw="Mumbai, India",
                country="India",
                is_india=True,
                is_international=False,
                official_apply_url=f"https://example.com/grp/{idx}",
                source_name="test",
                match_score=85 + idx,
                match_tier="EXCELLENT MATCH",
                eligibility_status="confirmed_eligible",
                is_active=True,
                is_expired=False,
            )
        )
    test_db.commit()
    grouped = client.get("/api/jobs/grouped?page_size=25").json()
    assert grouped["total_companies"] == 1
    assert grouped["total_jobs"] == 3
    assert grouped["items"][0]["roles_count"] == 3
    assert len(grouped["items"][0]["roles"]) == 3

    # Multi-Resume Hub CRUD (.txt + .docx)
    res_list = client.get("/api/resumes").json()["items"]
    assert len(res_list) >= 5  # 5 seeded Vaibhav tracks

    docx_buf = io.BytesIO()
    with zipfile.ZipFile(docx_buf, "w") as zf:
        zf.writestr(
            "word/document.xml",
            '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Vaibhav Bunke IIT Bombay Financial Modeling DCF LBO Equity Research Python SQL</w:t></w:r></w:p></w:body></w:document>',
        )
    up_docx = client.post(
        "/api/resumes/upload",
        data={"track": "VC / PE", "name": "VC Custom DOCX"},
        files={"file": ("vc_resume.docx", docx_buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert up_docx.status_code == 200
    rid = up_docx.json()["resume"]["id"]

    patched = client.patch(f"/api/resumes/{rid}", json={"is_active": False})
    assert patched.status_code == 200
    assert patched.json()["resume"]["is_active"] is False
    assert client.delete(f"/api/resumes/{rid}").status_code == 200

    # Application Tracker CRUD
    created = client.post(
        "/api/applications",
        json={"company_name": "Jane Street", "role_title": "Quant Trading Intern", "status": "Applied"},
    ).json()
    assert created["status"] == "Applied"
    updated = client.patch(f"/api/applications/{created['id']}", json={"status": "Interview"}).json()
    assert updated["status"] == "Interview"
    assert client.delete(f"/api/applications/{created['id']}").status_code == 200

    app.dependency_overrides.clear()


def test_india_policy_ingestion_filtering(test_db):
    comp = test_db.query(Company).filter(Company.ats_type == "greenhouse").first()
    comp.hires_from_india_policy = "india_office"
    test_db.commit()

    in_job = RawJobPosting(
        external_job_id="IN-1",
        title="Financial Analyst",
        official_apply_url="https://example.com/in",
        location_raw="Mumbai, India",
        source_name="test",
        description_text="0-2 years Python SQL",
    )
    us_job = RawJobPosting(
        external_job_id="US-1",
        title="Financial Analyst",
        official_apply_url="https://example.com/us",
        location_raw="New York, USA",
        source_name="test",
        description_text="0-2 years Python SQL",
    )
    with patch("app.services.monitor.get_connector") as mock_get:
        class MockConn:
            def fetch_jobs(self, *_args):
                return ConnectorResult(status="success", jobs=[in_job, us_job])

        mock_get.return_value = MockConn()
        res = scan_company(test_db, comp, notify=False)
        assert res["new_jobs"] == 1
        kept = test_db.query(Job).filter(Job.company_id == comp.id).all()
        assert len(kept) == 1
        assert kept[0].external_job_id == "IN-1"


def test_foreign_remote_ai_scoring_and_grouped_api(test_db):
    # 1. Worldwide remote AI / Python role -> is_foreign_remote_ai=True
    res_ok = score_and_analyze_job(
        title="AI Data & Quantitative Research Contractor",
        company_name="Mercor",
        company_industry="AI & Business",
        company_prestige=93,
        department="AI Evaluation",
        location_raw="Remote (Worldwide)",
        employment_type_raw="Contract",
        desc_text="Work asynchronously from anywhere using Python, SQL, and LLM rubric evaluation.",
        salary_raw_hint="USD 60 - 120 / hr",
        profile=DEFAULT_CANDIDATE_PROFILE,
        company_policy="foreign_remote_ai",
    )
    assert res_ok["remote_from_india"] is True
    assert res_ok["is_foreign_remote_ai"] is True
    assert res_ok["ai_leverage_score"] >= 75

    # 2. Remote - US Only must NOT be marked remote_from_india or foreign_remote_ai
    res_us = score_and_analyze_job(
        title="AI Engineer",
        company_name="SomeUSFirm",
        company_industry="AI & Business",
        company_prestige=85,
        department="Engineering",
        location_raw="Remote - US Only",
        employment_type_raw="Full-time",
        desc_text="Must be located in the United States. Python LLM.",
        salary_raw_hint="",
        profile=DEFAULT_CANDIDATE_PROFILE,
        company_policy="foreign_remote_ai",
    )
    assert res_us["remote_from_india"] is False
    assert res_us["is_foreign_remote_ai"] is False

    # 3. API grouped filter for foreign_remote_ai_only
    def override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    comp = test_db.query(Company).filter(Company.hires_from_india_policy == "foreign_remote_ai").first()
    assert comp is not None
    test_db.add(
        Job(
            company_id=comp.id,
            external_job_id="FR-AI-1",
            fingerprint="fr-ai-fp-1",
            title="AI Evaluation Expert (Finance & Quant)",
            company_name=comp.name,
            industry=comp.industry,
            location_raw="Remote (Worldwide)",
            country="Global / Remote",
            work_mode="remote",
            remote_from_india=True,
            official_apply_url="https://mercor.com/jobs/1",
            source_name="Ashby (mercor)",
            match_score=88,
            match_tier="EXCELLENT MATCH",
            eligibility_status="confirmed_eligible",
            is_foreign_remote_ai=True,
            ai_leverage_score=92,
            ai_income_category="AI Training & Evaluation",
            ai_workflow_playbook="Use LLM rubric evaluation",
            is_active=True,
            is_expired=False,
        )
    )
    test_db.commit()

    res = client.get("/api/jobs/grouped?foreign_remote_ai_only=true&sort_by=ai_leverage")
    assert res.status_code == 200
    data = res.json()
    assert data["total_companies"] == 1
    assert data["items"][0]["roles"][0]["ai_leverage_score"] == 92

    app.dependency_overrides.clear()


def test_live_refresh_endpoint_and_newest_sort(test_db):
    from datetime import timedelta
    from app.models import utcnow
    from app.services import monitor as mon_mod

    def override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    # Reset refresh cooldown state for clean test isolation
    with mon_mod._REFRESH_LOCK:
        mon_mod._LIVE_REFRESH_STATE["running"] = False
        mon_mod._LIVE_REFRESH_STATE["last_completed_ts"] = 0.0

    older_ts = utcnow() - timedelta(days=5)
    newer_ts = utcnow() - timedelta(hours=1)
    mock_jobs = [
        RawJobPosting(
            external_job_id="OLD-1",
            title="Legacy Operations Analyst",
            official_apply_url="https://example.com/old-1",
            location_raw="Mumbai, India",
            source_name="mock",
            posted_at=older_ts,
            description_text="0-2 years Python SQL financial analysis",
        ),
        RawJobPosting(
            external_job_id="NEW-1",
            title="Brand New Quant Analyst",
            official_apply_url="https://example.com/new-1",
            location_raw="Mumbai, India",
            source_name="mock",
            posted_at=newer_ts,
            description_text="0-1 years Python SQL quantitative finance",
        ),
    ]

    class MockConn:
        def fetch_jobs(self, *_args):
            return ConnectorResult(status="success", jobs=mock_jobs)

    with patch("app.services.monitor.get_connector", return_value=MockConn()):
        # Sync forced live refresh scans 5 boards concurrently and ingests jobs
        r1 = client.post("/api/system/refresh-latest?scope=india&limit=5&force=true&sync=true")
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["ok"] is True
        assert d1["started"] is True
        assert d1["summary"]["scanned"] == 5
        assert d1["summary"]["new_jobs"] >= 2

        # Cooldown guard: immediate non-forced auto-refresh skips while fresh
        r2 = client.post("/api/system/refresh-latest?scope=latest&limit=5&force=false&min_age_seconds=120")
        assert r2.status_code == 200
        assert r2.json()["started"] is False
        assert r2.json()["reason"] == "skipped_fresh"

        # Status endpoint returns accurate last run metrics
        st = client.get("/api/system/refresh-status")
        assert st.status_code == 200
        assert st.json()["running"] is False
        assert st.json()["progress_scanned"] == 5

    # Verify sort_by=newest orders roles newest-first inside firm cards
    grp = client.get("/api/jobs/grouped?sort_by=newest&page_size=10").json()
    assert grp["total_companies"] >= 1
    first_roles = grp["items"][0]["roles"]
    assert first_roles[0]["title"] == "Brand New Quant Analyst"
    assert first_roles[0]["is_fresh_24h"] is True

    app.dependency_overrides.clear()


def test_official_ats_only_filter_and_trust_badges(test_db):
    def override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    comp = test_db.query(Company).filter(Company.hires_from_india_policy != "excluded_local_only").first()
    assert comp is not None

    test_db.add(
        Job(
            company_id=comp.id,
            external_job_id="OFFICIAL-1",
            fingerprint="official-fp-1",
            title="Quant Analyst Direct",
            company_name=comp.name,
            industry=comp.industry,
            location_raw="Mumbai, India",
            country="India",
            is_india=True,
            official_apply_url="https://job-boards.greenhouse.io/firm/jobs/1",
            source_name="Greenhouse",
            source_type="official_ats",
            match_score=90,
            match_tier="EXCELLENT MATCH",
            eligibility_status="confirmed_eligible",
            is_active=True,
            is_expired=False,
        )
    )
    test_db.add(
        Job(
            company_id=comp.id,
            external_job_id="EXTBOARD-1",
            fingerprint="extboard-fp-1",
            title="Remote AI Analyst",
            company_name="Remote Startup",
            industry="AI & Business",
            location_raw="Remote (Worldwide)",
            country="Global / Remote",
            work_mode="remote",
            remote_from_india=True,
            official_apply_url="https://himalayas.app/companies/remote-startup/jobs/ai-analyst",
            source_name="Himalayas Worldwide Remote",
            source_type="secondary_feed",
            match_score=82,
            match_tier="STRONG MATCH",
            eligibility_status="confirmed_eligible",
            is_foreign_remote_ai=True,
            is_active=True,
            is_expired=False,
        )
    )
    test_db.commit()

    # Unfiltered returns both channels with proper classification + direct search URL
    all_res = client.get("/api/jobs?page_size=20").json()
    by_ext = {item["external_job_id"]: item for item in all_res["items"]}
    assert by_ext["OFFICIAL-1"]["apply_channel"] == "official_ats"
    assert by_ext["OFFICIAL-1"]["apply_domain"] == "job-boards.greenhouse.io"
    assert by_ext["EXTBOARD-1"]["apply_channel"] == "external_board"
    assert by_ext["EXTBOARD-1"]["apply_domain"] == "himalayas.app"
    assert "google.com/search" in by_ext["EXTBOARD-1"]["direct_company_search_url"]

    # official_ats_only=true excludes secondary_feed rows
    ats_only = client.get("/api/jobs?official_ats_only=true&page_size=20").json()
    ext_ids = {item["external_job_id"] for item in ats_only["items"]}
    assert "OFFICIAL-1" in ext_ids
    assert "EXTBOARD-1" not in ext_ids

    app.dependency_overrides.clear()


def test_ats_resume_studio_iterative_95_plus(test_db):
    def override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    sample_tex = r"""
\documentclass[9pt]{extarticle}
\usepackage{tabularx}
\usepackage{graphicx}
\begin{document}
\begin{minipage}{0.2\textwidth}\includegraphics{iitb_logo.png}\end{minipage}
\textbf{Vaibhav Bunke} \textbf{Gender: Male} \textbf{DOB: 10/05/2005}
\ressection{Scholastic Achievements}
\begin{itemize}
  \item Achieved perfect 10 SPI and raised CPI to 8.51 across courses \hfill [2026]
\end{itemize}
\ressection{Internships}
\entryheader{Investment \& Trading Analyst Intern}{Futures First}{May '26 -- Jul '26}
\entrydesc{Part of trading desk team responsible for macroeconomic models}
\begin{itemize}
  \item Analyzed sovereign yield curves, interest rate swaps, and central bank policies across 12 economies
  \item Built an automated cross-asset scenario modeling dashboard in Python \& Excel reducing assessment time by 40\%
\end{itemize}
\entryheader{Corporate Finance \& Valuation Intern}{JSW Greentech Ltd}{May '25 -- Jul '25}
\begin{itemize}
  \item Developed 3-statement financial models for 100+ electric buses with capex INR 1,180M+ achieving 31\% Equity IRR and 1.8x DSCR
\end{itemize}
\ressection{Key Projects Undertaken}
\entryheader{Corporate Valuation, LBO \& M\&A Strategy}{Financial Modeling}{May '25 -- Jul '25}
\begin{itemize}
  \item Evaluated DCF, Leveraged Buyout (LBO), and Comparable Company Analysis (CCA) across 15+ targets with 26.4\% IRR \href{https://cfa-exam-space.vercel.app}{[Live Demo $\nearrow$]}
\end{itemize}
\ressection{Technical Skills}
\begin{tabularx}{\linewidth}{|p{2cm}|X|}
\hline
Financial Modeling & \tabbulletfirst 3-Statement Modeling, DCF, LBO, M\&A, Valuation \\ \hline
Programming & \tabbulletfirst Python, SQL, Excel, PowerBI \\ \hline
\end{tabularx}
\ressection{Position Of Responsibility}
\entryheader{Manager of Operations}{Tatva IIT Bombay}{Dec '24 -- Mar '25}
\begin{itemize}
  \item Governed INR 0.4M budget across 10+ events and slashed procurement cost by 18\%
  \item Directed 45-member crew with 100\% audited financial reconciliation
\end{itemize}
\entryheader{Institute Interview Coordinator}{Placement Office IIT Bombay}{Sep '24 -- Dec '24}
\begin{itemize}
  \item Managed recruitment operations for 20+ global investment banks and consultancies across 1500+ rounds
\end{itemize}
\ressection{Extra-Curriculars}
\begin{tabularx}{\linewidth}{|p{2cm}|X|}
\hline
Investing & \tabbulletfirst Built portfolio yielding 9.95\% return \tabbulletnext Traded options strategies over 6 months \\ \hline
Sports & \tabbulletfirst Completed 9-km open-water swimmathon \tabbulletnext Water Polo Bronze medal \\ \hline
\end{tabularx}
\end{document}
"""
    resp = client.post(
        "/api/ats-studio/optimize",
        data={
            "track": "Finance",
            "custom_jd": "Seeking Financial Analyst with Python, SQL, 3-Statement Modeling, DCF, LBO, Valuation, M&A, Excel.",
            "target_score": "95",
            "max_iterations": "5",
            "email": "23b4224@iitb.ac.in",
            "location": "Mumbai, India",
            "github": "https://github.com/VaibhavBunke777",
        },
        files={"file": ("Finance_Resume.tex", sample_tex.encode("utf-8"), "application/x-tex")},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["baseline"]["total_score"] < 85
    assert len(data["iterations"]) >= 4
    assert data["pdf_pages"] == 1
    assert data["one_page_verified"] is True
    assert data["final"]["total_score"] >= 95
    assert data["latex_filename"].endswith(".tex")
    assert Path(data["saved_latex_path"]).exists()
    assert "data/latex_resumes" in data["saved_latex_path"]
    assert data["pdf_available"] is True
    assert data["pdf_parse_verified"] is True

    run_id = data["run_id"]
    pg_studio = client.get(f"/api/ats-studio/pdf-page/{run_id}/1")
    assert pg_studio.status_code == 200
    assert pg_studio.content.startswith(b"\x89PNG")
    recompiled = client.post(
        "/api/ats-studio/compile-latex",
        json={"run_id": run_id, "latex_source": data["latex_source"]},
    )
    assert recompiled.status_code == 200
    assert recompiled.json()["pdf_available"] is True
    assert recompiled.json()["pdf_parse_verified"] is True

    for fmt in ("pdf", "docx", "tex"):
        dl = client.get(f"/api/ats-studio/download/{run_id}/{fmt}")
        assert dl.status_code == 200
        assert len(dl.content) > 500

    saved = client.post(f"/api/ats-studio/save-to-library/{run_id}")
    assert saved.status_code == 200
    assert saved.json()["ok"] is True
    assert saved.json()["resume"]["filename"].endswith(".tex")
    assert "LaTeX" in saved.json()["resume"]["name"]

    app.dependency_overrides.clear()


def test_resume_preview_and_download_endpoints(test_db):
    def override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    res_list = client.get("/api/resumes").json()["items"]
    assert len(res_list) >= 1
    rid = res_list[0]["id"]

    # 1. Preview endpoint returns HTML, raw LaTeX (if .tex), and download URLs
    prev = client.get(f"/api/resumes/{rid}/preview")
    assert prev.status_code == 200
    pdata = prev.json()
    assert pdata["id"] == rid
    assert len(pdata["preview_html"]) > 100
    assert pdata["download_url"] == f"/api/resumes/{rid}/download"

    # 2. Original file download returns Content-Disposition: attachment
    dl_orig = client.get(f"/api/resumes/{rid}/download")
    assert dl_orig.status_code == 200
    assert "attachment" in dl_orig.headers.get("content-disposition", "").lower()
    assert len(dl_orig.content) > 200

    # 3. Compiled PDF download & inline PDF preview work cleanly
    dl_pdf = client.get(f"/api/resumes/{rid}/download?as_pdf=true")
    assert dl_pdf.status_code == 200
    assert "attachment" in dl_pdf.headers.get("content-disposition", "").lower()
    assert dl_pdf.content.startswith(b"%PDF")

    inline_pdf = client.get(f"/api/resumes/{rid}/inline-pdf")
    assert inline_pdf.status_code == 200
    assert "inline" in inline_pdf.headers.get("content-disposition", "").lower()
    assert inline_pdf.content.startswith(b"%PDF")

    # 4. PNG page rendering endpoints work cleanly and enforce strict 1-page output
    pg_list = client.get(f"/api/resumes/{rid}/pdf-pages")
    assert pg_list.status_code == 200
    assert pg_list.json()["page_count"] == 1
    assert len(pg_list.json()["pages"]) == 1

    pg1 = client.get(f"/api/resumes/{rid}/pdf-page/1")
    assert pg1.status_code == 200
    assert pg1.headers.get("content-type", "").startswith("image/png")
    assert pg1.content.startswith(b"\x89PNG")

    app.dependency_overrides.clear()


def test_dubai_finance_detection_emiratisation_and_scoring():
    # 1. Junior Market Analyst - Dubai, UAE -> high-match Dubai finance/trading role
    res_cob = score_and_analyze_job(
        title="Commercial Graduate Scheme, Junior Market Analyst",
        company_name="Cobblestone Energy",
        company_industry="Quantitative Finance & Trading",
        company_prestige=91,
        department="Trading & Analytics",
        location_raw="Dubai, UAE",
        employment_type_raw="Full-time",
        desc_text="Graduate role in Dubai focused on energy trading, commodity markets, Python, SQL, statistical modeling, and quantitative market analysis. 0-1 years experience.",
        salary_raw_hint="",
        profile=DEFAULT_CANDIDATE_PROFILE,
        company_policy="dubai_finance_hub",
    )
    assert res_cob["is_dubai_uae"] is True
    assert res_cob["is_dubai_finance"] is True
    assert res_cob["dubai_role_category"] in {"Trading, Quant & Markets", "Business & Strategy Analyst"}
    assert res_cob["is_emiratisation_only"] is False
    assert res_cob["match_score"] >= 75

    # 2. Multi-city location containing Dubai -> Trading, Quant & Markets
    res_qube = score_and_analyze_job(
        title="2027 - Internship, Quantitative Research and Trading",
        company_name="Qube Research & Technologies",
        company_industry="Quantitative Finance & Trading",
        company_prestige=96,
        department="Quant Trading",
        location_raw="Aarhus, Budapest, Dubai, London, Paris, Zurich",
        employment_type_raw="Internship",
        desc_text="Quantitative trading and algorithmic research internship for 2027 students. Python, C++, probability.",
        salary_raw_hint="",
        profile=DEFAULT_CANDIDATE_PROFILE,
        company_policy="global_india_sponsor",
    )
    assert res_qube["is_dubai_uae"] is True
    assert res_qube["is_dubai_finance"] is True
    assert res_qube["dubai_role_category"] == "Trading, Quant & Markets"
    assert res_qube["is_emiratisation_only"] is False

    # 3. Emiratisation-only role in Dubai -> flagged & marked likely_ineligible
    res_emir = score_and_analyze_job(
        title="Service Analyst (UAE Nationals Only) - DUBAI",
        company_name="Citi",
        company_industry="Finance & Investment Banking",
        company_prestige=95,
        department="Operations",
        location_raw="Dubai, United Arab Emirates",
        employment_type_raw="Full-time",
        desc_text="Open exclusively to Emirati nationals under UAE Emiratisation initiative. Financial services operations.",
        salary_raw_hint="",
        profile=DEFAULT_CANDIDATE_PROFILE,
        company_policy="india_office",
    )
    assert res_emir["is_dubai_uae"] is True
    assert res_emir["is_emiratisation_only"] is True
    assert res_emir["eligibility_status"] == "likely_ineligible"
    assert res_emir["match_score"] <= 48

    # 4. Non-finance role in Dubai -> is_dubai_uae=True, is_dubai_finance=False
    res_anim = score_and_analyze_job(
        title="Animator Intern",
        company_name="Bybit",
        company_industry="Quantitative Finance & Trading",
        company_prestige=90,
        department="Creative Studio",
        location_raw="Dubai, UAE",
        employment_type_raw="Internship",
        desc_text="Create 2D motion graphics and video animations for social media campaigns.",
        salary_raw_hint="",
        profile=DEFAULT_CANDIDATE_PROFILE,
        company_policy="dubai_finance_hub",
    )
    assert res_anim["is_dubai_uae"] is True
    assert res_anim["is_dubai_finance"] is False


def test_dubai_finance_api_summary_filters_and_live_refresh(test_db):
    from datetime import timedelta
    from app.models import utcnow
    from app.services import monitor as mon_mod

    def override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    comp = test_db.query(Company).filter(Company.hires_from_india_policy == "dubai_finance_hub").first()
    assert comp is not None

    now = utcnow()
    test_db.add_all([
        Job(
            company_id=comp.id,
            external_job_id="DXB-FIN-NEW",
            fingerprint="dxb-fin-new-fp",
            title="Business Analyst - DIFC Markets",
            company_name=comp.name,
            industry="Finance & Investment Banking",
            location_raw="Dubai, UAE",
            country="UAE",
            city="Dubai",
            is_dubai_uae=True,
            is_dubai_finance=True,
            dubai_role_category="Business & Strategy Analyst",
            is_emiratisation_only=False,
            official_apply_url="https://example.com/dxb-fin-new",
            source_name="Greenhouse (test)",
            source_type="official_ats",
            posted_at=now - timedelta(hours=2),
            match_score=86,
            match_tier="EXCELLENT MATCH",
            eligibility_status="potentially_eligible",
            is_active=True,
            is_expired=False,
        ),
        Job(
            company_id=comp.id,
            external_job_id="DXB-FIN-OLD",
            fingerprint="dxb-fin-old-fp",
            title="Financial Analyst - Treasury",
            company_name=comp.name,
            industry="Finance & Investment Banking",
            location_raw="Dubai, UAE",
            country="UAE",
            city="Dubai",
            is_dubai_uae=True,
            is_dubai_finance=True,
            dubai_role_category="Finance, Banking & Valuation",
            is_emiratisation_only=False,
            official_apply_url="https://example.com/dxb-fin-old",
            source_name="Greenhouse (test)",
            source_type="official_ats",
            posted_at=now - timedelta(days=10),
            match_score=91,
            match_tier="EXCELLENT MATCH",
            eligibility_status="potentially_eligible",
            is_active=True,
            is_expired=False,
        ),
        Job(
            company_id=comp.id,
            external_job_id="DXB-EMIR-1",
            fingerprint="dxb-emir-1-fp",
            title="Banking Analyst (Emiratised Role)",
            company_name=comp.name,
            industry="Finance & Investment Banking",
            location_raw="Dubai, UAE",
            country="UAE",
            city="Dubai",
            is_dubai_uae=True,
            is_dubai_finance=True,
            dubai_role_category="Finance, Banking & Valuation",
            is_emiratisation_only=True,
            official_apply_url="https://example.com/dxb-emir",
            source_name="Greenhouse (test)",
            source_type="official_ats",
            posted_at=now - timedelta(hours=1),
            match_score=40,
            match_tier="LOW MATCH",
            eligibility_status="likely_ineligible",
            is_active=True,
            is_expired=False,
        ),
        Job(
            company_id=comp.id,
            external_job_id="DXB-ANIM-1",
            fingerprint="dxb-anim-1-fp",
            title="Animator Intern",
            company_name=comp.name,
            industry="Product Management & Operations",
            location_raw="Dubai, UAE",
            country="UAE",
            city="Dubai",
            is_dubai_uae=True,
            is_dubai_finance=False,
            dubai_role_category="",
            is_emiratisation_only=False,
            official_apply_url="https://example.com/dxb-anim",
            source_name="Greenhouse (test)",
            source_type="official_ats",
            posted_at=now - timedelta(hours=3),
            match_score=50,
            match_tier="LOW MATCH",
            eligibility_status="potentially_eligible",
            is_active=True,
            is_expired=False,
        ),
    ])
    test_db.commit()

    # 1. Grouped API returns ONLY non-Emiratisation Dubai Finance roles sorted newest first
    grp = client.get("/api/jobs/grouped?dubai_finance_only=true&exclude_emiratisation=true&sort_by=newest").json()
    assert grp["total_companies"] == 1
    assert grp["total_jobs"] == 2
    roles = grp["items"][0]["roles"]
    assert [r["external_job_id"] for r in roles] == ["DXB-FIN-NEW", "DXB-FIN-OLD"]

    # 2. Summary endpoint returns accurate breakdown + schedule metadata
    summ = client.get("/api/jobs/dubai-finance/summary").json()
    assert summ["total_dubai_finance_jobs"] == 2
    assert summ["emiratisation_filtered_count"] == 1
    assert summ["total_all_dubai_uae_jobs"] == 3
    assert summ["monitored_dubai_sources"] >= 15
    assert summ["auto_fetch_interval_minutes"] == 20
    assert summ["by_category"]["Business & Strategy Analyst"] == 1
    assert summ["by_category"]["Finance, Banking & Valuation"] == 1

    # 3. Overview metrics exposes dubai_finance_opportunities
    ov = client.get("/api/analytics/overview").json()
    assert ov["dubai_finance_opportunities"] == 2

    # 4. Live refresh scope=dubai_finance ingests Dubai postings without India-policy dropping them
    with mon_mod._REFRESH_LOCK:
        mon_mod._LIVE_REFRESH_STATE["running"] = False
        mon_mod._LIVE_REFRESH_STATE["last_completed_ts"] = 0.0

    class MockDubaiConn:
        def fetch_jobs(self, *_args):
            return ConnectorResult(
                status="success",
                jobs=[
                    RawJobPosting(
                        external_job_id="DXB-LIVE-99",
                        title="Quantitative Trading Analyst - Dubai",
                        official_apply_url="https://example.com/dxb-live-99",
                        location_raw="Dubai, UAE",
                        source_name="mock",
                        posted_at=now,
                        description_text="0-2 years quantitative trading, Python, C++, derivatives.",
                    )
                ],
            )

    with patch("app.services.monitor.get_connector", return_value=MockDubaiConn()):
        ref = client.post("/api/system/refresh-latest?scope=dubai_finance&limit=5&force=true&sync=true")
        assert ref.status_code == 200
        rdata = ref.json()
        assert rdata["ok"] is True
        assert rdata["summary"]["scanned"] == 5
        assert rdata["summary"]["new_jobs"] >= 1

    ingested = test_db.query(Job).filter(Job.external_job_id == "DXB-LIVE-99").first()
    assert ingested is not None
    assert ingested.is_dubai_uae is True
    assert ingested.is_dubai_finance is True

    app.dependency_overrides.clear()


def test_new_dubai_connectors_parsing():
    from app.connectors.goldman_sachs import GoldmanSachsConnector
    from app.connectors.oracle_hcm import OracleHcmConnector
    from app.connectors.public_feeds import PublicFeedConnector
    from app.connectors.workable import WorkableConnector

    class FakeResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    class FakeClient:
        def __init__(self, handler):
            self._handler = handler

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def get(self, url, **_kw):
            return self._handler("GET", url, None)

        def post(self, url, json=None, **_kw):
            return self._handler("POST", url, json)

    # 1. OracleHcmConnector
    def oracle_handler(method, url, _body):
        assert "findReqs;siteNumber=CX_1" in url  # semicolon must NOT be URL-encoded
        if "recruitingCEJobRequisitions" in url:
            return FakeResp(
                200,
                {
                    "items": [
                        {
                            "TotalJobsCount": 1,
                            "requisitionList": [
                                {
                                    "Id": "66282",
                                    "Title": "Associate Director - Group Strategy and M&A",
                                    "PrimaryLocation": "Dubai, United Arab Emirates",
                                    "PostedDate": "2026-12-01",
                                    "ShortDescriptionStr": "Strategy & M&A",
                                }
                            ],
                        }
                    ]
                },
            )
        return FakeResp(
            200,
            {
                "items": [
                    {
                        "ExternalDescriptionStr": "<p>Financial modeling and M&amp;A execution in Dubai.</p>",
                        "ExternalResponsibilitiesStr": "",
                        "ExternalQualificationsStr": "",
                    }
                ]
            },
        )

    with patch("app.connectors.oracle_hcm.build_http_client", return_value=FakeClient(oracle_handler)):
        res = OracleHcmConnector().fetch_jobs(
            "Emirates NBD",
            {"host": "fa-evlo-saasfaprod1.fa.ocs.oraclecloud.com", "site": "CX_1", "keywords": [""]},
            "https://www.emiratesnbd.com/en/careers",
        )
        assert res.status == "success"
        assert len(res.jobs) == 1
        assert res.jobs[0].official_apply_url.endswith("/sites/CX_1/job/66282")
        assert res.jobs[0].posted_at.strftime("%Y-%m-%d") == "2026-12-01"
        assert "Dubai" in res.jobs[0].location_raw

    # 2. GoldmanSachsConnector
    def gs_handler(method, _url, _body):
        assert method == "POST"
        return FakeResp(
            200,
            {
                "data": {
                    "roleSearch": {
                        "totalCount": 1,
                        "items": [
                            {
                                "roleId": "188643_GS_MID_CAREER",
                                "jobTitle": "Private Wealth Management, PWM COO team, Analyst, Dubai",
                                "division": "Asset & Wealth Management",
                                "locations": [{"city": "Dubai", "country": "United Arab Emirates", "state": "Dubai"}],
                                "corporateTitle": "Analyst",
                                "jobFunction": "Finance",
                                "status": "OPEN",
                                "externalSource": {"sourceId": "188643"},
                            }
                        ],
                    }
                }
            },
        )

    with patch("app.connectors.goldman_sachs.build_http_client", return_value=FakeClient(gs_handler)):
        res = GoldmanSachsConnector().fetch_jobs(
            "Goldman Sachs", {"search_terms": ["Dubai"]}, "https://higher.gs.com/results"
        )
        assert res.status == "success"
        assert len(res.jobs) == 1
        assert res.jobs[0].official_apply_url == "https://higher.gs.com/roles/188643"
        assert "Dubai" in res.jobs[0].location_raw

    # 3. WorkableConnector
    def workable_handler(method, url, _body):
        if method == "POST":
            return FakeResp(
                200,
                {
                    "results": [
                        {
                            "shortcode": "ABC123",
                            "title": "Senior Business Analyst",
                            "location": {"city": "Dubai", "region": "Dubai", "country": "United Arab Emirates"},
                            "department": ["Trading Risk"],
                            "type": "full",
                            "published": "2026-12-02T10:00:00Z",
                            "remote": False,
                        }
                    ]
                },
            )
        return FakeResp(200, {"description": "<p>Commodity trading platform in Dubai.</p>"})

    with patch("app.connectors.workable.build_http_client", return_value=FakeClient(workable_handler)):
        res = WorkableConnector().fetch_jobs("OrbicTrade", {"slug": "orbictrade"}, "https://apply.workable.com/orbictrade/")
        assert res.status == "success"
        assert len(res.jobs) == 1
        assert res.jobs[0].official_apply_url == "https://apply.workable.com/orbictrade/j/ABC123/"
        assert "Commodity trading" in res.jobs[0].description_text

    # 4. PublicFeedConnector devglobaljobs_uae
    def dgj_handler(_method, _url, _body):
        return FakeResp(
            200,
            {
                "meta": {"total": 1, "limit": 100, "offset": 0, "hasMore": False},
                "jobs": [
                    {
                        "id": 9991,
                        "title": "Business Insights Analyst",
                        "organization": "Emirates Group",
                        "location": "Dubai, United Arab Emirates",
                        "country": "AE",
                        "category": "analytics",
                        "skillCategory": "data",
                        "jobType": "Full-time",
                        "salary": None,
                        "descriptionExcerpt": "<p>Financial &amp; commercial insights in Dubai.</p>",
                        "postedAt": "2026-12-03T12:00:00Z",
                        "closingDate": None,
                        "url": "https://devglobaljobs.com/jobs/9991",
                    }
                ],
            },
        )

    with patch("app.connectors.public_feeds.build_http_client", return_value=FakeClient(dgj_handler)):
        res = PublicFeedConnector().fetch_jobs(
            "DevGlobalJobs UAE Feed", {"feed": "devglobaljobs_uae", "limit": 100}, "https://devglobaljobs.com/"
        )
        assert res.status == "success"
        assert len(res.jobs) == 1
        assert res.jobs[0].company_name_override == "Emirates Group"
        assert res.jobs[0].official_apply_url == "https://devglobaljobs.com/jobs/9991"


def test_settings_ignores_empty_env_vars(monkeypatch):
    monkeypatch.setenv("SMTP_PORT", "")
    monkeypatch.setenv("SMTP_HOST", "")
    monkeypatch.setenv("EMAIL_TO", "")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
    cfg = Settings(_env_file=None)
    assert cfg.smtp_port == 465
    assert cfg.smtp_host == "smtp.gmail.com"
    assert cfg.email_to == "23b4224@iitb.ac.in"
    assert cfg.database_url == ""
    assert cfg.telegram_bot_token == ""
