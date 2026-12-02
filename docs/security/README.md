# Security, Authentication & RBAC

## 1. Authentication & Password Hashing
- **Password Storage:** `bcrypt` hashing (`backend/app/services/auth.py`).
- **Session Tokens:** Bearer tokens persisted in `user_sessions` with expiry validation (`get_current_user`).
- **Role-Based Access Control (RBAC):** FastAPI dependencies (`require_role([...])`) enforce role boundaries across all protected endpoints (`audience`, `performer`, `provider`, `organiser`, `admin`), returning `403 Forbidden` on unauthorized cross-role actions (e.g., audience creating events, performers viewing organiser bookings, organisers self-approving municipal letters).

## 2. Cryptographic Pass Verification
- Digital passes (`STG-PASS-*`) are signed with **HMAC-SHA256** (`sign_token(token, booking_code, event_id)`) and verified in constant time via `hmac.compare_digest` (`backend/app/services/pass_service.py`).

## 3. Unified Context Gateway (UCG) Boundaries
- `local_operator` / `backend/app/ucg/` restricts local file inspection strictly to `~/STAGE_Workspace`.
- Path traversal outside the workspace, `.env` files, private keys, and credentials are blocked.
- Write/sync actions require single-use approval tokens (`ucg_approval_tokens`) and are recorded in `ucg_audit_ledger`.

## 4. Simulated Payment Boundary
- All booking payments, refunds, and Model 3 donations are **simulated** locally for functional and accounting verification. No real card data, PCI scope, or live payment gateway credentials exist in this repository.
