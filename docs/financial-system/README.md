# Financial System & Model 1 Settlement Lifecycle

STAGE implements deterministic cent-level financial accounting in `backend/app/services/financial_settlement.py` using Python `Decimal` arithmetic (`ROUND_HALF_UP`, `0.01` quantizer) and immutable ledger snapshots.

> **Payment Processing Notice:** Ticket payments and refunds in this release are **simulated** inside the platform for end-to-end verification. No live payment gateway (e.g., Razorpay, Stripe, Cashfree) is connected.

## 1. Authoritative Model 1 Allocation Rule

Every newly created Model 1 (`model_1_commercial`) event automatically receives the platform standard split applied to **Net Distributable Revenue** (gross ticket proceeds minus refunds and approved deductions):

- **Cause / Public Benefit:** `70%` (`DEFAULT_CAUSE_PCT = 70.0`)
- **Performer:** `15%` (`DEFAULT_PERFORMER_PCT = 15.0`)
- **Venue Provider:** `15%` (`DEFAULT_VENUE_PCT = 15.0`)
- **Platform Fee:** `0%`
- **Statutory Reserve:** `0%`

Legacy events with incomplete allocations (for example, an older `80%` cause-only record) are **never** silently overwritten:
- **Unpublished/draft with 0 bookings, contributions, and settlements:** Organiser can explicitly apply `70/15/15` via `POST /api/events/{event_id}/apply-standard-allocation` after confirmation.
- **Published or financially active legacy events:** Protected; self-service modification is rejected (`400`).

---

## 2. Model 1 Booking, Digital Pass & Settlement Lifecycle

```mermaid
sequenceDiagram
    actor Audience
    participant API as FastAPI (events.py / passes.py)
    participant PassSvc as pass_service.py
    participant SettleSvc as financial_settlement.py
    participant DB as SQLite (bookings, digital_passes, settlements, outbox)

    Audience->>API: POST /api/events/{id}/book (Simulated Payment, ticket_count = N)
    API->>DB: BEGIN IMMEDIATE capacity check & decrement available_seats
    API->>PassSvc: issue_digital_passes_for_booking(N)
    PassSvc->>DB: Insert N unique HMAC-SHA256 signed passes (STG-PASS-*)
    API->>SettleSvc: Record Model 1 settlement on Net Distributable Revenue (70/15/15)
    SettleSvc->>DB: Insert financial_settlements, settlement_allocations, settlement_ledger, contributions
    API->>DB: Record booking.created, settlement.*, payment.simulated_transaction in event_outbox
    API-->>Audience: Booking confirmation + N verifiable digital passes

    Note over Audience,DB: Event Completion or Cancellation & Settlement Reversal
    Audience->>API: POST /api/bookings/{booking_id}/cancel (or Event Cancellation)
    API->>DB: Restore seats, mark passes cancelled, record simulated refund
    API->>SettleSvc: Reverse settlement & append reversal ledger entries
    SettleSvc->>DB: Update settlement status = reversed + record settlement.reversed in outbox
```

---

## Related Documentation
- [Event Models & Municipal Workflow](../event-models/README.md)
- [Event-Driven Architecture (Kafka Outbox)](../event-driven-architecture/README.md)
- [Database Schema & Migrations](../database/README.md)

---

## 3. Multi-Attendee Digital Passes

Implemented in `backend/app/services/pass_service.py` and `backend/app/routers/passes.py`:
- Purchasing `N` tickets issues `N` distinct `digital_passes` rows (`STG-PASS-*`), each with an independent `verification_token` and HMAC-SHA256 signature (`sign_token(token, booking_code, event_id)`).
- Verification (`/api/passes/verify`) uses constant-time `hmac.compare_digest` and tracks individual pass check-ins (`pass_checkins`) without double-admitting already checked-in passes.
