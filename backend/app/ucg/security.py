"""Security, cryptographic token management, and permission verification for UCG."""
import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, Tuple
from app.database import get_db

PAIRING_EXPIRY_SECONDS = 300  # 5 minutes TTL

def hash_device_token(raw_token: str) -> str:
    """Compute deterministic SHA-256 hash of raw device token for secure storage."""
    if not raw_token:
        raise ValueError("Token cannot be empty")
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()

def generate_device_token() -> str:
    """Generate high-entropy cryptographically random device credentials."""
    return f"stg_dev_{secrets.token_urlsafe(32)}"

def generate_pairing_code() -> str:
    """Generate a high-entropy 6-digit numeric single-use pairing code."""
    return f"{secrets.randbelow(900000) + 100000}"

def create_pairing_code_for_user(
    user_id: str,
    device_name: str,
    platform: str = "darwin",
) -> Tuple[str, str, int]:
    """Generate a short-lived, single-use pairing code bound to an authenticated user account.

    Returns:
        (pairing_code, expires_at_iso, expires_in_seconds)
    """
    pairing_code = generate_pairing_code()
    now_utc = datetime.now(timezone.utc)
    expires_at = now_utc + timedelta(seconds=PAIRING_EXPIRY_SECONDS)
    expires_at_iso = expires_at.strftime("%Y-%m-%d %H:%M:%S")

    device_id = f"dev-{secrets.token_hex(6)}"
    placeholder_hash = f"pending_pair_{secrets.token_hex(16)}"

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO user_devices (
            id, user_id, device_name, platform, device_token_hash,
            pairing_code, pairing_expires_at, is_active
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0);
        """, (
            device_id,
            user_id,
            device_name,
            platform,
            placeholder_hash,
            pairing_code,
            expires_at_iso,
        ))

    return pairing_code, expires_at_iso, PAIRING_EXPIRY_SECONDS

def confirm_pairing_code(
    pairing_code: str,
    device_name: str,
    platform: str = "darwin",
    os_version: Optional[str] = None,
    architecture: Optional[str] = None,
    daemon_version: Optional[str] = None,
    capabilities: Optional[Dict[str, Any]] = None,
) -> Optional[Tuple[str, str, str]]:
    """Validate single-use pairing code and generate permanent device credentials.

    Returns:
        (device_id, user_id, raw_device_token) if successful, None otherwise.
    """
    clean_code = (pairing_code or "").strip()
    if not clean_code:
        return None

    caps_json = json.dumps(capabilities) if capabilities else None

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT id, user_id, pairing_expires_at, is_active
        FROM user_devices
        WHERE pairing_code = ? AND pairing_expires_at > CURRENT_TIMESTAMP;
        """, (clean_code,))
        row = cursor.fetchone()
        if not row:
            return None

        device_id = row["id"]
        user_id = row["user_id"]

        # Generate fresh permanent token
        raw_token = generate_device_token()
        token_hash = hash_device_token(raw_token)

        # Consume single-use code immediately and activate device
        cursor.execute("""
        UPDATE user_devices
        SET device_name = ?,
            platform = ?,
            os_version = ?,
            architecture = ?,
            daemon_version = ?,
            capabilities_json = ?,
            device_token_hash = ?,
            pairing_code = NULL,
            pairing_expires_at = NULL,
            is_active = 1,
            last_connected_at = CURRENT_TIMESTAMP
        WHERE id = ?;
        """, (device_name, platform, os_version, architecture, daemon_version or "2.0.0", caps_json, token_hash, device_id))

        # Seed default adapter permissions
        # Filesystem: read-only by default
        cursor.execute("""
        INSERT OR REPLACE INTO device_adapter_permissions (
            device_id, adapter_name, allow_read, allow_mutate, scoped_root_path
        ) VALUES (?, 'filesystem', 1, 0, '~/STAGE_Workspace');
        """, (device_id,))

        # Native Productivity Adapters: Read allowed by default, Mutate enabled for user-approved productivity
        for adapter in ["calendar", "reminders", "notes"]:
            cursor.execute("""
            INSERT OR REPLACE INTO device_adapter_permissions (
                device_id, adapter_name, allow_read, allow_mutate, scoped_root_path
            ) VALUES (?, ?, 1, 1, NULL);
            """, (device_id, adapter))

        return device_id, user_id, raw_token

