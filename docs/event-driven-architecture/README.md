# Event-Driven Architecture: Kafka & Redis

STAGE decouples transactional database writes from asynchronous notifications and analytics using a **SQLite Transactional Outbox** relayed to **Apache Kafka (KRaft)**, paired with a **generation-versioned Redis cache** for venue search.

## 1. Kafka Transactional Outbox & Consumers

Implemented in `backend/app/services/outbox.py`, `backend/app/services/outbox_publisher.py`, `backend/app/services/kafka_producer.py`, and `backend/app/services/kafka_consumers.py`:

- **Atomic Outbox Write:** Domain mutations (`events`, `bookings`, `contributions`, `financial_settlements`, `talent_applications`, `pass_checkins`, etc.) write to `event_outbox` inside the same SQLite transaction as the business state change.
- **OutboxPublisher:** Polls pending rows using atomic batch claims (`publisher_id` + lease expiration) and produces to Kafka topic `stage.events` outside SQLite locks. Poison events exceeding max retries transition to `dead_letter`.
- **Environment-Isolated Consumer Groups (`STAGE_ENV`):**
  - `default` / unset: `stage-notifications`, `stage-analytics`
  - `qa`: `stage-notifications-qa`, `stage-analytics-qa`
  - `prod`: `stage-notifications-prod`, `stage-analytics-prod`
- **Durable Idempotency & DLQ:** Consumers check/insert `(consumer_group, event_id)` in `processed_events` inside the local SQLite transaction and commit Kafka offsets only after SQLite commit. Malformed payloads or missing entities are routed to `consumer_dead_letter_events` (e.g., `invalid_payload`, `unknown_event_type`, `missing_entity`) without silent discard.

```mermaid
flowchart LR
    API["FastAPI Routers & Services"] -->|"Single SQLite Transaction"| DB[("SQLite: Domain Tables + event_outbox")]
    DB -->|"Poll Pending Claims"| Pub["OutboxPublisher"]
    Pub -->|"Produce JSON Event"| Kafka[("Kafka Topic: stage.events (3 Partitions)")]
    Pub -->|"Max Attempts Exceeded"| OutboxDLQ["event_outbox (status = dead_letter)"]

    Kafka -->|"Group: stage-notifications[-env]"| Notif["Notification Consumer"]
    Kafka -->|"Group: stage-analytics[-env]"| Anal["Analytics Consumer"]

    Notif -->|"Idempotency Check"| Processed[("processed_events")]
    Anal -->|"Idempotency Check"| Processed
    Notif -->|"Write Alerts"| Notifs[("notifications")]
    Anal -->|"Write Telemetry"| Analytics[("event_analytics")]
    Notif -->|"Validation / Entity Error"| ConsDLQ[("consumer_dead_letter_events")]
    Anal -->|"Validation / Entity Error"| ConsDLQ
```

---

## 2. Redis Venue Search Caching Architecture

Implemented in `backend/app/services/venue_cache.py`:

- **Durable Generation Counter:** `platform_cache_metadata` in SQLite increments a generation counter in the same transaction as venue writes/updates.
- **Versioned Collision-Safe Keys:** Cache keys combine normalized filters (SHA-256 digest), the durable SQLite generation, and Redis key `stage:venues:version` (`SETNX` + immediate read).
- **Graceful Fallback:** Redis timeouts (`1.0s`), connection errors, or malformed JSON fall back transparently to SQLite without interrupting venue discovery.

```mermaid
flowchart TD
    Query["search_stages(city, art_form, min_cap, max_cap)"] --> Gen["Read SQLite Generation (platform_cache_metadata)"]
    Gen --> Key["Build SHA-256 Key (Filters + Generation + Redis Version)"]
    Key --> RedisGet{"Redis GET (1.0s timeout)"}
    RedisGet -->|"Cache Hit (Valid JSON)"| ReturnHit["Return Cached Venues + Increment Hits"]
    RedisGet -->|"Cache Miss / Redis Offline"| SQLiteQuery["Query SQLite stage_venues"]
    SQLiteQuery --> RedisSet["Best-Effort Redis SETEX (TTL = 300s)"]
    RedisSet --> ReturnDB["Return Authoritative Venues"]

    Mutate["Venue Create / Update / Publish"] -->|"Same SQLite Tx"| BumpGen["Increment SQLite Generation + Bump Redis Version"]
```
