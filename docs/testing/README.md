# Testing, QA Isolation & Release Status

## 1. Database Isolation Guard
Automated backend tests must target an explicit temporary SQLite path via `DATABASE_PATH` (e.g., `/tmp/stage_qa_unit.db`). `backend/app/database.py` fails immediately if test mode attempts to fall back to `backend/stage.db`.

## 2. Running Backend Suites

```bash
cd backend
DATABASE_PATH=/tmp/stage_qa_unit.db .venv/bin/python -m unittest test_model1_allocation_defaults.py -v
DATABASE_PATH=/tmp/stage_qa_unit.db .venv/bin/python -m unittest test_phase5_6_pass_and_db_isolation.py test_phase5_8_hardening.py test_phase5_9_event_contracts.py -v
```

## 3. Running Frontend Typecheck, Build & Playwright E2E

```bash
cd frontend
npx tsc --noEmit
NEXT_DIST_DIR=.next-qa NEXT_PUBLIC_API_URL=http://localhost:8001 npm run build
./node_modules/.bin/playwright test e2e/phase5_3_acceptance.spec.ts e2e/legacy_allocation_correction.spec.ts --reporter=list
```

---

## 4. Release Status Summary (Verified through Phase 5.9)

| Area | Status | Notes |
| :--- | :--- | :--- |
| **5 Role Workspaces & RBAC** | Implemented & Tested | Verified across backend unittest & Playwright E2E |
| **Model 1 (`70/15/15`) Settlement & Reversal** | Implemented & Tested | Deterministic `Decimal` arithmetic; payments are **simulated** |
| **Model 2 Open Talent** | Implemented & Tested | Opportunity publishing, applications, review, free RSVP |
| **Model 3 Community & Donations** | Implemented & Tested | `100%` voluntary donations; payments are **simulated** |
| **Multi-Attendee Digital Passes** | Implemented & Tested | 1 HMAC-SHA256 pass per attendee + check-in |
| **Municipal Intimation & Legacy Allocation UI** | Implemented & Tested | RAG-grounded drafts, 3-case legacy handling; manual export (no municipal portal API) |
| **Kafka Outbox & Isolated Consumer Groups** | Implemented & Tested | `STAGE_ENV` consumer groups, idempotent `processed_events`, DLQ |
| **Redis Venue Search Cache** | Implemented & Tested | Durable SQLite generation counter + fallback |
| **Google ADK Multi-Agent & MCP Venue Server** | Implemented & Tested | `stage_orchestrator` + 4 specialists + deterministic offline fallback |
| **PostgreSQL & Cloud Run Deployment** | Planned Only | Documented in [Deployment Blueprint](../../STAGE_PHASE_6_PRODUCTION_DEPLOYMENT_BLUEPRINT.md) |