def authenticate_device_token(raw_token: str) -> Optional[Dict[str, Any]]:
    """Authenticate incoming connection via SHA-256 token hash lookup.

    Enforces active device state and prevents cross-user device access.
    """
    if not raw_token or not raw_token.strip():
        return None

    token_hash = hash_device_token(raw_token)

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT d.id, d.user_id, d.device_name, d.platform, d.is_active,
               u.name as user_name, u.email as user_email
        FROM user_devices d
        JOIN users u ON d.user_id = u.id
        WHERE d.device_token_hash = ? AND d.is_active = 1;
        """, (token_hash,))
        row = cursor.fetchone()
        if not row:
            return None

        # Update last connected timestamp
        cursor.execute("""
        UPDATE user_devices
        SET last_connected_at = CURRENT_TIMESTAMP
        WHERE id = ?;
        """, (row["id"],))

        return {
            "device_id": row["id"],
            "user_id": row["user_id"],
            "device_name": row["device_name"],
            "platform": row["platform"],
            "user_name": row["user_name"],
            "user_email": row["user_email"],
        }

def verify_device_permission(
    device_id: str,
    adapter_name: str,
    require_mutate: bool = False,
) -> bool:
    """Enforce per-device permissions on every request before dispatching to adapter."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT allow_read, allow_mutate
        FROM device_adapter_permissions
        WHERE device_id = ? AND adapter_name = ?;
        """, (device_id, adapter_name))
        row = cursor.fetchone()
        if not row:
            return False

        if require_mutate:
            return bool(row["allow_mutate"])
        return bool(row["allow_read"])

def get_device_info_for_user(device_id: str, user_id: str, active_only: bool = True) -> Optional[Dict[str, Any]]:
    """Retrieve device metadata and permissions, strictly bound to authenticated user."""
    with get_db() as conn:
        cursor = conn.cursor()
        query = """
        SELECT id, user_id, device_name, platform, os_version, architecture,
               daemon_version, capabilities_json, is_active, last_connected_at, created_at
        FROM user_devices
        WHERE id = ? AND user_id = ?
        """
        if active_only:
            query += " AND is_active = 1"
        cursor.execute(query + ";", (device_id, user_id))
        row = cursor.fetchone()
        if not row:
            return None

        cursor.execute("""
        SELECT adapter_name, allow_read, allow_mutate, scoped_root_path
        FROM device_adapter_permissions
        WHERE device_id = ?;
        """, (device_id,))
        perms = {r["adapter_name"]: dict(r) for r in cursor.fetchall()}

        caps = None
        if row["capabilities_json"]:
            try:
                caps = json.loads(row["capabilities_json"])
            except Exception:
                pass

        return {
            "id": row["id"],
            "user_id": row["user_id"],
            "device_name": row["device_name"],
            "platform": row["platform"],
            "os_version": row["os_version"],
            "architecture": row["architecture"],
            "daemon_version": row["daemon_version"],
            "capabilities": caps,
            "is_active": bool(row["is_active"]),
            "last_connected_at": str(row["last_connected_at"]) if row["last_connected_at"] else None,
            "created_at": str(row["created_at"]),
            "permissions": perms,
        }

def revoke_device(device_id: str, user_id: str) -> bool:
    """Revoke device authorization immediately. Fail closed on ownership mismatch."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        UPDATE user_devices
        SET is_active = 0,
            device_token_hash = 'revoked_' || id || '_' || CURRENT_TIMESTAMP
        WHERE id = ? AND user_id = ?;
        """, (device_id, user_id))
        return cursor.rowcount > 0

# --- Milestone 2: One-Time Approval Tokens with Replay Protection ---

def compute_action_digest(payload: Dict[str, Any]) -> str:
    """Compute deterministic SHA-256 digest of action preview payload."""
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

def create_approval_token(
    user_id: str,
    device_id: str,
    action_type: str = "booking_productivity_sync",
    preview_payload: Optional[Dict[str, Any]] = None,
    expiry_seconds: int = 900,
    action_payload: Optional[Dict[str, Any]] = None,
    ttl_seconds: Optional[int] = None,
) -> Tuple[str, str, str, int]:
    """Generate a single-use approval token bound to user, device, action digest and expiry.

    Returns:
        (approval_token, action_digest, expires_at_iso, ttl_seconds)
    """
    effective_payload = preview_payload or action_payload or {}
    effective_ttl = ttl_seconds if ttl_seconds is not None else expiry_seconds
    token = f"appr-{secrets.token_hex(20)}"
    digest = compute_action_digest(effective_payload)
    expires_dt = datetime.now(timezone.utc) + timedelta(seconds=effective_ttl)
    expires_at_iso = expires_dt.isoformat()
    payload_json = json.dumps(effective_payload)

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO ucg_approval_tokens (
            id, user_id, device_id, action_type, action_digest,
            preview_payload_json, is_used, expires_at
        ) VALUES (?, ?, ?, ?, ?, ?, 0, ?);
        """, (token, user_id, device_id, action_type, digest, payload_json, expires_at_iso))

    return token, digest, expires_at_iso, effective_ttl

