# Planned Production Deployment Architecture (Blueprint)

> **Status Notice:** The infrastructure described below is a **planned production blueprint** (documented in `STAGE_PHASE_6_PRODUCTION_DEPLOYMENT_BLUEPRINT.md`). PostgreSQL, Cloud Run, Memorystore, and live payment gateways are **not yet provisioned or implemented** in this repository.

## 1. Target Production Architecture (GCP `asia-south1`)

```mermaid
flowchart TD
    Users["Public & Role Users"] -->|"HTTPS"| LB["Cloud Load Balancer + Cloud Armor WAF"]
    LB --> Web["Cloud Run: stage-web (Next.js Standalone)"]
    LB --> API["Cloud Run: stage-api (FastAPI Stateless Workers)"]

    API -->|"PgBouncer / Auth Proxy"| PG[("Cloud SQL for PostgreSQL + pgvector")]
    API -->|"TLS + AUTH"| Redis[("Memorystore for Redis")]
    API -->|"GCS SDK"| GCS[("Cloud Storage: PDFs & Media")]
    API -->|"IAM"| Secrets["GCP Secret Manager (GEMINI_API_KEY, Signing Keys)"]

    Worker["Cloud Run Worker: stage-worker (OutboxPublisher + StageConsumerManager)"] --> PG
    Worker -->|"SASL_SSL"| Kafka[("Managed Kafka / Confluent Cloud (stage.events)")]
    API -->|"Atomic Outbox Write"| PG
```

---

## 2. Production Prerequisites (Not Yet Implemented)

1. **Database Migration (SQLite -> PostgreSQL):** Convert SQLite DDL and `BEGIN IMMEDIATE` / `INSERT OR IGNORE` semantics to PostgreSQL (`NUMERIC(14,2)`, `TIMESTAMPTZ`, `SELECT ... FOR UPDATE SKIP LOCKED`) with Alembic migrations and ETL preserving historical `stage.db` settlements.
2. **Worker Extraction:** Separate `OutboxPublisher` and `StageConsumerManager` into a dedicated `stage-worker` process so horizontally scaled API containers do not duplicate outbox polling.
3. **Vector Store Consolidation:** Migrate local ChromaDB (`backend/data/chroma_db/`) into PostgreSQL `pgvector` (or a persistent volume) for stateless Cloud Run containers.
4. **Live Payment Gateway:** Replace simulated payment/refund handlers with a real gateway (e.g., Razorpay/Cashfree) using server-side webhook signature verification and idempotent settlement triggers.
5. **Object Storage & Secrets:** Move municipal document exports to GCS/S3 and store `GEMINI_API_KEY`, pass HMAC secrets, and DB credentials in Secret Manager.
