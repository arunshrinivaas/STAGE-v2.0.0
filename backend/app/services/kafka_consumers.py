"""STAGE Platform — Kafka Consumer Services.

Implements two independent consumer groups with durable idempotency:
1. 'stage-notifications': Generates in-app notifications based on domain events.
2. 'stage-analytics': Ingests domain events into an analytics ledger.

Durable idempotency guarantee:
Uses SQLite table `processed_events` with PRIMARY KEY (consumer_group, event_id).
The Kafka offset is committed strictly after the local SQLite transaction commits.
"""
import os
import time
import json
import uuid
import logging
import threading
from datetime import datetime
from typing import Optional, Dict, Any, List

try:
    from confluent_kafka import Consumer, KafkaError, KafkaException
except ImportError:
    Consumer = None
    KafkaError = None
    KafkaException = Exception

from app.config import settings, get_kafka_consumer_groups
from app.database import get_db

logger = logging.getLogger(__name__)


def is_event_processed(conn: Any, consumer_group: str, event_id: str) -> bool:
    """Check if an event has already been processed by the given consumer group."""
    cursor = conn.cursor()
    cursor.execute("""
    SELECT 1 FROM processed_events
    WHERE consumer_group = ? AND event_id = ?;
    """, (consumer_group, event_id))
    return cursor.fetchone() is not None


def record_event_processed(conn: Any, consumer_group: str, event_id: str) -> None:
    """Record that an event has been processed by the consumer group."""
    cursor = conn.cursor()
    cursor.execute("""
    INSERT OR IGNORE INTO processed_events (consumer_group, event_id, processed_at)
    VALUES (?, ?, CURRENT_TIMESTAMP);
    """, (consumer_group, event_id))


def get_consumer_metrics(conn: Any) -> Dict[str, Any]:
    """Retrieve processed counts and live telemetry for each consumer group."""
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS processed_events (
        consumer_group TEXT NOT NULL,
        event_id TEXT NOT NULL,
        processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (consumer_group, event_id)
    );
    """)

    cursor.execute("SELECT COUNT(*) FROM processed_events WHERE consumer_group = 'stage-notifications';")
    notif_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM processed_events WHERE consumer_group = 'stage-analytics';")
    analytics_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM processed_events;")
    total_processed = cursor.fetchone()[0]

    group_metrics = consumer_manager.get_all_metrics(conn)

    return {
        "notifications_processed": notif_count,
        "analytics_processed": analytics_count,
        "total_processed": total_processed,
        "groups": group_metrics,
    }


def record_consumer_failure(
    conn: Any,
    consumer_group: str,
    event_id: str,
    failure_category: str,
    error_message: str,
    event_type: Optional[str] = None,
    aggregate_type: Optional[str] = None,
    aggregate_id: Optional[str] = None,
    payload: Optional[Any] = None,
) -> str:
    """Record or update a consumer failure in consumer_dead_letter_events.

    Failure categories:
    - 'unknown_event_type': Unrecognized event type that has no registered consumer handler.
    - 'invalid_payload': Malformed JSON or missing required fields.
    - 'missing_entity': Referenced business entity not found in database.
    - 'recipient_resolution_failure': Resolved recipient user does not exist in users table.
    - 'processing_exception': Unexpected exception encountered during execution.

    If an unresolved failure already exists for (consumer_group, event_id, failure_category),
    increments attempts and updates last_seen_at and error_message.
    """
    cursor = conn.cursor()
    payload_str = json.dumps(payload) if isinstance(payload, (dict, list)) else (str(payload) if payload else None)
    now_iso = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS consumer_dead_letter_events (
        id TEXT PRIMARY KEY,
        consumer_group TEXT NOT NULL,
        event_id TEXT NOT NULL,
        event_type TEXT,
        aggregate_type TEXT,
        aggregate_id TEXT,
        failure_category TEXT NOT NULL,
        error_message TEXT NOT NULL,
        payload TEXT,
        attempts INTEGER DEFAULT 1,
        first_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        status TEXT NOT NULL DEFAULT 'unresolved',
        resolved_by TEXT,
        resolved_at TIMESTAMP,
        resolution_note TEXT
    );
    """)

    cursor.execute("""
    SELECT id, attempts FROM consumer_dead_letter_events
    WHERE consumer_group = ? AND event_id = ? AND failure_category = ?;
    """, (consumer_group, event_id, failure_category))
    existing = cursor.fetchone()

    if existing:
        fail_id = existing[0] if isinstance(existing, tuple) else existing["id"]
        cursor.execute("""
        UPDATE consumer_dead_letter_events
        SET attempts = attempts + 1,
            last_seen_at = ?,
            error_message = ?,
            payload = COALESCE(?, payload)
        WHERE id = ?;
        """, (now_iso, error_message, payload_str, fail_id))
        return fail_id
    else:
        fail_id = f"cdl-{uuid.uuid4().hex[:10]}"
        cursor.execute("""
        INSERT INTO consumer_dead_letter_events (
            id, consumer_group, event_id, event_type, aggregate_type, aggregate_id,
            failure_category, error_message, payload, attempts, first_seen_at, last_seen_at, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 'unresolved');
        """, (
            fail_id, consumer_group, event_id, event_type, aggregate_type,
            aggregate_id, failure_category, error_message, payload_str, now_iso, now_iso
        ))
        return fail_id


def get_consumer_dead_letter_events(
    conn: Any,
    consumer_group: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = "unresolved",
    limit: int = 50,
    offset: int = 0,
) -> List[Dict[str, Any]]:
    """Retrieve failed or dead-lettered consumer events for administrative inspection."""
    cursor = conn.cursor()
    query = "SELECT * FROM consumer_dead_letter_events WHERE 1=1"
    params = []
    if consumer_group:
        query += " AND consumer_group = ?"
        params.append(consumer_group)
    if category:
        query += " AND failure_category = ?"
        params.append(category)
    if status:
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY last_seen_at DESC LIMIT ? OFFSET ?;"
    params.extend([limit, offset])

    try:
        cursor.execute(query, params)
        rows = cursor.fetchall()
        result = []
        for r in rows:
            if hasattr(r, "keys"):
                d = dict(r)
            else:
                d = {
                    "id": r[0], "consumer_group": r[1], "event_id": r[2], "event_type": r[3],
                    "aggregate_type": r[4], "aggregate_id": r[5], "failure_category": r[6],
                    "error_message": r[7], "payload": r[8], "attempts": r[9],
                    "first_seen_at": r[10], "last_seen_at": r[11], "status": r[12],
                    "resolved_by": r[13], "resolved_at": r[14], "resolution_note": r[15],
                }
            if d.get("payload"):
                try:
                    d["payload"] = json.loads(d["payload"])
                except Exception:
                    pass
            result.append(d)
        return result
    except Exception:
        return []


def resolve_consumer_dead_letter_event(
    conn: Any,
    failure_id: str,
    resolved_by: str,
    action: str = "resolved",
    note: Optional[str] = None,
) -> Dict[str, Any]:
    """Administratively resolve or ignore a consumer dead-letter event."""
    if action not in ("resolved", "ignored"):
        raise ValueError(f"Invalid resolution action '{action}'. Must be 'resolved' or 'ignored'.")
    cursor = conn.cursor()
    now_iso = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("""
    UPDATE consumer_dead_letter_events
    SET status = ?, resolved_by = ?, resolved_at = ?, resolution_note = ?
    WHERE id = ?;
    """, (action, resolved_by, now_iso, note, failure_id))
    if cursor.rowcount == 0:
        raise KeyError(f"Failure record '{failure_id}' not found.")
    cursor.execute("SELECT * FROM consumer_dead_letter_events WHERE id = ?;", (failure_id,))
    row = cursor.fetchone()
    return dict(row) if hasattr(row, "keys") else {"id": failure_id, "status": action}


