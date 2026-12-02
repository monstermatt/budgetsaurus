# Monarch Money + Gemini Household Budget Analyst (MVP)

A shared household budgetary analysis web application integrating **Monarch Money (via MCP)** and **Google Gemini** for collaborative financial check-ins between spouses.

## Key Features

- **Shared Check-In Threads:** All conversation threads are visible to both partners with clear sender badges (who asked each question and when), allowing either spouse to start or continue a budget discussion with Gemini.
- **Shared Pinned Action Board:** One-click **"Pin to Action Board"** on any Gemini insight or message, plus manual action items with checkboxes and completion attribution.
- **4 Customizable One-Click Preset Analyses:**
  1. **Weekly Pace Check** — Month-to-date spending velocity vs. time elapsed.
  2. **Overspent Categories & Drivers** — Top over-budget categories and the specific transactions driving them.
  3. **Unusual / One-Off Transactions** — Non-recurring spikes, duplicate charges, or new subscriptions.
  4. **Monthly Rollup & Action Items** — Cashflow summary (income, expenses, savings rate) and 3 concrete household action items.
- **Editable Household Financial Context:** Shared system prompt panel to store household rules (e.g., excluding upcoming Boston relocation costs from normal monthly run-rate, target savings rate, category notes).
- **Strictly Read-Only Monarch MCP Bridge + TTL Cache:** Filters Monarch MCP tools to an explicit read-only allowlist (`get_budgets`, `get_transactions`, `get_cashflow`, `get_accounts`, `get_recurring_transactions`, `get_categories`) and caches tool responses for 10 minutes (with a manual **Refresh Monarch Data** button in the UI).
- **Google OAuth 2-Email Allowlist:** Secured via NextAuth Google sign-in and backend email allowlist verification.

---

## Architecture

- **Backend (`/backend`):** Python 3.11+, FastAPI, SQLAlchemy (SQLite by default, PostgreSQL ready), `google-genai` SDK, `mcp` Python SDK client + `cachetools` TTL cache.
- **Frontend (`/frontend`):** Next.js 14 (App Router), TypeScript, Tailwind CSS, NextAuth.js (Google Provider), Lucide icons.

---

## Quick Start (Local Development)

### 1. Configure Environment Variables

Copy `.env.example` to `.env` in the root directory (and configure `/backend/.env` and `/frontend/.env.local` if running outside Docker):

```bash
cp .env.example .env
```

Edit `.env` with:
- `GEMINI_API_KEY`: Your Google AI Studio API key.
- `ALLOWED_EMAILS`: Comma-separated list of your email and your spouse's email (e.g., `matt@example.com,spouse@example.com`).
- `MONARCH_MCP_COMMAND` / `MONARCH_SESSION_TOKEN`: Your Monarch MCP server command and session token.
- `GOOGLE_CLIENT_ID` & `GOOGLE_CLIENT_SECRET`: Google Cloud OAuth 2.0 Web Client credentials.
- `NEXTAUTH_SECRET`: A random 32-byte secret (`openssl rand -base64 32`).

### 2. Run with Docker Compose (Recommended for Cloud / Lightsail)

```bash
docker compose up --build
```

- Frontend: `http://localhost:3000`
- Backend API & Docs: `http://localhost:8000/docs`

### 3. Run Locally Without Docker

**Backend:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```
# budgetsaurus
