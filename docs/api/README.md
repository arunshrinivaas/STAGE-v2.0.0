# STAGE REST API Surface

The FastAPI backend (`backend/app/main.py`) exposes domain routers under `/api/*` with Bearer token authentication (`backend/app/services/auth.py`). Interactive OpenAPI documentation is available locally at `http://localhost:8000/docs` when running the backend.

## Router Inventory

| Router File | Prefix / Scope | Key Capabilities |
| :--- | :--- | :--- |
| `auth.py` | `/api/auth` | Login, registration, session validation, role-scoped demo switch |
| `events.py` | `/api/events` | Event CRUD, Model 1 `70/15/15` defaults, `apply-standard-allocation`, booking & cancellation |
| `events_stats.py` | `/api/events` | Event capacity and aggregate booking telemetry |
| `venues.py` | `/api/venues` | Venue registration, availability updates, publish/unpublish, Redis-cached search |
| `causes.py` | `/api/causes` | Campaign creation, lifecycle updates, voluntary Model 3 donations |
| `requests.py` | `/api/requests` | Performer-to-venue pitch submissions, host review notes, withdrawals |
| `talent.py` | `/api/talent` | Model 2 Open Talent opportunity listing, performer applications, host status reviews |
| `passes.py` | `/api/passes` | Digital pass retrieval, HMAC token verification (`/api/passes/verify`), check-in |
| `settlements.py` | `/api/settlements` | Model 1 settlement summaries, allocation snapshots, ledger inspection |
| `civic_documents.py` | `/api/civic/intimation-letters` | Structured municipal letter generation, edits, status transitions |
| `notifications.py` | `/api/notifications` | Per-user notification feed, mark read, outbox/consumer telemetry |
| `reminders.py` | `/api/reminders` | User event reminders |
| `ai.py` | `/api/ai` | ADK multi-agent chat (`/api/ai/chat`) and SSE streaming (`/api/ai/stream`) |
| `ucg.py` | `/api/ucg` | Unified Context Gateway device registration, permissions, approval tokens, audit ledger |
| `help.py` | `/api/help` | Platform FAQ & operational guidance |
| `users.py` | `/api/users` | Authenticated profile & user settings |