def get_analytics_summary(conn: Any) -> Dict[str, Any]:
    """Retrieve aggregated platform analytics safely isolated from business ledgers."""
    cursor = conn.cursor()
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
    cursor.execute("SELECT COUNT(*) FROM event_analytics;")
    total_events = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(DISTINCT aggregate_id) FROM event_analytics;")
    unique_aggregates = cursor.fetchone()[0]

    cursor.execute("""
    SELECT event_type, COUNT(*) as count
    FROM event_analytics
    GROUP BY event_type
    ORDER BY count DESC;
    """)
    by_type = {row[0]: row[1] for row in cursor.fetchall()}

    cursor.execute("""
    SELECT aggregate_type, COUNT(*) as count
    FROM event_analytics
    GROUP BY aggregate_type
    ORDER BY count DESC;
    """)
    by_aggregate = {row[0]: row[1] for row in cursor.fetchall()}

    return {
        "total_events": total_events,
        "unique_aggregates": unique_aggregates,
        "events_by_type": by_type,
        "events_by_aggregate_type": by_aggregate,
    }


def _record_missing_entity(
    conn: Any,
    group_id: str,
    event_dict: Dict[str, Any],
    entity_type: str,
    entity_id: str,
) -> None:
    """Helper to log and record missing entity references in DLQ."""
    event_id = event_dict.get("event_id", "unknown")
    event_type = event_dict.get("event_type", "")
    logger.warning("[%s] Entity lookup failed: %s '%s' not found for event %s.", group_id, entity_type, entity_id, event_id)
    record_consumer_failure(
        conn=conn,
        consumer_group=group_id,
        event_id=event_id,
        failure_category="missing_entity",
        error_message=f"Entity lookup failed: {entity_type} '{entity_id}' not found.",
        event_type=event_type,
        aggregate_type=event_dict.get("aggregate_type"),
        aggregate_id=event_dict.get("aggregate_id"),
        payload=event_dict.get("payload")
    )


def _handle_missing_entity(
    conn: Any,
    group_id: str,
    event_dict: Dict[str, Any],
    entity_type: str,
    entity_id: str,
) -> None:
    """Helper to log and record missing entity references in DLQ and advance processed_events."""
    event_id = event_dict.get("event_id", "unknown")
    _record_missing_entity(conn, group_id, event_dict, entity_type, entity_id)
    record_event_processed(conn, group_id, event_id)
    worker = consumer_manager.get_worker(group_id)
    if worker:
        worker.record_failure("missing_entity")


# -----------------------------------------------------------------------------
# Handlers for stage-notifications (Targeted Recipient Resolution Engine)
# -----------------------------------------------------------------------------

def _insert_targeted_notification(
    conn: Any,
    role: str,
    recipient_id: str,
    title: str,
    message: str,
    notif_type: str,
    dedup_key: str,
    source_entity_id: Optional[str] = None,
    source_entity_type: Optional[str] = None,
) -> Optional[str]:
    """Inserts a recipient-scoped notification with atomic deduplication.

    Validates that recipient_id exists in users table before inserting.
    Uses INSERT OR IGNORE with idx_notifications_recipient_dedup to prevent duplicates.
    Never broadcasts to unrelated users.
    """
    if not recipient_id:
        return None

    cursor = conn.cursor()
    cursor.execute("SELECT id FROM users WHERE id = ?;", (recipient_id,))
    if not cursor.fetchone():
        logger.warning(
            "[stage-notifications] Recipient resolution failed: user '%s' does not exist in users table.",
            recipient_id
        )
        record_consumer_failure(
            conn=conn,
            consumer_group="stage-notifications",
            event_id=dedup_key or f"user-missing-{recipient_id}",
            failure_category="recipient_resolution_failure",
            error_message=f"Recipient user '{recipient_id}' not found in users table.",
            event_type=notif_type,
            aggregate_type=source_entity_type,
            aggregate_id=source_entity_id,
        )
        return None

    notif_id = f"notif-kfk-{uuid.uuid4().hex[:10]}"
    now_iso = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute("""
    INSERT OR IGNORE INTO notifications (
        id, role, recipient_id, title, message, timestamp, read, type,
        source_entity_id, source_entity_type, dedup_key, created_at
    ) VALUES (?, ?, ?, ?, ?, 'Just now', 0, ?, ?, ?, ?, ?);
    """, (
        notif_id,
        role,
        recipient_id,
        title,
        message,
        notif_type,
        source_entity_id,
        source_entity_type,
        dedup_key,
        now_iso,
    ))

    if cursor.rowcount > 0:
        logger.debug(
            "[stage-notifications] Dispatched targeted notification %s to recipient %s (dedup=%s)",
            notif_id,
            recipient_id,
            dedup_key
        )
        return notif_id
    else:
        logger.debug(
            "[stage-notifications] Notification suppressed by deduplication key %s for recipient %s",
            dedup_key,
            recipient_id
        )
        return None


