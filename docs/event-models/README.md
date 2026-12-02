# STAGE Event Models & Municipal Workflow

STAGE supports three distinct cultural event models (`model_1_commercial`, `model_2_open_talent`, and `model_3_community`), plus a structured Municipal Benefit Intimation workflow for civic venues.

## 1. Model 1 — Fundraising / Ticketed Performance (`model_1_commercial`)

Paid ticketed performances linked to a verified social cause, governed by the standard **70% Cause / 15% Performer / 15% Venue Provider** net distributable revenue allocation (see [Financial System](../financial-system/README.md)).

---

## 2. Model 2 — Open Talent & Showcase Opportunities (`model_2_open_talent`)

Implemented in `backend/app/routers/talent.py`, `frontend/src/app/dashboard/provider/page.tsx`, and `frontend/src/app/dashboard/performer/page.tsx`:
- Venue Providers publish Open Talent showcase opportunities (`MAX_APPLICATIONS_PER_SHOWCASE = 10`).
- Performers browse opportunities, submit applications (`POST /api/talent/opportunities/{id}/apply`), edit or withdraw, and track status history. Duplicate active applications by the same performer are rejected.
- Venue Providers / Organisers / Admins review, shortlist, approve, or reject applications (`PATCH /api/talent/applications/{id}/status`).
- Audience members submit **free RSVPs** (`0` ticket charge, no paid booking or Model 1 revenue split).

```mermaid
flowchart LR
    Provider["Venue Provider"] -->|"1. Publish Open Talent Opportunity"| Opp["Model 2 Showcase Event"]
    Performer["Performer"] -->|"2. Submit Application (max 10/showcase)"| App["Application: submitted"]
    App -->|"3. Host Review"| Review{"Provider / Organiser Decision"}
    Review -->|"Shortlist / Approve"| Approved["approved (Lineup Confirmed)"]
    Review -->|"Decline"| Rejected["rejected"]
    App -->|"Performer Withdraws"| Withdrawn["withdrawn"]
    Audience["Audience"] -->|"4. Free Audience RSVP (No Paid Charge)"| Pass["Free Digital Pass (STG-PASS-*)"]
```

---

## 3. Model 3 — Community Events & Voluntary Donations (`model_3_community`)

Community gatherings and free cultural events with optional voluntary cause donations (`POST /api/causes/{id}/contribute` or event-linked contributions):
- Attendance passes are free (`free pass booking`, never paid ticket revenue).
- Audiences may optionally contribute any voluntary amount toward the linked cause.
- **100%** of voluntary donations are credited directly to the cause (`contributions` + `donation.simulated_transaction` outbox telemetry).

```mermaid
sequenceDiagram
    actor Audience
    participant UI as Discovery / Cause Modal
    participant API as FastAPI (events.py / causes.py)
    participant DB as SQLite (bookings, digital_passes, causes, contributions, event_outbox)

    Audience->>UI: Book Free Community Pass (Model 3)
    UI->>API: POST /api/events/{id}/book (Free Pass, amount = 0)
    API->>DB: Issue free digital pass (no ticket revenue split)
    Audience->>UI: Optional Voluntary Cause Donation
    UI->>API: POST /api/causes/{cause_id}/contribute (amount, event_id)
    API->>DB: Insert contributions row (100% Cause allocation) & increment raised_amount
    API->>DB: Record contribution.recorded & donation.simulated_transaction in event_outbox
    API-->>UI: Voluntary contribution receipt & updated cause progress
```

---

## 4. Municipal Benefit Intimation Workflow & Limitations

Implemented in `backend/app/routers/civic_documents.py`, `backend/app/services/municipal_letter_service.py`, and `frontend/src/components/dashboard/OrganiserImpactFlowCopilot.tsx`:
- Generates structured municipal benefit intimation letters grounded in `CivicAssist` RAG guidelines and authoritative event/allocation records.
- Displays Model 1 allocations as read-only; blocks generation or warns on incomplete legacy allocations unless explicitly corrected when eligible.
- **Role Separation:** Organisers can create, mark `reviewed`, mark `submitted`, and record `acknowledged` receipt references, but **cannot self-approve** (`403` enforced on `approved`/`rejected`); final approval/rejection requires an `admin` role.
- **Current Limitation:** Municipal letters are exported/copied as structured text documents inside the platform; there is no direct e-filing API integration with municipal portals.

```mermaid
stateDiagram-v2
    [*] --> draft: Generate Structured Draft
    draft --> reviewed: Organiser Marks Reviewed
    reviewed --> submitted: Organiser Marks Submitted
    submitted --> acknowledged: Record Municipal Receipt Ref
    acknowledged --> approved: Admin Approves
    acknowledged --> rejected: Admin Rejects
    approved --> [*]
    rejected --> [*]
```
