# STAGE System & Application Architecture

This document describes the verified architecture of **STAGE v2.0.0** (`v1.0.0-rc1` baseline through Phase 5.9).

## 1. Application Architecture (Synchronous vs. Asynchronous Flows)

Verified against `frontend/src/`, `backend/app/main.py`, `backend/app/routers/`, `backend/app/services/`, and `backend/app/database.py`:

- **Synchronous Request Path:** Browser → Next.js 16 (`StageStoreContext` + typed `services/api.ts`) → FastAPI (`app.main`) → Auth & RBAC (`auth.py`) → Domain Routers → Business Services (Financial Settlement, Digital Passes, Municipal Documentation, Redis Venue Cache, Google ADK `AgentService`, ChromaDB RAG, stdio MCP Venue Server, UCG Gateway) → SQLite (`stage.db`, WAL mode).
- **Asynchronous Event Processing:** Domain transactions write atomically to `event_outbox` in SQLite; the background `OutboxPublisher` relays events to Apache Kafka (`stage.events`), where `StageConsumerManager` (`stage-notifications[-env]` and `stage-analytics[-env]`) processes them idempotently back into SQLite.

```mermaid
flowchart TD
    subgraph SyncClient["Frontend (Next.js 16 + React 19)"]
        Browser["Browser (Role Workspaces & Discovery)"] --> Store["StageStoreContext"]
        Store --> ApiClient["Typed API Client (services/api.ts)"]
    end

    ApiClient -->|"Synchronous HTTPS / JSON + Bearer Auth"| FastAPI["FastAPI Backend (backend/app/main.py)"]

    subgraph SyncAPI["Synchronous Request Layer"]
        FastAPI --> Auth["Auth & RBAC (bcrypt, sessions, require_role)"]
        Auth --> Routers["Domain Routers (events, venues, causes, talent, requests, passes, settlements, civic_documents, ai, ucg)"]
        Routers --> Biz["Business Services: Financial Settlement, Digital Passes, Municipal Docs"]
        Routers --> Cache["Redis Venue Cache (venue_cache.py)"]
        Routers --> AgentSvc["Google ADK AgentService (agent_service.py)"]
        AgentSvc --> Chroma[("ChromaDB RAG (all-MiniLM-L6-v2)")]
        AgentSvc -->|"stdio MCP"| MCP["MCP Venue Server (stage-venue-server)"]
        Routers --> UCG["UCG Gateway (ucg_gateway)"]
        AgentSvc --> UCG
        UCG <-->|"Outbound Authenticated WebSocket"| Daemon["Local Daemon (stage_daemon.py)"]
    end

    Biz -->|"ACID SQLite Transaction"| SQLite[("SQLite (stage.db + Migrations m001-m008)")]
    Cache -.->|"Fallback on Miss/Outage"| SQLite
    MCP --> SQLite
    MCP --> Cache

    subgraph AsyncEvents["Asynchronous Event-Driven Layer"]
        SQLite -->|"Atomic Write: event_outbox"| Pub["OutboxPublisher (Background Thread)"]
        Pub -->|"Produce"| Kafka[("Apache Kafka KRaft: stage.events")]
        Kafka -->|"stage-notifications[-env]"| NotifCons["Notification Consumer"]
        Kafka -->|"stage-analytics[-env]"| AnalCons["Analytics Consumer"]
        NotifCons -->|"Idempotent Write (processed_events)"| SQLite
        AnalCons -->|"Idempotent Write (processed_events)"| SQLite
    end
```

---

## 2. Frontend & Backend Module Map

- **Frontend (`frontend/src/`):** App Router pages under `app/` (`/`, `/login`, `/help`, `/verify-pass`, `/dashboard/{audience,performer,provider,organiser,command,demo}/`), shared state in `context/StageStoreContext.tsx`, typed REST client in `services/api.ts`, and domain components under `components/`.
- **Backend (`backend/app/`):** FastAPI routers in `routers/`, Pydantic v2 schemas in `schemas/`, business services in `services/`, ADK multi-agent ensemble in `agents/`, stdio MCP server in `mcp_server/`, UCG gateway/security in `ucg/`, and schema migrations in `migrations/`.

---

## Related Documentation

- [Multi-Agent Architecture, RAG & MCP](../ai-agents/README.md)
- [Event-Driven Architecture (Kafka & Redis)](../event-driven-architecture/README.md)
- [Financial System & Model 1 Settlement](../financial-system/README.md)
- [Event Models & Municipal Workflow](../event-models/README.md)
- [Database Schema & Migrations](../database/README.md)
- [Security, RBAC & UCG Architecture](../security/README.md)
- [Planned Production Deployment Blueprint](../deployment/README.md)
