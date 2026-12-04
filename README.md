# Global Career Radar

**Personal AI-Powered Global Job Discovery, Eligibility Intelligence & Instant Notification Platform**
Tailored for **Vaibhav Bunke** (IIT Bombay B.Tech Environmental Science & Engineering '27 • AI & Data Science Minor • CFA Level I Candidate).

---

## What Is Built & Verified

- **707 Global & Indian Employers** across Finance & IB, Quantitative Trading & Hedge Funds, Consulting & Strategy, Product & Technology, Fintech, and AI & Business — cross-referenced with your existing IIT Bombay >25 LPA Whistler targets and CRM referral database.
- **94 Live Official ATS Connectors** (`Greenhouse`, `Lever`, `Ashby`, `SmartRecruiters`, `Workday CXS`, plus `Remotive` & `Arbeitnow` secondary feeds). Every listing preserves its direct official application URL (`Apply Now`) and transparent source attribution.
- **AI Relevance, Resume Matching & Global Eligibility Engine**:
  - Configurable **6-dimension weighted scoring** (25% Career Interest, 25% Fresher/Experience Eligibility, 15% Academic Fit, 15% Skills/TF-IDF Resume Fit, 15% Geography & Work Authorization, 5% Compensation & Prestige).
  - Evaluates **"Associate" / "Consultant" / "Specialist" / "Executive"** titles by actual experience requirements rather than rejecting on title alone.
  - Classifies international roles strictly into `Confirmed Eligible`, `Potentially Eligible (Verify)`, or `Likely Ineligible` with transparent reasons and skill-gap lists.
  - Supports uploading your custom `.pdf`, `.txt`, or `.tex` resume in **Settings** to re-score all active jobs immediately.
- **Real-Time Multi-Channel Notifications**:
  - In-App Notification Centre with Server-Sent Events (SSE) live push
  - Instant Telegram Bot alerts (P0/P1 formatted cards with direct Apply button)
  - SMTP/Gmail immediate P0 alerts, daily digests, and Weekly Intelligence Reports
  - Browser Desktop Push Notifications
- **Premium Bloomberg × Linear × Notion Dashboard** (`frontend/`):
  - All 16 sidebar sections (Overview, Live Job Feed with Natural-Language Search + 15 filters, 7 Vertical Views, International Opportunities, Saved Jobs, Application Tracker with 10-stage Kanban + Table view, Company Watchlist with CRM referrals, Notification Centre, Analytics + Weekly Career Intelligence Report, and Settings + Monitoring Health).

---

## Quick Start (Local)

1. **Copy environment template** (optional — works immediately with SQLite WAL out of the box; add Telegram/SMTP tokens for remote alerts):
   ```bash
   cp .env.example .env
   ```

2. **Start the full-stack platform**:
   ```bash
   ./scripts/start_radar.sh
   ```
   Open **http://127.0.0.1:8000**
   Default login: `vaibhav` / `career-radar-2027` (change anytime in `.env` or Settings).

3. **Stop or backup**:
   ```bash
   ./scripts/stop_radar.sh
   ./scripts/backup_db.sh
   ```

4. **CLI Manual Scan / Maintenance**:
   ```bash
   backend/.venv/bin/python backend/cli_monitor.py --seed --scan-priority high --maintenance
   ```

---

## Honest Disclosure on Portal Coverage

- **94 employers** use structured public ATS APIs (Greenhouse, Lever, Ashby, SmartRecruiters, Workday CXS) or public JSON feeds and are scanned automatically with full job descriptions and official URLs.
- Major firms whose portals use anti-bot challenges, login walls, or proprietary JS-only endpoints (e.g., Goldman Sachs, Citadel, McKinsey, BCG, Bain) are indexed in the Company Watchlist with their verified official career URLs (`monitoring_status = portal_link_only`) rather than bypassing anti-bot protections or fabricating listings.