def process_notification_event(conn: Any, event_dict: Dict[str, Any]) -> bool:
    """Idempotently process domain events and dispatch targeted recipient-resolved notifications.

    Guarantees:
    - Atomically resolves authoritative stakeholders from database relationships.
    - Emits zero role-wide broadcasts for individual entity mutations.
    - Deterministic dedup_keys guarantee at-least-once safety with zero duplication.
    - Records completion in processed_events within the SAME database transaction.
    - Invalid payloads, missing entities, and unknown event types are safely recorded
      in DLQ and offsets advanced to prevent poison pill loops.
    """
    group_id, _ = get_kafka_consumer_groups()
    worker = consumer_manager.get_worker(group_id)

    if not isinstance(event_dict, dict):
        record_consumer_failure(
            conn=conn,
            consumer_group=group_id,
            event_id="malformed-payload",
            failure_category="invalid_payload",
            error_message="Event is not a valid JSON dictionary.",
            payload=str(event_dict)[:500] if event_dict else None,
        )
        if worker:
            worker.record_failure("invalid_payload")
        return True

    event_id = event_dict.get("event_id")
    if not event_id:
        fail_id = f"missing-event-id-{uuid.uuid4().hex[:6]}"
        record_consumer_failure(
            conn=conn,
            consumer_group=group_id,
            event_id=fail_id,
            failure_category="invalid_payload",
            error_message="Event payload missing required 'event_id' attribute.",
            event_type=event_dict.get("event_type"),
            aggregate_type=event_dict.get("aggregate_type"),
            aggregate_id=event_dict.get("aggregate_id"),
            payload=event_dict,
        )
        if worker:
            worker.record_failure("invalid_payload")
        return True

    if is_event_processed(conn, group_id, event_id):
        logger.debug("[%s] Event %s already processed; skipping duplicate delivery.", group_id, event_id)
        if worker:
            worker.record_duplicate()
        return True

    event_type = event_dict.get("event_type", "")
    aggregate_type = event_dict.get("aggregate_type", "")
    aggregate_id = str(event_dict.get("aggregate_id", ""))
    payload = event_dict.get("payload", {})
    cursor = conn.cursor()

    try:
        # 1. Booking Events
        if event_type == "booking.created":
            booking_id = payload.get("id") or aggregate_id
            cursor.execute("""
            SELECT b.user_id, b.booking_code, b.attendee_name, e.id as event_id, e.title as event_title, e.organiser_id
            FROM bookings b
            JOIN events e ON b.event_id = e.id
            WHERE b.id = ?;
            """, (booking_id,))
            b_row = cursor.fetchone()
            if b_row:
                # Booking owner
                if b_row["user_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="audience",
                        recipient_id=b_row["user_id"],
                        title="Booking Confirmed",
                        message=f"Pass {b_row['booking_code']} for '{b_row['event_title']}' is confirmed.",
                        notif_type="booking",
                        dedup_key=f"booking.created:{b_row['user_id']}:{booking_id}",
                        source_entity_id=booking_id,
                        source_entity_type="booking",
                    )
                # Organiser
                if b_row["organiser_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="organiser",
                        recipient_id=b_row["organiser_id"],
                        title="New Attendee Booking",
                        message=f"Pass {b_row['booking_code']} reserved by {b_row['attendee_name']} for '{b_row['event_title']}'.",
                        notif_type="booking",
                        dedup_key=f"booking.created:{b_row['organiser_id']}:{booking_id}",
                        source_entity_id=booking_id,
                        source_entity_type="booking",
                    )
            else:
                _handle_missing_entity(conn, group_id, event_dict, "booking", booking_id)
                return True

        elif event_type == "booking.cancelled":
            booking_id = payload.get("id") or aggregate_id
            cursor.execute("""
            SELECT b.user_id, b.booking_code, e.id as event_id, e.title as event_title, e.organiser_id
            FROM bookings b
            JOIN events e ON b.event_id = e.id
            WHERE b.id = ?;
            """, (booking_id,))
            b_row = cursor.fetchone()
            if b_row:
                # Booking owner
                if b_row["user_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="audience",
                        recipient_id=b_row["user_id"],
                        title="Booking Cancelled",
                        message=f"Booking {b_row['booking_code']} for '{b_row['event_title']}' has been cancelled.",
                        notif_type="alert",
                        dedup_key=f"booking.cancelled:{b_row['user_id']}:{booking_id}",
                        source_entity_id=booking_id,
                        source_entity_type="booking",
                    )
                # Organiser
                if b_row["organiser_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="organiser",
                        recipient_id=b_row["organiser_id"],
                        title="Attendee Reservation Cancelled",
                        message=f"Reservation {b_row['booking_code']} for '{b_row['event_title']}' was cancelled.",
                        notif_type="alert",
                        dedup_key=f"booking.cancelled:{b_row['organiser_id']}:{booking_id}",
                        source_entity_id=booking_id,
                        source_entity_type="booking",
                    )
            else:
                _handle_missing_entity(conn, group_id, event_dict, "booking", booking_id)
                return True

        # 2. Event Lifecycle Events
        elif event_type == "event.created":
            event_id_val = payload.get("id") or aggregate_id
            cursor.execute("""
            SELECT e.*, v.provider_id as venue_provider_id
            FROM events e
            LEFT JOIN stage_venues v ON e.venue_id = v.id
            WHERE e.id = ?;
            """, (event_id_val,))
            e_row = cursor.fetchone()
            if e_row:
                # Organiser
                if e_row["organiser_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="organiser",
                        recipient_id=e_row["organiser_id"],
                        title="Showcase Published",
                        message=f"Showcase '{e_row['title']}' has been successfully scheduled and published.",
                        notif_type="event_update",
                        dedup_key=f"event.created:{e_row['organiser_id']}:{event_id_val}",
                        source_entity_id=event_id_val,
                        source_entity_type="event",
                    )
                # Performer (if distinct from creator)
                if e_row["performer_id"] and e_row["performer_id"] != e_row["organiser_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="performer",
                        recipient_id=e_row["performer_id"],
                        title="Showcase Scheduled",
                        message=f"You are scheduled to perform in '{e_row['title']}' on {e_row['date']} at {e_row['time']}.",
                        notif_type="event_update",
                        dedup_key=f"event.created:{e_row['performer_id']}:{event_id_val}",
                        source_entity_id=event_id_val,
                        source_entity_type="event",
                    )
                # Venue Provider
                if e_row["venue_provider_id"] and e_row["venue_provider_id"] != e_row["organiser_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="provider",
                        recipient_id=e_row["venue_provider_id"],
                        title="Showcase Scheduled at Venue",
                        message=f"Showcase '{e_row['title']}' has been scheduled at your venue for {e_row['date']} at {e_row['time']}.",
                        notif_type="event_update",
                        dedup_key=f"event.created:{e_row['venue_provider_id']}:{event_id_val}",
                        source_entity_id=event_id_val,
                        source_entity_type="event",
                    )
            else:
                _handle_missing_entity(conn, group_id, event_dict, "event", event_id_val)
                return True

        elif event_type == "event.modified":
            event_id_val = payload.get("event_id") or aggregate_id
            change_id = payload.get("change_id", event_id_val)
            cursor.execute("""
            SELECT e.*, v.provider_id as venue_provider_id
            FROM events e
            LEFT JOIN stage_venues v ON e.venue_id = v.id
            WHERE e.id = ?;
            """, (event_id_val,))
            e_row = cursor.fetchone()
            if e_row:
                # Booked audience patrons
                cursor.execute("""
                SELECT DISTINCT user_id FROM bookings
                WHERE event_id = ? AND status = 'confirmed' AND user_id IS NOT NULL;
                """, (event_id_val,))
                for patron in cursor.fetchall():
                    _insert_targeted_notification(
                        conn=conn,
                        role="audience",
                        recipient_id=patron["user_id"],
                        title=f"Showcase Update: {e_row['title']}",
                        message=f"Showcase '{e_row['title']}' has updated details ({', '.join(payload.get('changed_fields', []))}).",
                        notif_type="event_update",
                        dedup_key=f"event.modified:{patron['user_id']}:{change_id}",
                        source_entity_id=event_id_val,
                        source_entity_type="event",
                    )
                # Performer
                if e_row["performer_id"] and e_row["performer_id"] != payload.get("actor_id"):
                    _insert_targeted_notification(
                        conn=conn,
                        role="performer",
                        recipient_id=e_row["performer_id"],
                        title=f"Showcase Update: {e_row['title']}",
                        message=f"Showcase '{e_row['title']}' was modified by {payload.get('actor_name', 'host')}.",
                        notif_type="event_update",
                        dedup_key=f"event.modified:{e_row['performer_id']}:{change_id}",
                        source_entity_id=event_id_val,
                        source_entity_type="event",
                    )
                # Venue Provider
                if e_row["venue_provider_id"] and e_row["venue_provider_id"] != payload.get("actor_id"):
                    _insert_targeted_notification(
                        conn=conn,
                        role="provider",
                        recipient_id=e_row["venue_provider_id"],
                        title=f"Showcase Update: {e_row['title']}",
                        message=f"Showcase '{e_row['title']}' at your venue was modified.",
                        notif_type="event_update",
                        dedup_key=f"event.modified:{e_row['venue_provider_id']}:{change_id}",
                        source_entity_id=event_id_val,
                        source_entity_type="event",
                    )
                # Organiser
                if e_row["organiser_id"] and e_row["organiser_id"] != payload.get("actor_id"):
                    _insert_targeted_notification(
                        conn=conn,
                        role="organiser",
                        recipient_id=e_row["organiser_id"],
                        title=f"Showcase Update: {e_row['title']}",
                        message=f"Showcase '{e_row['title']}' details have been updated.",
                        notif_type="event_update",
                        dedup_key=f"event.modified:{e_row['organiser_id']}:{change_id}",
                        source_entity_id=event_id_val,
                        source_entity_type="event",
                    )
            else:
                _handle_missing_entity(conn, group_id, event_dict, "event", event_id_val)
                return True

        elif event_type == "event.cancelled":
            event_id_val = payload.get("id") or aggregate_id
            cursor.execute("""
            SELECT e.*, v.provider_id as venue_provider_id
            FROM events e
            LEFT JOIN stage_venues v ON e.venue_id = v.id
            WHERE e.id = ?;
            """, (event_id_val,))
            e_row = cursor.fetchone()
            if e_row:
                # Patrons
                cursor.execute("SELECT DISTINCT user_id FROM bookings WHERE event_id = ? AND user_id IS NOT NULL;", (event_id_val,))
                for patron in cursor.fetchall():
                    _insert_targeted_notification(
                        conn=conn,
                        role="audience",
                        recipient_id=patron["user_id"],
                        title=f"Showcase Cancelled: {e_row['title']}",
                        message=f"Showcase '{e_row['title']}' scheduled for {e_row['date']} has been cancelled. All reservations have been released or refunded.",
                        notif_type="alert",
                        dedup_key=f"event.cancelled:{patron['user_id']}:{event_id_val}",
                        source_entity_id=event_id_val,
                        source_entity_type="event",
                    )
                # Performer
                if e_row["performer_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="performer",
                        recipient_id=e_row["performer_id"],
                        title=f"Showcase Cancelled: {e_row['title']}",
                        message=f"Showcase '{e_row['title']}' scheduled for {e_row['date']} was cancelled.",
                        notif_type="alert",
                        dedup_key=f"event.cancelled:{e_row['performer_id']}:{event_id_val}",
                        source_entity_id=event_id_val,
                        source_entity_type="event",
                    )
                # Venue Provider
                if e_row["venue_provider_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="provider",
                        recipient_id=e_row["venue_provider_id"],
                        title=f"Showcase Cancelled: {e_row['title']}",
                        message=f"Showcase '{e_row['title']}' at your venue was cancelled.",
                        notif_type="alert",
                        dedup_key=f"event.cancelled:{e_row['venue_provider_id']}:{event_id_val}",
                        source_entity_id=event_id_val,
                        source_entity_type="event",
                    )
            else:
                _handle_missing_entity(conn, group_id, event_dict, "event", event_id_val)
                return True

        # 3. Cause Lifecycle Events
        elif event_type == "cause.created":
            cause_id = payload.get("id") or aggregate_id
            cursor.execute("SELECT * FROM causes WHERE id = ?;", (cause_id,))
            c_row = cursor.fetchone()
            if c_row and c_row["organizer_id"]:
                _insert_targeted_notification(
                    conn=conn,
                    role="organiser",
                    recipient_id=c_row["organizer_id"],
                    title="Campaign Published",
                    message=f"Your cause campaign '{c_row['title']}' is now live on STAGE.",
                    notif_type="system",
                    dedup_key=f"cause.created:{c_row['organizer_id']}:{cause_id}",
                    source_entity_id=cause_id,
                    source_entity_type="cause",
                )
            elif not c_row:
                _handle_missing_entity(conn, group_id, event_dict, "cause", cause_id)
                return True

        elif event_type in ("cause.updated", "cause.modified", "cause.paused", "cause.resumed", "cause.withdrawn"):
            cause_id = payload.get("cause_id") or aggregate_id
            change_id = payload.get("change_id", cause_id)
            cursor.execute("SELECT * FROM causes WHERE id = ?;", (cause_id,))
            c_row = cursor.fetchone()
            if c_row:
                status_label = c_row["status"]
                # Cause Organiser
                if c_row["organizer_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="organiser",
                        recipient_id=c_row["organizer_id"],
                        title=f"Cause Campaign: {c_row['title']}",
                        message=f"Campaign '{c_row['title']}' marked {status_label}.",
                        notif_type="alert",
                        dedup_key=f"{event_type}:{c_row['organizer_id']}:{change_id}",
                        source_entity_id=cause_id,
                        source_entity_type="cause",
                    )
                # Patrons of linked active events
                cursor.execute("""
                SELECT DISTINCT b.user_id
                FROM bookings b
                JOIN events e ON b.event_id = e.id
                WHERE e.cause_id = ? AND b.status = 'confirmed' AND b.user_id IS NOT NULL;
                """, (cause_id,))
                for patron in cursor.fetchall():
                    _insert_targeted_notification(
                        conn=conn,
                        role="audience",
                        recipient_id=patron["user_id"],
                        title=f"Cause Campaign Update: {c_row['title']}",
                        message=f"Campaign linked to your booked showcase marked {status_label}.",
                        notif_type="alert",
                        dedup_key=f"{event_type}:{patron['user_id']}:{change_id}",
                        source_entity_id=cause_id,
                        source_entity_type="cause",
                    )
            else:
                _handle_missing_entity(conn, group_id, event_dict, "cause", cause_id)
                return True

        elif event_type == "contribution.recorded":
            contrib_id = payload.get("id") or aggregate_id
            # Resolve cause organizer from cause_id
            cause_id = payload.get("cause_id")
            if cause_id:
                cursor.execute("SELECT organizer_id, title FROM causes WHERE id = ?;", (cause_id,))
                c_row = cursor.fetchone()
                if c_row and c_row["organizer_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="organiser",
                        recipient_id=c_row["organizer_id"],
                        title="Campaign Impact Contribution Received",
                        message=f"₹{payload.get('impact_amount', payload.get('total_paid', 0))} contributed to '{c_row['title']}'.",
                        notif_type="system",
                        dedup_key=f"contribution.recorded:{c_row['organizer_id']}:{contrib_id}",
                        source_entity_id=contrib_id,
                        source_entity_type="contribution",
                    )
                elif not c_row:
                    _handle_missing_entity(conn, group_id, event_dict, "cause", cause_id)
                    return True

        # 4. Performance Pitch Requests
        elif event_type in ("request.submitted", "request.created"):
            req_id = payload.get("id") or aggregate_id
            cursor.execute("""
            SELECT r.*, v.provider_id as venue_provider_id
            FROM performance_requests r
            LEFT JOIN stage_venues v ON r.venue_id = v.id
            WHERE r.id = ?;
            """, (req_id,))
            r_row = cursor.fetchone()
            if r_row:
                # Performer owner
                if r_row["performer_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="performer",
                        recipient_id=r_row["performer_id"],
                        title="Pitch Submitted",
                        message=f"Your performance pitch '{r_row['title']}' has been submitted for review.",
                        notif_type="approval",
                        dedup_key=f"{event_type}:{r_row['performer_id']}:{req_id}",
                        source_entity_id=req_id,
                        source_entity_type="request",
                    )
                # Venue Provider
                target_provider = r_row["venue_provider_id"] or r_row.get("venue_owner_id")
                if target_provider:
                    _insert_targeted_notification(
                        conn=conn,
                        role="provider",
                        recipient_id=target_provider,
                        title="New Performance Pitch Received",
                        message=f"Performer {r_row['performer_name']} pitched '{r_row['title']}' for your venue.",
                        notif_type="approval",
                        dedup_key=f"{event_type}:{target_provider}:{req_id}",
                        source_entity_id=req_id,
                        source_entity_type="request",
                    )
            else:
                _handle_missing_entity(conn, group_id, event_dict, "performance_request", req_id)
                return True

        elif event_type == "request.status_changed":
            req_id = payload.get("id") or aggregate_id
            cursor.execute("""
            SELECT r.*, v.provider_id as venue_provider_id
            FROM performance_requests r
            LEFT JOIN stage_venues v ON r.venue_id = v.id
            WHERE r.id = ?;
            """, (req_id,))
            r_row = cursor.fetchone()
            if r_row:
                status = payload.get("status") or r_row["status"]
                if r_row["performer_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="performer",
                        recipient_id=r_row["performer_id"],
                        title=f"Performance Pitch {status.capitalize()}",
                        message=f"Your pitch '{r_row['title']}' has been marked '{status}'.",
                        notif_type="approval",
                        dedup_key=f"{event_type}:{r_row['performer_id']}:{req_id}:{status}",
                        source_entity_id=req_id,
                        source_entity_type="request",
                    )
                target_provider = r_row["venue_provider_id"] or r_row.get("venue_owner_id")
                if target_provider:
                    _insert_targeted_notification(
                        conn=conn,
                        role="provider",
                        recipient_id=target_provider,
                        title=f"Performance Pitch {status.capitalize()}",
                        message=f"Pitch '{r_row['title']}' for your venue has been marked '{status}'.",
                        notif_type="approval",
                        dedup_key=f"{event_type}:{target_provider}:{req_id}:{status}",
                        source_entity_id=req_id,
                        source_entity_type="request",
                    )
            else:
                _handle_missing_entity(conn, group_id, event_dict, "performance_request", req_id)
                return True

        elif event_type in ("pitch.withdrawn", "request.withdrawn"):
            req_id = payload.get("id") or aggregate_id
            cursor.execute("""
            SELECT r.*, v.provider_id as venue_provider_id
            FROM performance_requests r
            LEFT JOIN stage_venues v ON r.venue_id = v.id
            WHERE r.id = ?;
            """, (req_id,))
            r_row = cursor.fetchone()
            if r_row:
                # Venue Provider
                target_provider = r_row["venue_provider_id"] or r_row.get("venue_owner_id")
                if target_provider:
                    _insert_targeted_notification(
                        conn=conn,
                        role="provider",
                        recipient_id=target_provider,
                        title="Performance Pitch Withdrawn",
                        message=f"Performance pitch '{r_row['title']}' was withdrawn by {r_row['performer_name']}.",
                        notif_type="alert",
                        dedup_key=f"{event_type}:{target_provider}:{req_id}",
                        source_entity_id=req_id,
                        source_entity_type="request",
                    )
                # Performer
                if r_row["performer_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="performer",
                        recipient_id=r_row["performer_id"],
                        title="Pitch Withdrawal Confirmed",
                        message=f"Your pitch '{r_row['title']}' has been withdrawn.",
                        notif_type="alert",
                        dedup_key=f"{event_type}:{r_row['performer_id']}:{req_id}",
                        source_entity_id=req_id,
                        source_entity_type="request",
                    )
            else:
                _handle_missing_entity(conn, group_id, event_dict, "performance_request", req_id)
                return True

        # 5. Open Talent Applications
        elif event_type == "talent_application.submitted":
            app_id = payload.get("id") or aggregate_id
            cursor.execute("""
            SELECT pta.*, e.title as event_title, e.organiser_id, v.provider_id as venue_provider_id
            FROM performer_talent_applications pta
            JOIN events e ON pta.event_id = e.id
            LEFT JOIN stage_venues v ON e.venue_id = v.id
            WHERE pta.id = ?;
            """, (app_id,))
            pta_row = cursor.fetchone()
            if pta_row:
                # Venue Provider
                if pta_row["venue_provider_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="provider",
                        recipient_id=pta_row["venue_provider_id"],
                        title="New Talent Application",
                        message=f"{pta_row['performer_name']} applied to open talent showcase '{pta_row['event_title']}'.",
                        notif_type="approval",
                        dedup_key=f"{event_type}:{pta_row['venue_provider_id']}:{app_id}",
                        source_entity_id=app_id,
                        source_entity_type="talent_application",
                    )
                # Organiser
                if pta_row["organiser_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="organiser",
                        recipient_id=pta_row["organiser_id"],
                        title="New Talent Application",
                        message=f"Performer {pta_row['performer_name']} applied to open talent showcase '{pta_row['event_title']}'.",
                        notif_type="approval",
                        dedup_key=f"{event_type}:{pta_row['organiser_id']}:{app_id}",
                        source_entity_id=app_id,
                        source_entity_type="talent_application",
                    )
                # Performer
                if pta_row["performer_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="performer",
                        recipient_id=pta_row["performer_id"],
                        title="Application Submitted",
                        message=f"Your audition application for '{pta_row['event_title']}' has been submitted.",
                        notif_type="approval",
                        dedup_key=f"{event_type}:{pta_row['performer_id']}:{app_id}",
                        source_entity_id=app_id,
                        source_entity_type="talent_application",
                    )
            else:
                _handle_missing_entity(conn, group_id, event_dict, "talent_application", app_id)
                return True

        elif event_type == "talent_application.status_changed":
            app_id = payload.get("id") or aggregate_id
            cursor.execute("""
            SELECT pta.*, e.title as event_title
            FROM performer_talent_applications pta
            JOIN events e ON pta.event_id = e.id
            WHERE pta.id = ?;
            """, (app_id,))
            pta_row = cursor.fetchone()
            if pta_row and pta_row["performer_id"]:
                status = payload.get("status") or pta_row["status"]
                _insert_targeted_notification(
                    conn=conn,
                    role="performer",
                    recipient_id=pta_row["performer_id"],
                    title="Talent Application Update",
                    message=f"Your application for '{pta_row['event_title']}' has been marked '{status}'.",
                    notif_type="approval",
                    dedup_key=f"{event_type}:{pta_row['performer_id']}:{app_id}:{status}",
                    source_entity_id=app_id,
                    source_entity_type="talent_application",
                )
            elif not pta_row:
                _handle_missing_entity(conn, group_id, event_dict, "talent_application", app_id)
                return True

        elif event_type == "talent_application.withdrawn":
            app_id = payload.get("id") or aggregate_id
            cursor.execute("""
            SELECT pta.*, e.title as event_title, e.organiser_id, v.provider_id as venue_provider_id
            FROM performer_talent_applications pta
            JOIN events e ON pta.event_id = e.id
            LEFT JOIN stage_venues v ON e.venue_id = v.id
            WHERE pta.id = ?;
            """, (app_id,))
            pta_row = cursor.fetchone()
            if pta_row:
                # Venue Provider
                if pta_row["venue_provider_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="provider",
                        recipient_id=pta_row["venue_provider_id"],
                        title="Talent Application Withdrawn",
                        message=f"{pta_row['performer_name']} withdrew their application for '{pta_row['event_title']}'.",
                        notif_type="alert",
                        dedup_key=f"{event_type}:{pta_row['venue_provider_id']}:{app_id}",
                        source_entity_id=app_id,
                        source_entity_type="talent_application",
                    )
                # Organiser
                if pta_row["organiser_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="organiser",
                        recipient_id=pta_row["organiser_id"],
                        title="Talent Application Withdrawn",
                        message=f"Performer {pta_row['performer_name']} withdrew their application for '{pta_row['event_title']}'.",
                        notif_type="alert",
                        dedup_key=f"{event_type}:{pta_row['organiser_id']}:{app_id}",
                        source_entity_id=app_id,
                        source_entity_type="talent_application",
                    )
                # Performer
                if pta_row["performer_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="performer",
                        recipient_id=pta_row["performer_id"],
                        title="Application Withdrawal Confirmed",
                        message=f"Your audition application for '{pta_row['event_title']}' has been withdrawn.",
                        notif_type="alert",
                        dedup_key=f"{event_type}:{pta_row['performer_id']}:{app_id}",
                        source_entity_id=app_id,
                        source_entity_type="talent_application",
                    )
            else:
                _handle_missing_entity(conn, group_id, event_dict, "talent_application", app_id)
                return True

        # 6. Venue Provider Lifecycle
        elif event_type == "venue.created":
            venue_id = payload.get("id") or aggregate_id
            cursor.execute("SELECT * FROM stage_venues WHERE id = ?;", (venue_id,))
            v_row = cursor.fetchone()
            if v_row and v_row["provider_id"]:
                _insert_targeted_notification(
                    conn=conn,
                    role="provider",
                    recipient_id=v_row["provider_id"],
                    title="Venue Registered",
                    message=f"Venue '{v_row['name']}' is now registered for booking.",
                    notif_type="system",
                    dedup_key=f"{event_type}:{v_row['provider_id']}:{venue_id}",
                    source_entity_id=venue_id,
                    source_entity_type="venue",
                )
            elif not v_row:
                _handle_missing_entity(conn, group_id, event_dict, "venue", venue_id)
                return True

        elif event_type == "venue.availability_updated":
            venue_id = payload.get("id") or aggregate_id
            cursor.execute("SELECT * FROM stage_venues WHERE id = ?;", (venue_id,))
            v_row = cursor.fetchone()
            if v_row and v_row["provider_id"]:
                _insert_targeted_notification(
                    conn=conn,
                    role="provider",
                    recipient_id=v_row["provider_id"],
                    title="Venue Availability Updated",
                    message=f"Availability settings updated for venue '{v_row['name']}'.",
                    notif_type="system",
                    dedup_key=f"{event_type}:{v_row['provider_id']}:{venue_id}:{payload.get('timestamp', '')[:16]}",
                    source_entity_id=venue_id,
                    source_entity_type="venue",
                )
            elif not v_row:
                _handle_missing_entity(conn, group_id, event_dict, "venue", venue_id)
                return True

        elif event_type in ("venue.unpublished", "venue.published"):
            venue_id = payload.get("id") or aggregate_id
            cursor.execute("SELECT * FROM stage_venues WHERE id = ?;", (venue_id,))
            v_row = cursor.fetchone()
            if v_row and v_row["provider_id"]:
                action_label = "Unpublished" if "unpublished" in event_type else "Published"
                _insert_targeted_notification(
                    conn=conn,
                    role="provider",
                    recipient_id=v_row["provider_id"],
                    title=f"Venue {action_label}",
                    message=f"Venue '{v_row['name']}' is now {action_label.lower()} and {'hidden from discovery' if 'unpublished' in event_type else 'active for discovery'}.",
                    notif_type="system",
                    dedup_key=f"{event_type}:{v_row['provider_id']}:{venue_id}:{action_label.lower()}",
                    source_entity_id=venue_id,
                    source_entity_type="venue",
                )
            elif not v_row:
                _handle_missing_entity(conn, group_id, event_dict, "venue", venue_id)
                return True

        # 7. Financial Settlements
        elif event_type in ("settlement.pending", "settlement.completed", "settlement.disputed", "settlement.reversed"):
            settlement_id = payload.get("id") or payload.get("settlement_id") or aggregate_id
            if not settlement_id or not isinstance(settlement_id, str):
                record_consumer_failure(
                    conn=conn,
                    consumer_group=group_id,
                    event_id=event_id,
                    event_type=event_type,
                    aggregate_type=event_dict.get("aggregate_type", "financial_settlement"),
                    aggregate_id=str(aggregate_id or ""),
                    failure_category="invalid_payload",
                    error_message=f"Malformed {event_type} payload: missing settlement_id.",
                    payload=event_dict,
                )
                return False

            event_id_val = payload.get("event_id")
            s_row = None
            cursor.execute("""
            SELECT s.*, e.title as event_title, e.organiser_id, e.performer_id, e.venue_id
            FROM financial_settlements s
            LEFT JOIN events e ON s.event_id = e.id
            WHERE s.id = ?;
            """, (settlement_id,))
            s_row = cursor.fetchone()

            if not s_row and event_id_val:
                cursor.execute("SELECT id as event_id, title as event_title, organiser_id, performer_id, venue_id FROM events WHERE id = ?;", (event_id_val,))
                s_row = cursor.fetchone()

            if not s_row:
                record_consumer_failure(
                    conn=conn,
                    consumer_group=group_id,
                    event_id=event_id,
                    event_type=event_type,
                    aggregate_type=event_dict.get("aggregate_type", "financial_settlement"),
                    aggregate_id=settlement_id,
                    failure_category="missing_entity_reference",
                    error_message=f"Settlement '{settlement_id}' not found for {event_type}.",
                    payload=event_dict,
                )
                return False

            if s_row:
                ev_title = s_row["event_title"] or "Event"
                if event_type == "settlement.reversed":
                    reversed_amt = payload.get("reversed_amount", "")
                    reason = payload.get("reason") or "Booking or event cancelled/refunded"
                    org_title = "Settlement Reversed"
                    org_msg = f"Settlement {settlement_id} for '{ev_title}' has been reversed ({reversed_amt}). Reason: {reason}."
                    notif_kind = "alert"
                    venue_msg = f"Venue settlement share {settlement_id} for '{ev_title}' has been reversed."
                else:
                    default_status = "pending" if event_type == "settlement.pending" else ("completed" if "completed" in event_type else "disputed")
                    status = payload.get("status", default_status)
                    org_title = "Settlement Pending Escrow" if event_type == "settlement.pending" else "Financial Settlement Update"
                    org_msg = f"Settlement {settlement_id} for '{ev_title}' marked {status}."
                    notif_kind = "financial"
                    venue_msg = f"Venue settlement share {settlement_id} for '{ev_title}' marked {status}."

                if s_row["organiser_id"]:
                    _insert_targeted_notification(
                        conn=conn,
                        role="organiser",
                        recipient_id=s_row["organiser_id"],
                        title=org_title,
                        message=org_msg,
                        notif_type=notif_kind,
                        dedup_key=f"{event_type}:{s_row['organiser_id']}:{settlement_id}",
                        source_entity_id=settlement_id,
                        source_entity_type="settlement",
                    )
                if s_row["performer_id"] and event_type not in ("settlement.pending", "settlement.reversed"):
                    _insert_targeted_notification(
                        conn=conn,
                        role="performer",
                        recipient_id=s_row["performer_id"],
                        title="Performer Settlement Payout",
                        message=f"Settlement payout {settlement_id} for '{ev_title}' marked {payload.get('status', 'completed')}.",
                        notif_type="financial",
                        dedup_key=f"{event_type}:{s_row['performer_id']}:{settlement_id}",
                        source_entity_id=settlement_id,
                        source_entity_type="settlement",
                    )
                if s_row["venue_id"]:
                    cursor.execute("SELECT provider_id FROM stage_venues WHERE id = ?;", (s_row["venue_id"],))
                    v_row = cursor.fetchone()
                    if v_row and v_row["provider_id"]:
                        _insert_targeted_notification(
                            conn=conn,
                            role="provider",
                            recipient_id=v_row["provider_id"],
                            title="Venue Settlement Reversed" if event_type == "settlement.reversed" else "Venue Settlement Share",
                            message=venue_msg,
                            notif_type=notif_kind,
                            dedup_key=f"{event_type}:{v_row['provider_id']}:{settlement_id}",
                            source_entity_id=settlement_id,
                            source_entity_type="settlement",
                        )
                if event_type == "settlement.disputed":
                    cursor.execute("SELECT id FROM users WHERE role = 'admin';")
                    for admin_row in cursor.fetchall():
                        _insert_targeted_notification(
                            conn=conn,
                            role="admin",
                            recipient_id=admin_row["id"],
                            title="Settlement Disputed",
                            message=f"Settlement {settlement_id} for '{ev_title}' requires admin review.",
                            notif_type="alert",
                            dedup_key=f"{event_type}:{admin_row['id']}:{settlement_id}",
                            source_entity_id=settlement_id,
                            source_entity_type="settlement",
                        )

        # 8. Payment & Donation Telemetry Events (Analytics-only; validated, zero duplicate user notifications)
        elif event_type in ("payment.simulated_transaction", "payment.refund_simulated", "donation.simulated_transaction"):
            has_ref = bool(
                payload.get("transaction_ref")
                or payload.get("booking_id")
                or payload.get("refund_id")
                or payload.get("cause_id")
            )
            has_amt = "amount" in payload
            if not (has_ref and has_amt):
                record_consumer_failure(
                    conn=conn,
                    consumer_group=group_id,
                    event_id=event_id,
                    event_type=event_type,
                    aggregate_type=aggregate_type,
                    aggregate_id=aggregate_id,
                    failure_category="invalid_payload",
                    error_message=f"Malformed {event_type} telemetry payload: missing reference or amount.",
                    payload=event_dict,
                )
                return False
            # Explicitly acknowledged as analytics-only telemetry; booking.*/contribution.recorded handle user notifications.

        else:
            # Safely handle unknown/unhandled event types
            logger.warning(
                "[stage-notifications] Unknown event_type '%s' for event_id '%s' (aggregate=%s:%s); safely recorded in DLQ.",
                event_type,
                event_id,
                aggregate_type,
                aggregate_id,
            )
            record_consumer_failure(
                conn=conn,
                consumer_group=group_id,
                event_id=event_id,
                failure_category="unknown_event_type",
                error_message=f"Unknown event_type '{event_type}'.",
                event_type=event_type,
                aggregate_type=aggregate_type,
                aggregate_id=aggregate_id,
                payload=payload,
            )
            if worker:
                worker.record_unknown()

    except Exception as exc:
        logger.warning(
            "[stage-notifications] Error resolving recipients for event %s (%s): %s",
            event_id,
            event_type,
            str(exc),
        )
        record_consumer_failure(
            conn=conn,
            consumer_group=group_id,
            event_id=event_id,
            failure_category="processing_exception",
            error_message=str(exc),
            event_type=event_type,
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            payload=payload,
        )
        if worker:
            worker.record_failure("processing_exception", error=str(exc))
        raise exc

    # Record processing in the same transaction
    record_event_processed(conn, group_id, event_id)
    if worker:
        worker.record_success()
    return True