def verify_and_consume_approval_token(
    approval_token: str,
    user_id: str,
    device_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Verify approval token validity, check expiry and user ownership, and mark used immediately (replay protection).

    Returns token dict on success, or None on mismatch, expiry, or replay.
    """
    clean_token = (approval_token or "").strip()
    if not clean_token:
        return None

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT id, user_id, device_id, action_type, action_digest,
               preview_payload_json, is_used, expires_at
        FROM ucg_approval_tokens
        WHERE id = ?;
        """, (clean_token,))
        row = cursor.fetchone()
        if not row:
            return None

        if row["user_id"] != user_id:
            return None

        if device_id and row["device_id"] != device_id:
            return None

        if row["is_used"]:
            return None

        # Parse expiry timestamp (fail-closed if expired or malformed)
        try:
            exp_str = str(row["expires_at"]).replace("Z", "+00:00")
            expires_at = datetime.fromisoformat(exp_str)
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            now_utc = datetime.now(timezone.utc)
            if now_utc > expires_at:
                return None
        except Exception:
            return None

        # Mark consumed immediately (atomic single-use enforcement)
        cursor.execute("""
        UPDATE ucg_approval_tokens
        SET is_used = 1,
            used_at = CURRENT_TIMESTAMP
        WHERE id = ?;
        """, (clean_token,))

        try:
            payload = json.loads(row["preview_payload_json"])
        except Exception:
            payload = {}

        return {
            "token": clean_token,
            "device_id": row["device_id"],
            "action_type": row["action_type"],
            "action_digest": row["action_digest"],
            "payload": payload,
            "action_payload": payload,
            "action_payload_json": row["preview_payload_json"],
        }

# --- Milestone 2: Idempotency & Audit Ledger ---

def check_idempotency_key(idempotency_key: str) -> Optional[Dict[str, Any]]:
    """Check if an operation with this idempotency key was previously executed."""
    if not idempotency_key or not idempotency_key.strip():
        return None

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT operation_id, user_id, device_id, adapter_name, action,
               status, external_ref_id, details_json, created_at
        FROM ucg_audit_ledger
        WHERE idempotency_key = ?;
        """, (idempotency_key.strip(),))
        row = cursor.fetchone()
        if not row:
            return None

        details = {}
        if row["details_json"]:
            try:
                details = json.loads(row["details_json"])
            except Exception:
                pass

        res = {
            "operation_id": row["operation_id"],
            "status": row["status"],
            "adapter_name": row["adapter_name"],
            "action": row["action"],
            "external_ref_id": row["external_ref_id"],
            "details": details,
            "created_at": str(row["created_at"]),
        }
        if isinstance(details, dict):
            for k, v in details.items():
                if k not in res:
                    res[k] = v
        return res

def record_audit_log(
    operation_id: Optional[str] = None,
    user_id: Optional[str] = None,
    device_id: Optional[str] = None,
    adapter_name: Optional[str] = None,
    action: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    status: str = "success",
    external_ref_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    action_name: Optional[str] = None,
    details_json: Optional[str] = None,
) -> str:
    """Record verified operation execution in immutable audit ledger."""
    audit_id = f"aud-{secrets.token_hex(8)}"
    act = action or action_name or "unknown"
    op_id = operation_id or f"op-{secrets.token_hex(6)}"
    det_json = details_json if details_json else (json.dumps(details) if details else None)

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO ucg_audit_ledger (
            id, operation_id, user_id, device_id, adapter_name, action,
            idempotency_key, status, external_ref_id, details_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """, (
            audit_id,
            op_id,
            user_id,
            device_id,
            adapter_name,
            act,
            idempotency_key,
            status,
            external_ref_id,
            det_json,
        ))

    return audit_id
