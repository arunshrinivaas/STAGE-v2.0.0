# Database Schema, Migrations & Isolation

STAGE uses **SQLite** in WAL mode (`backend/stage.db` for local development) with 35 tables managed through idempotent startup initialization and versioned schema migrations (`backend/app/migrations/m001_*.py` through `m008_*.py`, tracked in `schema_migrations`).

## 1. Core Entity Relationships

```mermaid
erDiagram
    users ||--o{ events : "organises"
    users ||--o{ stage_venues : "provides"
    users ||--o{ bookings : "books"
    users ||--o{ performer_talent_applications : "applies"
    stage_venues ||--o{ events : "hosts"
    causes ||--o{ events : "benefits_from"
    causes ||--o{ contributions : "receives"
    events ||--o{ bookings : "has"
    events ||--o{ digital_passes : "issues"
    events ||--o{ financial_settlements : "settles"
    events ||--o{ performer_talent_applications : "receives"
    events ||--o{ municipal_intimation_documents : "documents"
    bookings ||--o{ digital_passes : "generates_1_per_attendee"
    financial_settlements ||--o{ settlement_allocations : "snapshots"
    financial_settlements ||--o{ settlement_ledger : "records"
    digital_passes ||--o{ pass_checkins : "logs_entry"
```

---

## 2. Schema Migrations (`backend/app/migrations/`)

| Migration | Scope |
| :--- | :--- |
| `m001_slice1_discriminators` | Event model & ticketing type discriminators |
| `m002_unified_listing_foundation` | Unified listing, ownership, and status foundations |
| `m003_security_and_notification_isolation` | User session isolation and per-user notification read state |
| `m004_booking_ownership_and_cancellation` | Booking user ownership and cancellation/refund columns |
| `m005_cause_lifecycle_and_history` | Cause lifecycle statuses and `cause_change_history` |
| `m006_performer_and_venue_lifecycle` | Talent applications, venue lifecycle, and `event_change_history` |
| `m007_outbox_reliability_and_dlq` | Outbox claim leases, redrive history, and `consumer_dead_letter_events` |
| `m008_consumer_observability_and_analytics` | Consumer observability and `event_analytics` |

---

## 3. Test Database Isolation Guard

Implemented in `backend/app/database.py` (Phase 5.6):
- When `STAGE_TEST_MODE=1` or running under test runners, `get_db()` **requires an explicit `DATABASE_PATH`** and refuses to connect to `backend/stage.db`, preventing automated tests from ever mutating local development or historical data.
