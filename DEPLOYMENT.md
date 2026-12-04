# Deployment & 24/7 Always-On Operations Guide

To ensure **Global Career Radar** monitors career pages and sends instant Telegram/Email alerts even when your MacBook is turned off, choose one of the two zero/low-cost cloud setups below.

---

## 1. Set Up Instant Telegram Alerts (2 Minutes)

1. Open Telegram and message **`@BotFather`** → send `/newbot` → copy the HTTP API token (`TELEGRAM_BOT_TOKEN`).
2. Message **`@userinfobot`** → copy your numeric Chat ID (`TELEGRAM_CHAT_ID`).
3. Send `/start` once to your new bot so it can message you.
4. Put both values into `.env` (for local) or your cloud host's environment variables, then click **Test Telegram** inside **Notification Centre**.

## 2. Set Up Gmail SMTP Alerts (2 Minutes)

1. Enable 2-Step Verification on your Google Account.
2. Create an App Password at Google Account → Security → App Passwords.
3. Set `SMTP_USER`, `SMTP_PASSWORD` (the 16-char app password), and `EMAIL_TO=23b4224@iitb.ac.in`.

---

## Option A — Always-On Cloud Hosting (Render / Railway / Docker)

Both `Dockerfile`, `render.yaml`, and `railway.json` are pre-configured at the root of `Apping space stuff/`.

### Deploy on Render (Free / Low-Cost Persistent Web + Postgres)
1. Push `Apping space stuff/` to a private GitHub repository.
2. On [Render](https://render.com), click **New → Blueprint** and select the repo (`render.yaml` provisions both the Docker web service and PostgreSQL database automatically).
3. Fill in `RADAR_ADMIN_PASSWORD`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `SMTP_USER`, `SMTP_PASSWORD` in Render Environment settings.
4. Access your persistent dashboard from any device at `https://<your-service>.onrender.com`.

### Run via Docker Compose (Any VPS / EC2 / Home Server)
```bash
cp .env.example .env
# Edit .env with your secrets
docker compose up -d --build
```

---

## Option B — Zero-Cost Autonomous Cloud Worker (GitHub Actions)

The included workflow [`.github/workflows/career-radar-monitor.yml`](.github/workflows/career-radar-monitor.yml) runs `backend/cli_monitor.py` on GitHub's cloud runners **every 30 minutes**, 24/7, even when your laptop is shut down.

1. Push `Apping space stuff/` to a **private** GitHub repository.
2. Go to **Settings → Secrets and variables → Actions** and add:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
   - `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_TO`
   - Optional: `DATABASE_URL` (e.g., Neon/Supabase free PostgreSQL so both your cloud dashboard and GitHub Actions share the exact same database!).
3. Enable Actions — you will receive instant Telegram alerts within minutes of new vacancies going live.

---

## Option C — Local macOS Auto-Start (LaunchAgent)

If you also want the local server running automatically whenever your MacBook boots:
```bash
./scripts/install_launchagent.sh
```