# -----------------------------------------------------------------------------
# Handlers for stage-analytics
# -----------------------------------------------------------------------------

def process_analytics_event(conn: Any, event_dict: Dict[str, Any]) -> bool:
    """Idempotently process an event for the stage-analytics group.

    Guarantees:
    - Never mutates booking, pass, or financial ledgers.
    - Never triggers user notifications.
    - Idempotent ingestion via processed_events and idx_event_analytics_event_id.
    - Safe offset handling for malformed or invalid payloads.
    """
    _, group_id = get_kafka_consumer_groups()
    worker = consumer_manager.get_worker(group_id)

    if not isinstance(event_dict, dict):
        record_consumer_failure(
            conn=conn,
            consumer_group=group_id,
            event_id="malformed-payload",
            failure_category="invalid_payload",
            error_message="Event is not a valid JSON dictionary.",
            payload=str(event_dict)[:500] if event_dict else None,
        )
        if worker:
            worker.record_failure("invalid_payload")
        return True

    event_id = event_dict.get("event_id")
    if not event_id:
        fail_id = f"missing-event-id-{uuid.uuid4().hex[:6]}"
        record_consumer_failure(
            conn=conn,
            consumer_group=group_id,
            event_id=fail_id,
            failure_category="invalid_payload",
            error_message="Event payload missing required 'event_id' attribute.",
            event_type=event_dict.get("event_type"),
            aggregate_type=event_dict.get("aggregate_type"),
            aggregate_id=event_dict.get("aggregate_id"),
            payload=event_dict,
        )
        if worker:
            worker.record_failure("invalid_payload")
        return True

    if is_event_processed(conn, group_id, event_id):
        logger.debug("[%s] Event %s already processed; skipping duplicate delivery.", group_id, event_id)
        if worker:
            worker.record_duplicate()
        return True

    event_type = event_dict.get("event_type", "")
    aggregate_type = event_dict.get("aggregate_type", "")
    aggregate_id = str(event_dict.get("aggregate_id", ""))
    payload_str = json.dumps(event_dict.get("payload", {}))

    cursor = conn.cursor()
    cursor.execute("""
    INSERT OR IGNORE INTO event_analytics (
        event_id, event_type, aggregate_type, aggregate_id, payload
    ) VALUES (?, ?, ?, ?, ?);
    """, (event_id, event_type, aggregate_type, aggregate_id, payload_str))

    # Record processing in the same transaction
    record_event_processed(conn, group_id, event_id)
    if worker:
        worker.record_success()
    return True


