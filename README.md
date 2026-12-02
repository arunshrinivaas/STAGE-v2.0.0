# STAGE — Autonomous Agentic Cultural Platform

**Where talent meets purpose.**

STAGE is a full-stack, event-driven cultural platform that connects **performers**, **venue providers**, **audiences**, **social-impact organisers**, and **platform administrators** to coordinate live performances, transparent ticket-backed cause funding, open talent showcases, and municipal compliance workflows.

> **Release Status:** Verified Release Candidate through **Phase 5.9** (isolated QA acceptance, Kafka consumer isolation, deterministic `70/15/15` settlements, and legacy Model 1 allocation UI). Ticket payments and refunds are **simulated**; PostgreSQL and GCP Cloud Run infrastructure are **planned** (see [Deployment Blueprint](docs/deployment/README.md)).

---

## Table of Contents

1. [Problem Statement & Vision](#problem-statement--vision)
2. [Platform Overview & Roles](#platform-overview--roles)
3. [Three Event Models](#three-event-models)
4. [System Architecture](#system-architecture)
5. [Technology Stack & Rationale](#technology-stack--rationale)
6. [Architecture & Documentation Index](#architecture--documentation-index)
6. [Multi-Agent System, RAG & MCP](#multi-agent-system-rag--mcp)
7. [Event-Driven Architecture & Caching](#event-driven-architecture--caching)
8. [Financial Allocation Rules & Simulated Payments](#financial-allocation-rules--simulated-payments)
9. [Security & RBAC](#security--rbac)
10. [Local Installation & Running Services](#local-installation--running-services)
11. [Environment Variables](#environment-variables)
12. [Testing Instructions](#testing-instructions)
13. [Screenshots](#screenshots)
14. [Roadmap & Known Limitations](#roadmap--known-limitations)

---

## Problem Statement & Vision

Independent artists struggle to discover acoustically suitable, fairly priced venues; venue hosts lack streamlined technical vetting and talent pipelines; community causes lack transparent, verifiable event fundraising; and organisers face fragmented municipal compliance rules.

STAGE unifies these workflows into a single platform where:
- **Multi-agent AI** (Google ADK + Gemini) assists with venue matching, municipal compliance drafting, financial transparency, and authorized local workspace inspection.
- **Immutable ledger accounting** enforces deterministic revenue splits (`70% Cause / 15% Performer / 15% Venue Provider`) on ticketed fundraising events.
- **Transactional outbox streaming** (SQLite + Apache Kafka) keeps notifications and analytics decoupled, idempotent, and auditable.

---

## Platform Overview & Roles

STAGE coordinates five primary platform roles plus public event discovery through the **STAGE Web Application (Next.js 16 + React 19)** backed by **FastAPI**:

```mermaid
flowchart LR
    subgraph WebApp["STAGE Web App (Next.js 16 + React 19)"]
        Discovery["Public Discovery (/)"]
        Audience["Audience"]
        Performer["Performer"]
        Provider["Venue Provider"]
        Organiser["Organiser"]
        Admin["Admin"]
    end

    subgraph Models["Three Event Models"]
        M1["Model 1: Paid Fundraising (Simulated Pay, 70/15/15 Split)"]
        M2["Model 2: Open Talent (Calls, Applications, Free RSVP)"]
        M3["Model 3: Community (Free Entry, 100% Cause Donations)"]
    end

    API["FastAPI Backend (/api/*)"]

    Discovery --> API
    Organiser -->|"Launch & manage"| M1
    Organiser -->|"Launch & manage"| M3
    Provider -->|"Host venues & talent calls"| M2
    Performer -->|"Pitch venues & apply"| M2
    Audience -->|"Book paid passes"| M1
    Audience -->|"Free RSVP"| M2
    Audience -->|"Free pass & donate"| M3
    Admin -->|"Oversight & municipal approval"| API
    M1 --> API
    M2 --> API
    M3 --> API
```

| Role | Workspace Route | Core Capabilities |
| :--- | :--- | :--- |
| **Audience** | `/dashboard/audience` | Discover events, book multi-attendee passes (`STG-PASS-*`), RSVP to free showcases, make voluntary Model 3 donations, manage reminders |
| **Performer** | `/dashboard/performer` | Discover stages, submit/edit/withdraw venue pitches, browse and apply to Model 2 Open Talent opportunities |
| **Venue Provider** | `/dashboard/provider` | Register and publish venues, review/approve/return artist pitches, publish and review Model 2 Open Talent showcases |
| **Organiser** | `/dashboard/organiser` | Launch Model 1/2/3 events, steward causes, generate RAG-grounded Municipal Benefit Intimation drafts, inspect settlement ledgers |
| **Admin** | `/dashboard/command` | Cross-role oversight, AI Command Centre trace inspection, final municipal document approval/rejection |
| **Demo Sandbox** | `/dashboard/demo` | Quick persona switcher for local demonstration (disabled/scoped by auth configuration) |

---

## Three Event Models

1. **Model 1 — Fundraising / Ticketed Performance (`model_1_commercial`):** Paid ticketed events linked to a verified cause with automatic `70% Cause / 15% Performer / 15% Venue Provider` net distributable revenue allocation, multi-attendee HMAC-signed digital passes, and full settlement reversal on cancellation.
2. **Model 2 — Open Talent & Showcase (`model_2_open_talent`):** Venue-hosted open calls where performers submit applications (up to 10 per showcase), hosts shortlist/approve talent, and audiences RSVP for free passes.
3. **Model 3 — Community Events & Voluntary Donations (`model_3_community`):** Free community gatherings with optional voluntary cause contributions where `100%` of donations go directly to the cause.

---

## System Architecture

STAGE separates **synchronous HTTP/API request handling** (`-->`) from **asynchronous Kafka event delivery** (`-.->`). Currently, persistence runs on local SQLite (WAL mode) with simulated payment/refund flows; PostgreSQL, GCP Cloud Run, and live payment gateways are planned blueprint targets rather than active integrations.

```mermaid
flowchart TB
    subgraph TopRow["Synchronous Web & API Flow"]
        direction LR
        subgraph A["A. Presentation"]
            Browser["Browser"] --> NextApp["Next.js 16 / React 19"] --> Store["StageStoreContext"] --> ApiClient["Typed API Client"]
        end

        subgraph B["B. API & Application"]
            FastAPI["FastAPI"] --> Auth["Auth & RBAC"] --> Routers["Domain Routers"] --> Services["Business Services"]
        end

        ApiClient -->|"Sync HTTPS/REST"| FastAPI
    end

    subgraph MidRow["Data, Caching & Async Events"]
        direction LR
        subgraph C["C. Data & Event Processing"]
            Redis[("Redis Venue Cache")]
            SQLite[("SQLite (WAL)")]
            Outbox[("event_outbox")]
            Pub["OutboxPublisher"]
            Kafka[("Kafka: stage.events")]
            NotifCons["Notification Consumer"]
            AnalCons["Analytics Consumer"]
            SQLite -->|"Atomic Write"| Outbox
            Outbox -.->|"Async Relay"| Pub -.->|"Produce"| Kafka
            Kafka -.->|"Async"| NotifCons -.-> SQLite
            Kafka -.->|"Async"| AnalCons -.-> SQLite
        end
    end

    subgraph BotRow["Agentic Intelligence & Local Integration"]
        direction LR
        subgraph D["D. Agentic Intelligence"]
            AgentSvc["ADK AgentService"] --> Orch["STAGE Orchestrator"]
            Orch --> SM["StageMatch"] --> MCP["MCP Venue Server"]
            Orch --> CA["CivicAssist"] --> Chroma[("ChromaDB RAG")]
            Orch --> IF["ImpactFlow"]
            Orch --> LO["LocalOperator"]
        end

        subgraph E["E. Local Integration"]
            UCGGw["UCG Gateway"] <-->|"Auth WS"| WS["WebSocket"] <--> Daemon["Local STAGE Daemon"] --> Adapters["Scoped Local Adapters"]
        end

        LO --> UCGGw
    end

    Services -->|"ACID SQL"| SQLite
    Services -->|"Read-Through"| Redis
    Services -->|"Invoke"| AgentSvc
    Services -->|"Preview/Sync"| UCGGw
    MCP --> SQLite
    MCP --> Redis
    IF --> SQLite
```

> **Implementation Notes:** UCG local filesystem inspection is sandboxed to `~/STAGE_Workspace` and native macOS Calendar/Reminders/Notes mutations require single-use approval tokens (`appr-*`); note that `/api/ucg/tools/{status,search,read}` proxy routes currently lack user-scoped auth checks (see [Security & UCG Architecture](docs/security/README.md)).

---

## Technology Stack & Rationale

| Technology | What It Does | Where Used | Why Selected |
| :--- | :--- | :--- | :--- |
| **Next.js 16, React 19, TypeScript** | App Router UI, SSR/static routing, typed client state | `frontend/` | Fast developer iteration, typed API integration, clean role-based dashboard routing |
| **FastAPI & Python 3.12** | Async REST API, Pydantic v2 validation, OpenAPI docs | `backend/app/` | High-throughput typed Python backend compatible with Google ADK, ChromaDB, and `Decimal` accounting |
| **Google ADK & Gemini (`2.5-flash` / `2.5-pro`)** | Hierarchical multi-agent orchestration (`stage_orchestrator`) | `backend/app/agents/` | Native sub-agent delegation, bounded timeouts, and seamless fallback to offline deterministic tools |
| **ChromaDB & `sentence-transformers` (`all-MiniLM-L6-v2`)** | Persistent local vector store & offline semantic embeddings | `backend/app/agents/civic_assist/rag.py` | Zero-network local RAG retrieval with cosine similarity thresholding (`0.30`) for municipal rules |
| **Model Context Protocol (MCP)** | Stdio JSON-RPC tool server (`stage-venue-server`) | `backend/app/mcp_server/venue_server.py` | Standardized read-only tool interface (`search_stages`, `get_stage_details`) without duplicating queries |
| **SQLite (Local) & PostgreSQL (Planned Target)** | Authoritative relational store (35 tables, WAL mode) | `backend/app/database.py`, `migrations/` | Zero-setup transactional ACID storage locally; planned migration to Cloud SQL PostgreSQL for multi-replica prod |
| **Redis** | Venue search result caching with durable generation keys | `backend/app/services/venue_cache.py` | Sub-millisecond read-through caching with safe SQLite fallback on cache outage |
| **Apache Kafka (KRaft) & `confluent-kafka`** | At-least-once domain event streaming (`stage.events`) | `backend/app/services/outbox*.py`, `kafka_consumers.py` | Decouples notifications and analytics via transactional outbox, idempotency, and DLQ tracking |
| **Playwright** | End-to-end multi-role browser automation | `frontend/e2e/` | Verifies real UI + API + DB flows across all five user roles |
| **Docker & GCP (Planned)** | Target containerization & Cloud Run / Cloud SQL / Memorystore | `docs/deployment/README.md` | Documented production blueprint (`asia-south1`); **not yet provisioned** |

---

## Architecture & Documentation Index

Full technical specifications and **15 Mermaid architecture & lifecycle diagrams** live in `docs/`:

| Document | Contents & Mermaid Diagrams |
| :--- | :--- |
| [System & App Architecture](docs/architecture/README.md) | Overall System Architecture, Frontend/Backend Architecture |
| [AI Agents, RAG & MCP](docs/ai-agents/README.md) | Multi-Agent Architecture, StageMatch Workflow, CivicAssist RAG Workflow, ImpactFlow Allocation Workflow, MCP Integration Architecture |
| [Event-Driven Architecture](docs/event-driven-architecture/README.md) | Kafka Transactional Outbox & Consumers, Redis Caching Architecture |
| [Financial System](docs/financial-system/README.md) | Model 1 Booking & `70/15/15` Settlement Lifecycle, Multi-Attendee Digital Passes |
| [Event Models & Municipal](docs/event-models/README.md) | Model 2 Open Talent Lifecycle, Model 3 Donation Lifecycle, Municipal Documentation Lifecycle & Limitations |
| [Database & Migrations](docs/database/README.md) | Database ER Diagram, Migrations (`m001`–`m008`), Test DB Isolation Guard |
| [REST API Surface](docs/api/README.md) | Complete FastAPI router inventory |
| [Security & RBAC](docs/security/README.md) | `bcrypt`, Bearer sessions, RBAC, HMAC pass signing, UCG workspace containment |
| [Testing & Release Status](docs/testing/README.md) | Backend & Playwright commands, Phase 5.9 verification matrix |
| [Production Deployment Blueprint](docs/deployment/README.md) | Planned GCP `asia-south1` Production Architecture & prerequisites |

---

## Multi-Agent System, RAG & MCP

- **Orchestrator:** `stage_orchestrator` delegates to `stage_match`, `civic_assist`, `impact_flow`, and `local_operator` (`backend/app/agents/orchestrator.py`).
- **CivicAssist RAG:** Indexes `backend/data/civic_guidelines/*.json` into `backend/data/chroma_db/` using `all-MiniLM-L6-v2` and returns explicit insufficient-evidence responses when similarity is below `0.30`.
- **MCP Venue Server:** Exposes `search_stages` and `get_stage_details` over stdio transport via `McpToolset`.

---

## Event-Driven Architecture & Caching

- **Transactional Outbox:** Mutations write to `event_outbox` inside the same SQLite transaction, relayed by `OutboxPublisher` to Kafka topic `stage.events` (3 partitions).
- **Isolated Consumers:** `StageConsumerManager` runs `stage-notifications[-env]` and `stage-analytics[-env]` (scoped by `STAGE_ENV`), recording `(consumer_group, event_id)` in `processed_events` and routing malformed events to `consumer_dead_letter_events`.
- **Redis Cache:** `venue_cache.py` pairs SHA-256 filter keys with a SQLite generation counter (`platform_cache_metadata`) and `stage:venues:version`, falling back to SQLite if Redis is offline.

---

## Financial Allocation Rules & Simulated Payments

- **Model 1 Standard Split:** `70%` Cause / `15%` Performer / `15%` Venue Provider / `0%` Platform Fee on Net Distributable Revenue, computed with `Decimal` (`ROUND_HALF_UP`).
- **Legacy Protection:** Incomplete legacy Model 1 events are never silently overwritten; only unpublished events with zero bookings/contributions/settlements can be explicitly updated to `70/15/15` via `POST /api/events/{event_id}/apply-standard-allocation`.
- **Simulated Payments:** All payment charges, refunds, and Model 3 contributions are simulated locally; no live payment gateway is integrated.

---

## Security & RBAC

- `bcrypt` password hashing and Bearer session tokens (`user_sessions`).
- Route-level `require_role(...)` enforcement across all 5 roles.
- HMAC-SHA256 signed digital passes (`STG-PASS-*`) with constant-time verification.
- Unified Context Gateway (UCG) path containment to `~/STAGE_Workspace` with single-use approval tokens.

---

## Local Installation & Running Services

### Prerequisites
- Python `3.12+`
- Node.js `20+` & npm
- Optional for full infrastructure mode: Redis (`6379`) and Apache Kafka KRaft (`9092`)

### 1. Backend Setup & Run

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit backend/.env (set GEMINI_API_KEY if using live Gemini; otherwise offline fallback runs)
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend Setup & Run

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Open `http://localhost:3000` (API OpenAPI docs at `http://localhost:8000/docs`).

---

## Environment Variables

See [backend/.env.example](backend/.env.example) and [frontend/.env.example](frontend/.env.example):
- **Backend:** `GEMINI_API_KEY`, `STAGE_AI_MODEL`, `DATABASE_PATH`, `REDIS_URL`, `VENUE_CACHE_TTL_SECONDS`, `STAGE_ENV`, `KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_TOPIC`, `KAFKA_ENABLED`, `CORS_ORIGINS`, `FRONTEND_URL`.
- **Frontend:** `NEXT_PUBLIC_API_URL` (defaults to `http://localhost:8000`).

---

## Testing Instructions

Run backend tests against an isolated temporary database (`DATABASE_PATH` is required in test mode):

```bash
cd backend
DATABASE_PATH=/tmp/stage_qa_unit.db .venv/bin/python -m unittest test_model1_allocation_defaults.py test_phase5_6_pass_and_db_isolation.py test_phase5_8_hardening.py test_phase5_9_event_contracts.py -v
```

Run frontend typecheck, build, and Playwright E2E tests (against isolated QA servers on `:3001` / `:8001`):

```bash
cd frontend
npx tsc --noEmit
./node_modules/.bin/playwright test e2e/phase5_3_acceptance.spec.ts e2e/legacy_allocation_correction.spec.ts --reporter=list
```

---

## Screenshots

> Add UI screenshots under `docs/assets/` (e.g., `audience-discovery.png`, `organiser-municipal-copilot.png`, `performer-open-talent.png`, `ai-command-centre.png`) when publishing visual release notes.

---

## Roadmap & Known Limitations

- **Simulated Payments:** Razorpay/Cashfree/Stripe live checkout and webhook settlement triggers are not yet integrated.
- **Database Scaling:** Local runtime uses single-writer SQLite; production multi-replica scaling requires migrating to PostgreSQL (`docs/deployment/README.md`).
- **Municipal E-Filing:** Intimation letters are drafted and tracked through `draft -> reviewed -> submitted -> acknowledged -> approved/rejected` inside STAGE, with manual text/document export rather than direct government portal submission.
- **Cloud Infrastructure:** Dockerfiles/Terraform/Cloud Run deployment manifests are planned in the deployment blueprint and not yet provisioned.
