"""STAGE Platform — Transactional Event Outbox Service.

Provides durable, atomic outbox persistence in SQLite. Ensures business mutations
and domain events commit in the exact same transaction, preventing dual-write anomalies
and ensuring reliable at-least-once publication to Apache Kafka.

Hardened in Phase 3.1:
1. Atomic multi-worker claim batches with claim timeout and lease expiration.
2. Explicit dead-letter state ('dead_letter') when attempts reach max retry limit.
3. Administrative re-drive capability with audit trail in outbox_redrive_history.
4. Comprehensive observability metrics (pending, claimed, published, dead_letter, age).
"""
import uuid
import json
import logging
from datetime import datetime
from typing import Optional, Dict, Any, List

logger = logging.getLogger(__name__)


def ensure_outbox_tables(conn: Any) -> None:
    """Ensure outbox, dead-letter, and consumer tracking tables exist on the given SQLite connection."""
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS event_outbox (
        event_id TEXT PRIMARY KEY,
        event_type TEXT NOT NULL,
        aggregate_type TEXT NOT NULL,
        aggregate_id TEXT NOT NULL,
        payload TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        published_at TIMESTAMP,
        attempts INTEGER DEFAULT 0,
        last_error TEXT,
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'claimed', 'published', 'dead_letter')),
        claimed_by TEXT,
        claimed_at TIMESTAMP,
        claim_expires_at TIMESTAMP,
        first_failed_at TIMESTAMP,
        last_failed_at TIMESTAMP,
        dead_lettered_at TIMESTAMP
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_outbox_published ON event_outbox(published_at);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_outbox_status_claim ON event_outbox(status, claim_expires_at, attempts);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_outbox_aggregate ON event_outbox(aggregate_id, created_at);")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS outbox_redrive_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT NOT NULL REFERENCES event_outbox(event_id) ON DELETE CASCADE,
        redriven_by TEXT NOT NULL,
        redriven_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        previous_attempts INTEGER DEFAULT 0,
        previous_last_error TEXT,
        reason TEXT
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_redrive_event ON outbox_redrive_history(event_id);")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS processed_events (
        consumer_group TEXT NOT NULL,
        event_id TEXT NOT NULL,
        processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (consumer_group, event_id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS event_analytics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT NOT NULL,
        event_type TEXT NOT NULL,
        aggregate_type TEXT NOT NULL,
        aggregate_id TEXT NOT NULL,
        payload TEXT NOT NULL,
        recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_analytics_event_type ON event_analytics(event_type);")


def record_outbox_event(
    conn: Any,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str,
    payload: Dict[str, Any],
    event_id: Optional[str] = None,
) -> str:
    """Insert a domain event into event_outbox within the caller's active SQLite transaction.

    Args:
        conn: The active SQLite connection (from get_db() context manager).
        event_type: Dot-notated event identifier (e.g. 'venue.created', 'booking.created').
        aggregate_type: Domain entity type (e.g. 'venue', 'booking', 'request', 'contribution').
        aggregate_id: Unique identifier of the business aggregate.
        payload: Event payload dictionary (JSON-serializable).
        event_id: Optional deterministic UUID string; generated if None.

    Returns:
        The stable event_id assigned to this outbox entry.
    """
    ensure_outbox_tables(conn)
    assigned_id = event_id or str(uuid.uuid4())
    payload_json = json.dumps(payload, default=str)

    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO event_outbox (
        event_id, event_type, aggregate_type, aggregate_id,
        payload, created_at, published_at, attempts, last_error,
        status, claimed_by, claimed_at, claim_expires_at,
        first_failed_at, last_failed_at, dead_lettered_at
    ) VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, NULL, 0, NULL, 'pending', NULL, NULL, NULL, NULL, NULL, NULL);
    """, (
        assigned_id,
        event_type,
        aggregate_type,
        str(aggregate_id),
        payload_json,
    ))

    logger.debug("Recorded transactional outbox event %s (%s for %s:%s)", assigned_id, event_type, aggregate_type, aggregate_id)
    return assigned_id


def claim_pending_outbox_batch(
    conn: Any,
    publisher_id: str,
    limit: int = 50,
    claim_timeout_seconds: int = 30,
    max_attempts: int = 10,
) -> List[Dict[str, Any]]:
    """Atomically claims a batch of pending or expired-claim outbox events for a specific publisher.

    Guarantees:
    - Multiple publishers cannot claim the same event simultaneously.
    - Expired claims from crashed publishers are recovered cleanly.
    - Dead-lettered and published events are strictly excluded.
    - Chronological ordering is preserved per created_at ASC.

    Args:
        conn: Active SQLite connection.
        publisher_id: Unique identity of the claiming publisher worker.
        limit: Max batch size.
        claim_timeout_seconds: Seconds until claim lease expires if not published.
        max_attempts: Max retry attempts before event is ineligible for normal polling.

    Returns:
        List of claimed event dictionaries.
    """
    ensure_outbox_tables(conn)
    cursor = conn.cursor()

    # 1. Select candidate event IDs that are eligible for claiming
    cursor.execute("""
    SELECT event_id
    FROM event_outbox
    WHERE (
        status = 'pending'
        OR (status = 'claimed' AND (claim_expires_at IS NULL OR claim_expires_at < datetime('now')))
    )
    AND (status IS NULL OR status != 'published')
    AND (status IS NULL OR status != 'dead_letter')
    AND published_at IS NULL
    AND attempts < ?
    ORDER BY created_at ASC
    LIMIT ?;
    """, (max_attempts, limit))
    rows = cursor.fetchall()
    if not rows:
        return []

    candidate_ids = [r["event_id"] for r in rows]
    placeholders = ",".join("?" for _ in candidate_ids)

    # 2. Atomically claim the candidates for this publisher
    cursor.execute(f"""
    UPDATE event_outbox
    SET status = 'claimed',
        claimed_by = ?,
        claimed_at = datetime('now'),
        claim_expires_at = datetime('now', '+' || ? || ' seconds')
    WHERE event_id IN ({placeholders})
      AND (
        status = 'pending'
        OR (status = 'claimed' AND (claim_expires_at IS NULL OR claim_expires_at < datetime('now')))
      )
      AND published_at IS NULL
      AND (status IS NULL OR status != 'published')
      AND (status IS NULL OR status != 'dead_letter');
    """, [publisher_id, claim_timeout_seconds] + candidate_ids)

    # 3. Retrieve only those rows that were successfully claimed by this publisher
    cursor.execute(f"""
    SELECT event_id, event_type, aggregate_type, aggregate_id, payload, created_at, attempts, last_error, status, claimed_by
    FROM event_outbox
    WHERE event_id IN ({placeholders}) AND claimed_by = ? AND status = 'claimed'
    ORDER BY created_at ASC;
    """, candidate_ids + [publisher_id])
    claimed_rows = cursor.fetchall()

    results: List[Dict[str, Any]] = []
    for r in claimed_rows:
        try:
            payload = json.loads(r["payload"]) if r["payload"] else {}
        except Exception:
            payload = {"raw": r["payload"]}

        results.append({
            "event_id": r["event_id"],
            "event_type": r["event_type"],
            "aggregate_type": r["aggregate_type"],
            "aggregate_id": r["aggregate_id"],
            "payload": payload,
            "created_at": r["created_at"],
            "attempts": r["attempts"],
            "last_error": r["last_error"],
            "status": r["status"],
            "claimed_by": r["claimed_by"],
        })
    return results


def get_pending_outbox_events(conn: Any, limit: int = 50, max_attempts: int = 10) -> List[Dict[str, Any]]:
    """Retrieve unpublished events from event_outbox ordered chronologically (backward compatible helper)."""
    ensure_outbox_tables(conn)
    cursor = conn.cursor()
    cursor.execute("""
    SELECT event_id, event_type, aggregate_type, aggregate_id, payload, created_at, attempts, last_error, status
    FROM event_outbox
    WHERE published_at IS NULL
      AND (status IS NULL OR status != 'published')
      AND (status IS NULL OR status != 'dead_letter')
      AND attempts < ?
    ORDER BY created_at ASC, attempts ASC
    LIMIT ?;
    """, (max_attempts, limit))
    rows = cursor.fetchall()

    results: List[Dict[str, Any]] = []
    for r in rows:
        try:
            payload = json.loads(r["payload"]) if r["payload"] else {}
        except Exception:
            payload = {"raw": r["payload"]}

        results.append({
            "event_id": r["event_id"],
            "event_type": r["event_type"],
            "aggregate_type": r["aggregate_type"],
            "aggregate_id": r["aggregate_id"],
            "payload": payload,
            "created_at": r["created_at"],
            "attempts": r["attempts"],
            "last_error": r["last_error"],
            "status": r["status"] if "status" in r.keys() else "pending",
        })
    return results


def mark_outbox_event_published(conn: Any, event_id: str, publisher_id: Optional[str] = None) -> bool:
    """Mark an event as successfully published after confirmed delivery from Kafka."""
    ensure_outbox_tables(conn)
    cursor = conn.cursor()
    cursor.execute("""
    UPDATE event_outbox
    SET status = 'published',
        published_at = CURRENT_TIMESTAMP,
        claimed_by = NULL,
        claim_expires_at = NULL,
        last_error = NULL
    WHERE event_id = ?;
    """, (event_id,))
    return cursor.rowcount > 0


def record_outbox_publish_failure(
    conn: Any,
    event_id: str,
    error_message: str,
    max_attempts: int = 10,
    publisher_id: Optional[str] = None,
) -> bool:
    """Increment publication attempts and record error. Moves to 'dead_letter' if max_attempts reached."""
    ensure_outbox_tables(conn)
    cursor = conn.cursor()

    cursor.execute("SELECT attempts, first_failed_at FROM event_outbox WHERE event_id = ?;", (event_id,))
    row = cursor.fetchone()
    if not row:
        return False

    current_attempts = row["attempts"] or 0
    first_failed = row["first_failed_at"]
    new_attempts = current_attempts + 1

    if new_attempts >= max_attempts:
        cursor.execute("""
        UPDATE event_outbox
        SET attempts = ?,
            last_error = ?,
            status = 'dead_letter',
            dead_lettered_at = CURRENT_TIMESTAMP,
            last_failed_at = CURRENT_TIMESTAMP,
            first_failed_at = COALESCE(?, CURRENT_TIMESTAMP),
            claimed_by = NULL,
            claim_expires_at = NULL
        WHERE event_id = ?;
        """, (new_attempts, error_message[:500], first_failed, event_id))
    else:
        cursor.execute("""
        UPDATE event_outbox
        SET attempts = ?,
            last_error = ?,
            status = 'pending',
            last_failed_at = CURRENT_TIMESTAMP,
            first_failed_at = COALESCE(?, CURRENT_TIMESTAMP),
            claimed_by = NULL,
            claim_expires_at = NULL
        WHERE event_id = ?;
        """, (new_attempts, error_message[:500], first_failed, event_id))

    return cursor.rowcount > 0


def redrive_outbox_event(
    conn: Any,
    event_id: str,
    redriven_by: str,
    reason: Optional[str] = None,
) -> Dict[str, Any]:
    """Safely reset a failed or dead-lettered outbox event back to 'pending' state.

    Guarantees:
    - Already published events cannot be re-driven (raises ValueError).
    - Preserves event identity, original payload, and aggregate relations.
    - Records audit history in outbox_redrive_history table.
    """
    ensure_outbox_tables(conn)
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM event_outbox WHERE event_id = ?;", (event_id,))
    row = cursor.fetchone()
    if not row:
        raise KeyError(f"Outbox event '{event_id}' not found.")

    if row["status"] == "published" or row["published_at"] is not None:
        raise ValueError(f"Cannot re-drive event '{event_id}': Event has already been successfully published.")

    prev_attempts = row["attempts"] or 0
    prev_error = row["last_error"]

    # 1. Record in audit history
    cursor.execute("""
    INSERT INTO outbox_redrive_history (
        event_id, redriven_by, redriven_at, previous_attempts, previous_last_error, reason
    ) VALUES (?, ?, CURRENT_TIMESTAMP, ?, ?, ?);
    """, (event_id, redriven_by, prev_attempts, prev_error, reason or "Administrative re-drive requested"))

    # 2. Reset event to pending
    cursor.execute("""
    UPDATE event_outbox
    SET status = 'pending',
        attempts = 0,
        claimed_by = NULL,
        claimed_at = NULL,
        claim_expires_at = NULL,
        dead_lettered_at = NULL,
        last_error = NULL
    WHERE event_id = ?;
    """, (event_id,))

    return {
        "event_id": event_id,
        "event_type": row["event_type"],
        "aggregate_type": row["aggregate_type"],
        "aggregate_id": row["aggregate_id"],
        "status": "pending",
        "previous_attempts": prev_attempts,
        "redriven_by": redriven_by,
        "redriven_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
    }


def get_dead_letter_events(conn: Any, limit: int = 50) -> List[Dict[str, Any]]:
    """Retrieve dead-lettered events for administrative inspection."""
    ensure_outbox_tables(conn)
    cursor = conn.cursor()
    cursor.execute("""
    SELECT event_id, event_type, aggregate_type, aggregate_id, created_at, attempts,
           last_error, status, first_failed_at, last_failed_at, dead_lettered_at
    FROM event_outbox
    WHERE status = 'dead_letter'
    ORDER BY dead_lettered_at DESC
    LIMIT ?;
    """, (limit,))
    rows = cursor.fetchall()
    return [dict(r) for r in rows]


def get_outbox_metrics(conn: Any) -> Dict[str, Any]:
    """Retrieve comprehensive operational metrics for outbox publication and worker health."""
    ensure_outbox_tables(conn)
    cursor = conn.cursor()

    # Pending count
    cursor.execute("SELECT COUNT(*) FROM event_outbox WHERE status = 'pending';")
    pending = cursor.fetchone()[0]

    # Claimed count (active claims that haven't expired)
    cursor.execute("""
    SELECT COUNT(*) FROM event_outbox
    WHERE status = 'claimed' AND (claim_expires_at IS NULL OR claim_expires_at >= datetime('now'));
    """)
    claimed = cursor.fetchone()[0]

    # Published count
    cursor.execute("SELECT COUNT(*) FROM event_outbox WHERE status = 'published' OR published_at IS NOT NULL;")
    published = cursor.fetchone()[0]

    # Dead-letter count
    cursor.execute("SELECT COUNT(*) FROM event_outbox WHERE status = 'dead_letter';")
    dead_letter = cursor.fetchone()[0]

    # Total retry count across all events
    cursor.execute("SELECT COALESCE(SUM(attempts), 0) FROM event_outbox;")
    retry_count = cursor.fetchone()[0]

    # Failed count (unpublished with attempts > 0)
    cursor.execute("SELECT COUNT(*) FROM event_outbox WHERE published_at IS NULL AND attempts > 0;")
    failed = cursor.fetchone()[0]

    # Oldest pending event age in seconds
    cursor.execute("""
    SELECT CAST((julianday('now') - julianday(created_at)) * 86400 AS INTEGER)
    FROM event_outbox
    WHERE status = 'pending'
    ORDER BY created_at ASC
    LIMIT 1;
    """)
    oldest_age_row = cursor.fetchone()
    oldest_pending_age_seconds = oldest_age_row[0] if oldest_age_row and oldest_age_row[0] is not None else 0

    # Last successful publish time
    cursor.execute("SELECT MAX(published_at) FROM event_outbox WHERE published_at IS NOT NULL;")
    last_pub_row = cursor.fetchone()
    last_published_at = last_pub_row[0] if last_pub_row and last_pub_row[0] is not None else None

    # Total events
    cursor.execute("SELECT COUNT(*) FROM event_outbox;")
    total = cursor.fetchone()[0]

    return {
        "pending_count": pending,
        "claimed_count": claimed,
        "published_count": published,
        "dead_letter_count": dead_letter,
        "failed_count": failed,
        "retry_count": retry_count,
        "oldest_pending_age_seconds": max(0, oldest_pending_age_seconds),
        "last_published_at": last_published_at,
        "total_count": total,
    }
