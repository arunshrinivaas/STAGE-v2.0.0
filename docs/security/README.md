# Security, RBAC & UCG Architecture

## 1. Authentication & Password Hashing
- **Password Storage:** `bcrypt` hashing (`backend/app/services/auth.py`).
- **Session Tokens:** Bearer tokens persisted in `user_sessions` with expiry validation (`get_current_user`).
- **Role-Based Access Control (RBAC):** FastAPI dependencies (`require_role([...])`) enforce role boundaries across all protected endpoints (`audience`, `performer`, `provider`, `organiser`, `admin`), returning `403 Forbidden` on unauthorized cross-role actions (e.g., audience creating events, performers viewing organiser bookings, organisers self-approving municipal letters).

## 2. Cryptographic Pass Verification
- Digital passes (`STG-PASS-*`) are signed with **HMAC-SHA256** (`sign_token(token, booking_code, event_id)`) and verified in constant time via `hmac.compare_digest` (`backend/app/services/pass_service.py`).

## 3. Unified Context Gateway (UCG) & Local Daemon Architecture

Verified against `backend/app/ucg/`, `backend/app/routers/ucg.py`, `backend/app/agents/local_operator/`, `backend/app/services/booking_productivity.py`, and `backend/daemon/`:

- **Pairing & Device Auth:** Authenticated users generate a 5-minute single-use 6-digit pairing code (`POST /api/ucg/pair/request`). The local daemon (`stage_daemon.py`) exchanges it (`POST /api/ucg/pair/confirm`) for a high-entropy `stg_dev_*` token stored as a SHA-256 hash in `user_devices` (stored locally in macOS Keychain with `0600` file fallback).
- **Outbound Authenticated WebSocket:** The daemon initiates an outbound WebSocket to `/api/ucg/ws` and registers in `ucg_gateway`.
- **Containment & Adapters:** Filesystem access is strictly read-only (`allow_read=1, allow_mutate=0`) and confined to `~/STAGE_Workspace` by `SecuritySandbox` (blocking `..` traversal, symlink escapes, hidden dot-files, and credential patterns). Native macOS Calendar, Reminders, and Notes adapters execute parameterized `/usr/bin/osascript` calls (with in-memory mock mode on non-macOS hosts).
- **Preview & Single-Use Approval:** Mutating booking-sync operations require an explicit preview (`POST /api/ucg/productivity/preview`) issuing a single-use `appr-*` token bound to a SHA-256 action digest (`ucg_approval_tokens`), followed by `POST /api/ucg/productivity/execute` with idempotency tracking in `ucg_audit_ledger`.

```mermaid
flowchart TD
    User["Authenticated User (Web UI / API)"] -->|"1. Request 6-digit Pairing Code"| PairAPI["/api/ucg/pair/request"]
    Daemon["Local Daemon (stage_daemon.py)"] -->|"2. Exchange Code -> SHA-256 Hashed Token"| ConfirmAPI["/api/ucg/pair/confirm"]
    ConfirmAPI --> DevDB[("user_devices + device_adapter_permissions")]

    Daemon -->|"3. Outbound Authenticated WebSocket"| WS["/api/ucg/ws -> ucg_gateway (Device Registry)"]

    subgraph ReadOnlyFS["Read-Only Workspace Inspection"]
        UCGTools["local_status / local_search / local_read"] -->|"Check allow_read"| PermCheck["verify_device_permission"]
        PermCheck --> WS
        WS -->|"RPC"| FSSandbox["SecuritySandbox + SandboxedFilesystemAdapter (~/STAGE_Workspace only)"]
    end

    subgraph MutateSync["Approval-Gated Native Productivity Sync"]
        Preview["/api/ucg/productivity/preview"] -->|"Issue Single-Use appr-* Token + SHA-256 Digest"| ApprovalDB[("ucg_approval_tokens")]
        Execute["/api/ucg/productivity/execute"] -->|"Consume Token + Check allow_mutate"| WS
        WS -->|"Parameterized osascript"| Native["macOS Calendar / Reminders / Notes Adapters"]
        Execute --> Audit[("ucg_audit_ledger")]
    end
```

> **Security Audit Note:** A read-only audit of UCG identified that the `/api/ucg/tools/{status,search,read}` proxy endpoints in `backend/app/routers/ucg.py` and `local_operator/tools.py` currently lack user-scoped authentication/ownership checks and fall back to the first connected device in `ucg_gateway._devices` when `user_id` is omitted. See the UCG security audit report for remediation details.

## 4. Simulated Payment Boundary
- All booking payments, refunds, and Model 3 donations are **simulated** locally for functional and accounting verification. No real card data, PCI scope, or live payment gateway credentials exist in this repository.

---

## Related Documentation
- [System & Application Architecture](../architecture/README.md)
- [Multi-Agent Architecture & LocalOperator](../ai-agents/README.md)
- [REST API Surface](../api/README.md)
