# STAGE System & Application Architecture

This document describes the verified architecture of **STAGE v2.0.0** (`v1.0.0-rc1` baseline through Phase 5.9).

## 1. Overall System Architecture

STAGE is structured as a modular full-stack platform with a Next.js App Router frontend, a FastAPI backend, an embedded Google ADK multi-agent ensemble, a local stdio MCP server, Redis caching, ChromaDB semantic RAG, and an Apache Kafka transactional outbox pipeline backed by SQLite.

```mermaid
flowchart TD
    Client["Browser Client (5 Role Workspaces + Public Discovery)"] -->|"HTTPS / REST + Bearer Token"| Frontend["Next.js 16 + React 19 Frontend"]
    Frontend -->|"JSON REST API (/api/*)"| Backend["FastAPI + Uvicorn Backend"]

    subgraph DataLayer["Authoritative Storage & Caching"]
        Backend -->|"Transactional SQL (WAL)"| SQLite[("SQLite Database (stage.db)")]
        Backend -->|"Venue Search Cache + Version"| Redis[("Redis Cache")]
        SQLite -.->|"Fallback on Redis Miss/Outage"| Backend
    end

    subgraph AgentLayer["Autonomous Multi-Agent & RAG Layer"]
        Backend -->|"AgentService"| Orchestrator["Google ADK: stage_orchestrator (Gemini 2.5)"]
        Orchestrator --> StageMatch["stage_match"]
        Orchestrator --> CivicAssist["civic_assist"]
        Orchestrator --> ImpactFlow["impact_flow"]
        Orchestrator --> LocalOp["local_operator"]
        StageMatch -->|"stdio MCP"| MCP["MCP Venue Server (stage-venue-server)"]
        MCP --> SQLite
        MCP --> Redis
        CivicAssist -->|"Cosine Similarity"| Chroma[("ChromaDB + all-MiniLM-L6-v2")]
        LocalOp -->|"UCG Approval + Path Guard"| UCG["Unified Context Gateway (~/STAGE_Workspace)"]
    end

    subgraph EventLayer["Event-Driven Outbox & Consumers"]
        SQLite -->|"Atomic Write: event_outbox"| OutboxPub["OutboxPublisher (Background Thread)"]
        OutboxPub -->|"Produce"| Kafka[("Kafka KRaft: stage.events")]
        Kafka -->|"stage-notifications[-env]"| NotifCons["Notification Consumer"]
        Kafka -->|"stage-analytics[-env]"| AnalCons["Analytics Consumer"]
        NotifCons --> SQLite
        AnalCons --> SQLite
    end
```

---

## 2. Frontend & Backend Architecture

- **Frontend (`frontend/`):** Next.js `16.4.6` (App Router), React `19.3.0`, TypeScript, Tailwind CSS `4.3.3`. Central state is managed via `StageStoreContext` (`frontend/src/context/StageStoreContext.tsx`) and typed REST calls in `frontend/src/services/api.ts`. Role dashboards live under `frontend/src/app/dashboard/{audience,performer,provider,organiser,command,demo}/`.
- **Backend (`backend/app/`):** FastAPI `0.165.0` with domain routers (`auth`, `events`, `events_stats`, `venues`, `causes`, `requests`, `talent`, `passes`, `settlements`, `civic_documents`, `notifications`, `reminders`, `ai`, `ucg`, `help`, `users`), Pydantic v2 schemas (`backend/app/schemas/`), and deterministic service modules (`backend/app/services/`).

```mermaid
flowchart LR
    subgraph NextApp["Next.js 16 App Router (frontend/src/)"]
        Pages["Role Dashboards & Discovery Pages"] --> Store["StageStoreContext"]
        Components["Modals, Copilot, AI Assistant, Cards"] --> Store
        Store --> ApiClient["services/api.ts (Bearer Auth Client)"]
    end

    ApiClient -->|"HTTP JSON"| FastAPI["FastAPI App (backend/app/main.py)"]

    subgraph Routers["Domain Routers (backend/app/routers/)"]
        R1["auth, users, help"]
        R2["events, venues, causes, talent, requests"]
        R3["passes, settlements, civic_documents"]
        R4["ai, ucg, notifications, reminders"]
    end

    subgraph Services["Business Services (backend/app/services/)"]
        S1["auth.py (bcrypt + sessions)"]
        S2["financial_settlement.py (Decimal 70/15/15)"]
        S3["pass_service.py (HMAC-SHA256 passes)"]
        S4["municipal_letter_service.py"]
        S5["venue_cache.py + outbox.py + kafka_consumers.py"]
        S6["agent_service.py (ADK + MCP)"]
    end

    FastAPI --> Routers
    Routers --> Services
    Services --> DB[("SQLite + Migrations (m001-m008)")]
```

---

## 3. Existing Legacy Architecture Notes

Earlier design and audit documents are preserved in `docs/STAGE_MILESTONE_0_SOURCE_AUDIT.md`, `docs/STAGE_MILESTONE_1_ARCHITECTURE.md`, and `docs/ARCHITECTURE.md`.