# -----------------------------------------------------------------------------
# Consumer Worker
# -----------------------------------------------------------------------------

class KafkaConsumerWorker:
    """Worker loop managing an isolated Kafka consumer instance with operational observability."""

    def __init__(self, group_id: str, handler_fn):
        self.group_id = group_id
        self.handler_fn = handler_fn
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._consumer: Optional[Any] = None
        self._lock = threading.Lock()

        # Operational telemetry state
        self.status = "stopped"  # stopped, starting, running, idle, reconnecting
        self.assigned_partitions: List[int] = []
        self.current_offsets: Dict[str, int] = {}
        self.events_processed_count = 0
        self.events_failed_count = 0
        self.unknown_events_count = 0
        self.duplicates_suppressed_count = 0
        self.last_success_at: Optional[str] = None
        self.last_error: Optional[str] = None
        self.last_error_at: Optional[str] = None

    def record_success(self) -> None:
        with self._lock:
            self.events_processed_count += 1
            self.last_success_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    def record_failure(self, category: str = "error", error: Optional[str] = None) -> None:
        with self._lock:
            self.events_failed_count += 1
            if error:
                self.last_error = error
                self.last_error_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    def record_unknown(self) -> None:
        with self._lock:
            self.unknown_events_count += 1

    def record_duplicate(self) -> None:
        with self._lock:
            self.duplicates_suppressed_count += 1

    def get_lag(self) -> Any:
        """Calculate consumer lag across assigned partitions or return 'unavailable'.

        Guarantees:
        - Returns integer lag only when consumer is running, connected, assigned, and watermark queried.
        - Returns 'unavailable' if broker offline, unassigned, or watermarks unavailable.
        - Never fabricates 0 or arbitrary numbers.
        """
        with self._lock:
            if self._consumer is None or not self.assigned_partitions or self.status in ("stopped", "reconnecting"):
                return "unavailable"

            try:
                from confluent_kafka import TopicPartition
                total_lag = 0
                for p in self.assigned_partitions:
                    tp = TopicPartition(settings.kafka_topic, p)
                    low, high = self._consumer.get_watermark_offsets(tp, timeout=1.0)
                    if high < 0:
                        return "unavailable"
                    current = self.current_offsets.get(str(p))
                    if current is None:
                        committed = self._consumer.committed([tp], timeout=1.0)
                        if committed and committed[0].offset >= 0:
                            current = committed[0].offset
                        else:
                            current = low
                    total_lag += max(0, high - current)
                return total_lag
            except Exception:
                return "unavailable"

    def get_metrics(self, conn: Optional[Any] = None) -> Dict[str, Any]:
        """Return operational metrics combining in-memory worker telemetry and durable database stats."""
        with self._lock:
            status = self.status
            partitions = list(self.assigned_partitions)
            offsets = dict(self.current_offsets)
            dups = self.duplicates_suppressed_count
            last_succ = self.last_success_at
            last_err = self.last_error
            last_err_at = self.last_error_at

        lag = self.get_lag()

        durable_processed = 0
        durable_failed = 0
        durable_unknown = 0

        if conn is not None:
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM processed_events WHERE consumer_group = ?;", (self.group_id,))
                row = cursor.fetchone()
                if row:
                    durable_processed = row[0]

                cursor.execute("""
                SELECT COUNT(*) FROM consumer_dead_letter_events
                WHERE consumer_group = ? AND status = 'unresolved';
                """, (self.group_id,))
                row = cursor.fetchone()
                if row:
                    durable_failed = row[0]

                cursor.execute("""
                SELECT COUNT(*) FROM consumer_dead_letter_events
                WHERE consumer_group = ? AND failure_category = 'unknown_event_type';
                """, (self.group_id,))
                row = cursor.fetchone()
                if row:
                    durable_unknown = row[0]
            except Exception:
                pass

        return {
            "consumer_group": self.group_id,
            "status": status,
            "assigned_partitions": partitions,
            "current_offsets": offsets,
            "consumer_lag": lag,
            "events_processed": durable_processed or self.events_processed_count,
            "events_failed": durable_failed or self.events_failed_count,
            "unknown_events": durable_unknown or self.unknown_events_count,
            "duplicates_suppressed": dups,
            "last_success_at": last_succ,
            "last_error": last_err,
            "last_error_at": last_err_at,
        }

    def start(self) -> None:
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name=f"kfk-consumer-{self.group_id}",
            daemon=True,
        )
        self._thread.start()

    def stop(self, timeout: float = 3.0) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None
        if self._consumer is not None:
            try:
                self._consumer.close()
            except Exception:
                pass
            self._consumer = None
        with self._lock:
            self.status = "stopped"
            self.assigned_partitions = []
            self.current_offsets = {}

    def _run_loop(self) -> None:
        if Consumer is None:
            with self._lock:
                self.status = "stopped"
            return

        conf = {
            "bootstrap.servers": settings.kafka_bootstrap_servers,
            "group.id": self.group_id,
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
            "socket.timeout.ms": 3000,
            "session.timeout.ms": 6000,
        }

        while not self._stop_event.is_set():
            try:
                with self._lock:
                    self.status = "starting"

                def _on_assign(consumer, partitions):
                    with self._lock:
                        self.assigned_partitions = [p.partition for p in partitions]
                    consumer.assign(partitions)

                def _on_revoke(consumer, partitions):
                    with self._lock:
                        self.assigned_partitions = []
                        self.current_offsets = {}
                    consumer.unassign()

                consumer = Consumer(conf)
                consumer.subscribe([settings.kafka_topic], on_assign=_on_assign, on_revoke=_on_revoke)
                self._consumer = consumer
                with self._lock:
                    self.status = "idle"
                logger.info("[%s] Subscribed to %s.", self.group_id, settings.kafka_topic)

                while not self._stop_event.is_set():
                    msg = consumer.poll(timeout=0.5)
                    if msg is None:
                        with self._lock:
                            if self.status != "idle":
                                self.status = "idle"
                        continue
                    if msg.error():
                        if msg.error().code() == KafkaError._PARTITION_EOF:
                            continue
                        logger.warning("[%s] Consumer error: %s", self.group_id, msg.error())
                        with self._lock:
                            self.last_error = str(msg.error())
                            self.last_error_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
                        break

                    with self._lock:
                        self.status = "running"
                        self.current_offsets[str(msg.partition())] = msg.offset()

                    # Decode JSON event
                    event_dict = None
                    try:
                        val_str = msg.value().decode("utf-8")
                        event_dict = json.loads(val_str)
                    except Exception as exc:
                        logger.warning("[%s] Malformed Kafka message (%s). Committing to skip poison pill.", self.group_id, type(exc).__name__)
                        try:
                            with get_db() as conn:
                                record_consumer_failure(
                                    conn=conn,
                                    consumer_group=self.group_id,
                                    event_id=f"malformed-offset-{msg.offset()}",
                                    failure_category="invalid_payload",
                                    error_message=f"Malformed JSON payload: {type(exc).__name__} - {str(exc)}",
                                    payload=str(msg.value())[:500] if msg.value() else None,
                                )
                        except Exception:
                            pass
                        self.record_failure("invalid_payload", error=str(exc))
                        try:
                            consumer.commit(msg, asynchronous=False)
                        except Exception:
                            pass
                        continue

                    # Process in SQLite transaction
                    success = False
                    try:
                        with get_db() as conn:
                            success = self.handler_fn(conn, event_dict)
                    except Exception as exc:
                        logger.warning("[%s] Error processing event %s (%s). Offset not committed.", self.group_id, event_dict.get("event_id") if isinstance(event_dict, dict) else "unknown", type(exc).__name__)
                        self.record_failure("processing_exception", error=str(exc))

                    # Commit Kafka offset strictly after SQLite transaction succeeds
                    if success:
                        try:
                            consumer.commit(msg, asynchronous=False)
                        except Exception as exc:
                            logger.warning("[%s] Failed to commit offset (%s).", self.group_id, type(exc).__name__)
                            self.record_failure("commit_failure", error=str(exc))

            except Exception as exc:
                with self._lock:
                    self.status = "reconnecting"
                    self.last_error = f"Consumer connection failed: {str(exc)}"
                    self.last_error_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
                logger.warning("[%s] Consumer connection failed (%s). Retrying in 2s...", self.group_id, type(exc).__name__)
                self._stop_event.wait(2.0)
            finally:
                if self._consumer is not None:
                    try:
                        self._consumer.close()
                    except Exception:
                        pass
                    self._consumer = None
                with self._lock:
                    self.assigned_partitions = []
                    self.current_offsets = {}
                    if self._stop_event.is_set():
                        self.status = "stopped"


