from fastapi import APIRouter, Header, HTTPException, Query
from typing import List, Optional
from app.database import get_db
from app.schemas.notification import NotificationResponse
from app.services.auth import get_user_by_token

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


def _row_to_notification(r, user_read_override: Optional[bool] = None) -> NotificationResponse:
    keys = set(r.keys()) if hasattr(r, "keys") else ()
    is_read = user_read_override if user_read_override is not None else bool(r["read"])
    return NotificationResponse(
        id=r["id"],
        role=r["role"],
        title=r["title"],
        message=r["message"],
        timestamp=r["timestamp"],
        read=is_read,
        type=r["type"],
        recipient_id=r["recipient_id"] if "recipient_id" in keys else None,
        source_entity_id=r["source_entity_id"] if "source_entity_id" in keys else None,
        source_entity_type=r["source_entity_type"] if "source_entity_type" in keys else None,
        dedup_key=r["dedup_key"] if "dedup_key" in keys else None,
    )


def _get_authenticated_user(authorization: Optional[str]) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Please provide a valid Bearer token.",
        )
    token = authorization.split("Bearer ", 1)[1].strip()
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session token. Please re-authenticate.",
        )
    return user


@router.get("", response_model=List[NotificationResponse])
def get_notifications(
    role: Optional[str] = None,
    userId: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
):
    """
    Retrieve notifications strictly scoped to the authenticated user.
    Never allows retrieving another user's notifications via URL parameters.
    Maintains independent per-user read state for both direct notifications and role broadcasts.
    """
    user = _get_authenticated_user(authorization)
    user_id = user["id"]
    user_role = user.get("session_role") or user["role"]

    with get_db() as conn:
        cursor = conn.cursor()

        # Check if user_notification_reads table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='user_notification_reads';")
        has_reads_table = bool(cursor.fetchone())

        if has_reads_table:
            cursor.execute("""
            SELECT n.*,
                   CASE
                       WHEN unr.user_id IS NOT NULL THEN 1
                       WHEN n.recipient_id = ? AND n.read = 1 THEN 1
                       ELSE 0
                   END AS user_is_read
            FROM notifications n
            LEFT JOIN user_notification_reads unr
                   ON unr.notification_id = n.id AND unr.user_id = ?
            WHERE n.recipient_id = ?
               OR (n.recipient_id IS NULL AND (n.role = ? OR n.role = 'all' OR ? = 'admin'))
            ORDER BY n.created_at DESC;
            """, (user_id, user_id, user_id, user_role, user_role))
            rows = cursor.fetchall()
            return [_row_to_notification(r, user_read_override=bool(r["user_is_read"])) for r in rows]
        else:
            cursor.execute("""
            SELECT * FROM notifications
            WHERE recipient_id = ?
               OR (recipient_id IS NULL AND (role = ? OR role = 'all' OR ? = 'admin'))
            ORDER BY created_at DESC;
            """, (user_id, user_role, user_role))
            rows = cursor.fetchall()
            return [_row_to_notification(r) for r in rows]


@router.patch("/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    authorization: Optional[str] = Header(None),
):
    """
    Mark an individual notification as read for the authenticated user.
    Verifies notification eligibility and prevents cross-user state mutation.
    """
    user = _get_authenticated_user(authorization)
    user_id = user["id"]
    user_role = user.get("session_role") or user["role"]

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE id = ?;", (notification_id,))
        notif = cursor.fetchone()
        if not notif:
            raise HTTPException(status_code=404, detail="Notification not found.")

        # Check visibility / eligibility
        is_direct_recipient = notif["recipient_id"] == user_id
        is_role_broadcast = notif["recipient_id"] is None and (notif["role"] == user_role or notif["role"] == "all" or user_role == "admin")
        is_admin = user_role == "admin"

        if not is_direct_recipient and not is_role_broadcast and not is_admin:
            raise HTTPException(
                status_code=403,
                detail="Forbidden: You do not have permission to access or mark this notification as read.",
            )

        # Record independent per-user read receipt
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='user_notification_reads';")
        if cursor.fetchone():
            cursor.execute("""
            INSERT OR IGNORE INTO user_notification_reads (user_id, notification_id, read_at)
            VALUES (?, ?, CURRENT_TIMESTAMP);
            """, (user_id, notification_id))

        # Direct notifications to this user also update row read flag for backward compatibility
        if is_direct_recipient:
            cursor.execute("UPDATE notifications SET read = 1 WHERE id = ?;", (notification_id,))

    return {"status": "success", "id": notification_id, "read": True}


@router.post("/mark-all-read")
def mark_all_notifications_read(
    role: Optional[str] = None,
    authorization: Optional[str] = Header(None),
):
    """
    Mark notifications visible to the authenticated user as read.
    Never executes an unconstrained platform-wide update.
    """
    user = _get_authenticated_user(authorization)
    user_id = user["id"]
    user_role = user.get("session_role") or user["role"]

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='user_notification_reads';")
        has_reads_table = bool(cursor.fetchone())

        if has_reads_table:
            # Select all notifications visible to this user
            cursor.execute("""
            SELECT id, recipient_id FROM notifications
            WHERE recipient_id = ?
               OR (recipient_id IS NULL AND (role = ? OR role = 'all' OR ? = 'admin'));
            """, (user_id, user_role, user_role))
            visible_rows = cursor.fetchall()

            for row in visible_rows:
                cursor.execute("""
                INSERT OR IGNORE INTO user_notification_reads (user_id, notification_id, read_at)
                VALUES (?, ?, CURRENT_TIMESTAMP);
                """, (user_id, row["id"]))

        # For direct recipient notifications, also update the row flag for this user
        cursor.execute("UPDATE notifications SET read = 1 WHERE recipient_id = ?;", (user_id,))

    return {"status": "success", "message": "Notifications marked as read for current user."}
