# Multi-Agent Architecture, RAG & MCP Integration

STAGE embeds an autonomous multi-agent ensemble built with the **Google Agent Development Kit (ADK `2.15.0`)** and **Gemini (`gemini-2.5-flash` / `gemini-2.5-pro`)**, with deterministic offline fallbacks when `GEMINI_API_KEY` is absent or unavailable.

## 1. Multi-Agent Architecture (`stage_orchestrator`)

Defined in `backend/app/agents/orchestrator.py`, `stage_orchestrator` delegates tasks to four specialist ADK sub-agents:

1. **`stage_match`** (`backend/app/agents/stage_match/`): Venue discovery, deterministic compatibility scoring, and technical rider alignment.
2. **`civic_assist`** (`backend/app/agents/civic_assist/`): Regulatory compliance evaluation, acoustic curfew checks, and structured municipal intimation drafting grounded in ChromaDB RAG.
3. **`impact_flow`** (`backend/app/agents/impact_flow/`): Social impact campaign queries, contribution ledger inspection, and Model 1 (`70/15/15`) / Model 3 (`100%` donation) allocation calculations.
4. **`local_operator`** (`backend/app/agents/local_operator/`): Local workspace inspection (`~/STAGE_Workspace`) and booking sync via the Unified Context Gateway (UCG).

```mermaid
flowchart TD
    API["/api/ai/chat & /api/ai/stream"] --> Service["AgentService (agent_service.py)"]
    Service -->|"ADK Runner + 20s Timeout"| Orch["stage_orchestrator (LlmAgent)"]

    Orch -->|"Venue Discovery & Scoring"| SM["stage_match"]
    Orch -->|"Compliance & Municipal Drafts"| CA["civic_assist"]
    Orch -->|"Campaigns & 70/15/15 Splits"| IF["impact_flow"]
    Orch -->|"Authorized Local Files"| LO["local_operator"]

    SM -->|"McpToolset (stdio)"| MCP["stage-venue-server"]
    SM -->|"Direct Tool Fallback"| DB[("SQLite / Redis")]
    CA -->|"Semantic Search"| RAG["CivicAssist RAG (ChromaDB)"]
    IF -->|"Decimal Ledger Queries"| DB
    LO -->|"Path Containment + Approval"| UCG["UCG Gateway (~/STAGE_Workspace)"]
```

---

## 2. StageMatch Workflow

`stage_match` evaluates candidate venues against artist capacity, art form, neighborhood/city, and acoustic constraints using deterministic scoring tools (`calculate_stage_match_score`, `search_stages`, `get_stage_details`).

```mermaid
sequenceDiagram
    actor Performer
    participant UI as Performer Dashboard / AI Assistant
    participant Orch as stage_orchestrator
    participant SM as stage_match Agent
    participant MCP as MCP Venue Server
    participant Cache as Redis / SQLite

    Performer->>UI: Request venue match (city, art form, headcount)
    UI->>Orch: POST /api/ai/chat
    Orch->>SM: Delegate venue discovery
    SM->>MCP: search_stages(city, art_form, min_capacity)
    MCP->>Cache: Check venue_cache (or query SQLite)
    Cache-->>MCP: Matching stage records
    MCP-->>SM: Candidate venues + host policies
    SM->>SM: Compute deterministic match score & rider fit
    SM-->>Orch: Ranked recommendations + gaps
    Orch-->>UI: Structured venue recommendation
```

---

## 3. CivicAssist Semantic RAG Workflow

Implemented in `backend/app/agents/civic_assist/rag.py`, CivicAssist uses **ChromaDB (`1.5.9`)** with `PersistentClient` (`backend/data/chroma_db/`) and local **`sentence-transformers/all-MiniLM-L6-v2`** embeddings (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`).

- **Corpus:** JSON regulatory documents in `backend/data/civic_guidelines/`.
- **Retrieval:** Section-aware chunking with cosine similarity (`hnsw:space: cosine`) and metadata filtering.
- **Safety Threshold:** `DEFAULT_SIMILARITY_THRESHOLD = 0.30`; if retrieval confidence falls below threshold, CivicAssist returns explicit insufficient-evidence guidance rather than fabricating municipal rules.

```mermaid
flowchart LR
    Docs["Civic Guidelines JSON (backend/data/civic_guidelines/)"] -->|"Section-Aware Chunking"| Embed["all-MiniLM-L6-v2 (Offline Local Weights)"]
    Embed -->|"Cosine Index"| Chroma[("ChromaDB Collection: civic_guidelines_semantic")]

    Query["Organiser / Performer Regulatory Query"] -->|"Embed Query"| EmbedQ["Query Vector"]
    EmbedQ -->|"Top-K Similarity + Metadata Filter"| Chroma
    Chroma --> Threshold{"Max Similarity >= 0.30?"}
    Threshold -->|"Yes"| Context["Grounded Citations + Draft Checklist"]
    Threshold -->|"No"| Insufficient["Explicit Insufficient-Evidence Response"]
    Context --> CA["civic_assist Agent / Municipal Service"]
```

---

## 4. ImpactFlow Allocation Workflow

`impact_flow` (`backend/app/agents/impact_flow/tools.py`) inspects Model 1 (`70/15/15`), Model 3 (`100%` voluntary donations), and `settlement_ledger` records without modifying historical allocations.

```mermaid
flowchart TD
    Req["ImpactFlow Query (Event / Cause / Allocation)"] --> CheckModel{"Event Model?"}
    CheckModel -->|"model_1_commercial"| M1Check{"Allocation Complete?"}
    M1Check -->|"Valid 70/15/15"| M1Calc["Read Authoritative Split: 70% Cause / 15% Performer / 15% Venue (Net Revenue)"]
    M1Check -->|"Incomplete Legacy"| Protect["Flag Incomplete Allocation (No Silent Overwrite)"]
    CheckModel -->|"model_3_community"| M3Calc["Voluntary Donations: 100% to Cause"]
    CheckModel -->|"model_2_open_talent"| M2Info["Free / Showcase Model (No Ticket Revenue Split)"]
    M1Calc --> Ledger["Read settlement_ledger & contributions"]
    M3Calc --> Ledger
    Ledger --> Report["Structured Transparency Breakdown"]
```

---

## 5. MCP Integration Architecture

`backend/app/mcp_server/venue_server.py` implements an in-process **Model Context Protocol (MCP)** stdio server (`stage-venue-server`) launched by `AgentService.initialize()` via `McpToolset`. Diagnostic logs are routed strictly to `stderr` so stdio JSON-RPC frames remain uncorrupted.

**Exposed Read-Only MCP Tools:**
- `search_stages(city, art_form, min_capacity, max_capacity)`
- `get_stage_details(venue_id)`

```mermaid
flowchart LR
    Agent["stage_match ADK Agent"] -->|"McpToolset (StdioClientSession)"| Proc["Subprocess: python -m backend.app.mcp_server.venue_server"]
    Proc -->|"Tool: search_stages"| Tools["app.agents.stage_match.tools"]
    Proc -->|"Tool: get_stage_details"| Tools
    Tools -->|"Read-Through Cache"| Redis[("Redis (stage:venues:*)")]
    Tools -->|"Authoritative Fallback"| SQLite[("SQLite: stage_venues")]
    Proc -.->|"Diagnostics Only"| Stderr["stderr"]
```

> **Unified Context Gateway (UCG):** Local device operations (`local_operator`) are separate from the venue MCP server and enforce strict containment inside `~/STAGE_Workspace` with single-use approval tokens (`ucg_approval_tokens`) and audit logging (`ucg_audit_ledger`).