class StageConsumerManager:
    """Manages the lifecycle of both stage-notifications and stage-analytics consumer groups."""

    def __init__(self):
        notif_group, analytics_group = get_kafka_consumer_groups()
        self._notif_worker = KafkaConsumerWorker(notif_group, process_notification_event)
        self._analytics_worker = KafkaConsumerWorker(analytics_group, process_analytics_event)
        self._running = False
        self._lock = threading.Lock()

    def get_worker(self, group_id: str) -> Optional[KafkaConsumerWorker]:
        if group_id in (self._notif_worker.group_id, "stage-notifications"):
            return self._notif_worker
        elif group_id in (self._analytics_worker.group_id, "stage-analytics"):
            return self._analytics_worker
        return None

    def get_all_metrics(self, conn: Optional[Any] = None) -> Dict[str, Any]:
        return {
            "stage-notifications": self._notif_worker.get_metrics(conn),
            "stage-analytics": self._analytics_worker.get_metrics(conn),
        }

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            self._notif_worker.start()
            self._analytics_worker.start()
            self._running = True
            logger.info("Kafka consumer groups (notifications, analytics) started.")

    def stop(self, timeout: float = 3.0) -> None:
        with self._lock:
            if not self._running:
                return
            self._notif_worker.stop(timeout=timeout)
            self._analytics_worker.stop(timeout=timeout)
            self._running = False
            logger.info("Kafka consumer groups stopped.")


# Module singleton
consumer_manager = StageConsumerManager()
