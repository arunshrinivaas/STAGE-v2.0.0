"""STAGE Platform — Event Change History & Stakeholder Notification Service.

Handles auditable tracking of event modifications, classification of changes
(Critical, Material, Minor), and transactional generation of stakeholder
notifications across outbox and notifications tables.
"""

import json
import uuid
import datetime
from typing import Dict, Any, List, Optional
from app.services.outbox import record_outbox_event

CRITICAL_FIELDS = {"date", "time", "date_time_iso", "venue_id", "venue_name", "seat_status", "status"}
MATERIAL_FIELDS = {"price_label", "total_seats", "cause_percentage", "performer_percentage", "venue_percentage", "title"}

def ensure_change_history_tables(conn: Any) -> None:
    """Ensure event_change_history table exists on given SQLite connection."""
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS event_change_history (
        id TEXT PRIMARY KEY,
        event_id TEXT NOT NULL,
        actor_id TEXT NOT NULL,
        actor_name TEXT,
        actor_role TEXT NOT NULL,
        change_type TEXT NOT NULL CHECK(change_type IN ('critical', 'material', 'minor')),
        changed_fields TEXT NOT NULL,
        previous_values TEXT NOT NULL,
        new_values TEXT NOT NULL,
        reason TEXT,
        notification_refs TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_change_history_event ON event_change_history(event_id);")

def classify_change(changed_fields: List[str]) -> str:
    """Classify event modifications into critical, material, or minor."""
    field_set = set(changed_fields)
    if field_set.intersection(CRITICAL_FIELDS):
        return "critical"
    if field_set.intersection(MATERIAL_FIELDS):
        return "material"
    return "minor"

def record_event_modification(
    conn: Any,
    event_id: str,
    actor_id: str,
    actor_name: str,
    actor_role: str,
    changed_fields: List[str],
    previous_values: Dict[str, Any],
    new_values: Dict[str, Any],
    reason: Optional[str] = None,
) -> Dict[str, Any]:
    """Records an auditable event modification and triggers stakeholder notifications."""
    ensure_change_history_tables(conn)
    cursor = conn.cursor()

    change_id = f"chg-{uuid.uuid4().hex[:12]}"
    change_type = classify_change(changed_fields)
    now_iso = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    # Fetch event title for informative notification messages
    cursor.execute("SELECT * FROM events WHERE id = ?;", (event_id,))
    evt_row = cursor.fetchone()
    evt_keys = set(evt_row.keys()) if evt_row else set()
    evt_title = evt_row["title"] if evt_row else event_id
    evt_date = new_values.get("date") or (evt_row["date"] if evt_row else "")
    evt_time = new_values.get("time") or (evt_row["time"] if evt_row else "")
    evt_venue = new_values.get("venue_name") or (evt_row["venue_name"] if evt_row else "")

    notification_ids = []

    # Only generate notifications for Critical and Material changes
    if change_type in ("critical", "material"):
        notif_msg = f"STAGE Update: {actor_name} ({actor_role}) updated '{evt_title}'."
        if "date" in changed_fields or "time" in changed_fields:
            notif_msg = f"STAGE Schedule Update: '{evt_title}' is now scheduled on {evt_date} at {evt_time}."
        elif "venue_name" in changed_fields:
            notif_msg = f"STAGE Venue Update: The venue for '{evt_title}' has moved to {evt_venue}."
        elif "price_label" in changed_fields:
            notif_msg = f"STAGE Pricing Update: Ticket pricing for '{evt_title}' changed to {new_values.get('price_label')}."

        # 1. Notify audience members who booked this event
        cursor.execute("SELECT DISTINCT attendee_email FROM bookings WHERE event_id = ?;", (event_id,))
        booked_audiences = [r["attendee_email"] for r in cursor.fetchall()]

        # Resolve affected stakeholders with targeted recipient resolution
        recipients_to_notify: Dict[str, str] = {}  # user_id -> role

        # 1. Confirmed booked audience patrons
        cursor.execute("""
        SELECT DISTINCT user_id FROM bookings
        WHERE event_id = ? AND status = 'confirmed' AND user_id IS NOT NULL;
        """, (event_id,))
        for br in cursor.fetchall():
            if br["user_id"]:
                recipients_to_notify[br["user_id"]] = "audience"

        # 2. Performer
        if evt_row and "performer_id" in evt_keys and evt_row["performer_id"] and evt_row["performer_id"] != actor_id:
            recipients_to_notify[evt_row["performer_id"]] = "performer"

        # 3. Venue Provider
        cursor.execute("""
        SELECT v.provider_id
        FROM events e
        JOIN stage_venues v ON e.venue_id = v.id
        WHERE e.id = ?;
        """, (event_id,))
        v_prov = cursor.fetchone()
        if v_prov and v_prov["provider_id"] and v_prov["provider_id"] != actor_id:
            recipients_to_notify[v_prov["provider_id"]] = "provider"

        # 4. Organiser
        if evt_row and "organiser_id" in evt_keys and evt_row["organiser_id"] and evt_row["organiser_id"] != actor_id:
            recipients_to_notify[evt_row["organiser_id"]] = "organiser"

        for uid, urole in recipients_to_notify.items():
            cursor.execute("SELECT id FROM users WHERE id = ?;", (uid,))
            if cursor.fetchone():
                notif_id = f"notif-chg-{uuid.uuid4().hex[:8]}"
                dedup = f"event.modified:{uid}:{change_id}"
                cursor.execute("""
                INSERT OR IGNORE INTO notifications (
                    id, role, recipient_id, title, message, timestamp, read, type,
                    source_entity_id, source_entity_type, dedup_key, created_at
                ) VALUES (?, ?, ?, ?, ?, 'Just now', 0, 'event_update', ?, 'event', ?, ?);
                """, (
                    notif_id,
                    urole,
                    uid,
                    f"Showcase Update: {evt_title}",
                    notif_msg,
                    event_id,
                    dedup,
                    now_iso
                ))
                if cursor.rowcount > 0:
                    notification_ids.append(notif_id)

        # 2. Record transactional outbox event for Kafka publication
        record_outbox_event(
            conn=conn,
            event_type="event.modified",
            aggregate_type="event",
            aggregate_id=event_id,
            payload={
                "change_id": change_id,
                "event_id": event_id,
                "event_title": evt_title,
                "actor_id": actor_id,
                "actor_name": actor_name,
                "actor_role": actor_role,
                "change_type": change_type,
                "changed_fields": changed_fields,
                "previous_values": previous_values,
                "new_values": new_values,
                "reason": reason,
                "notification_ids": notification_ids,
                "booked_audience_count": len(booked_audiences),
                "timestamp": now_iso,
            }
        )

    # Insert into event_change_history
    cursor.execute("""
    INSERT INTO event_change_history (
        id, event_id, actor_id, actor_name, actor_role,
        change_type, changed_fields, previous_values, new_values,
        reason, notification_refs, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """, (
        change_id,
        event_id,
        actor_id,
        actor_name,
        actor_role,
        change_type,
        json.dumps(changed_fields),
        json.dumps(previous_values),
        json.dumps(new_values),
        reason or "Authorized event update via STAGE platform",
        json.dumps(notification_ids),
        now_iso
    ))

    return {
        "id": change_id,
        "event_id": event_id,
        "change_type": change_type,
        "changed_fields": changed_fields,
        "previous_values": previous_values,
        "new_values": new_values,
        "notifications_generated": len(notification_ids),
        "timestamp": now_iso,
    }

def get_event_change_history(conn: Any, event_id: str) -> List[Dict[str, Any]]:
    """Retrieve full chronological change history for an event."""
    ensure_change_history_tables(conn)
    cursor = conn.cursor()
    cursor.execute("""
    SELECT id, event_id, actor_id, actor_name, actor_role,
           change_type, changed_fields, previous_values, new_values,
           reason, notification_refs, created_at
    FROM event_change_history
    WHERE event_id = ?
    ORDER BY created_at DESC, rowid DESC;
    """, (event_id,))
    rows = cursor.fetchall()
    results = []
    for r in rows:
        results.append({
            "id": r["id"],
            "event_id": r["event_id"],
            "actor_id": r["actor_id"],
            "actor_name": r["actor_name"],
            "actor_role": r["actor_role"],
            "change_type": r["change_type"],
            "changed_fields": json.loads(r["changed_fields"]) if r["changed_fields"] else [],
            "previous_values": json.loads(r["previous_values"]) if r["previous_values"] else {},
            "new_values": json.loads(r["new_values"]) if r["new_values"] else {},
            "reason": r["reason"],
            "notification_refs": json.loads(r["notification_refs"]) if r["notification_refs"] else [],
            "created_at": r["created_at"],
        })
    return results


def ensure_cause_change_history_tables(conn: Any) -> None:
    """Ensure cause_change_history table exists on given SQLite connection."""
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS cause_change_history (
        id TEXT PRIMARY KEY,
        cause_id TEXT NOT NULL REFERENCES causes(id) ON DELETE CASCADE,
        actor_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        actor_name TEXT,
        actor_role TEXT NOT NULL,
        change_type TEXT NOT NULL CHECK(change_type IN ('status_change', 'details_update', 'created')),
        changed_fields TEXT NOT NULL,
        previous_values TEXT NOT NULL,
        new_values TEXT NOT NULL,
        reason TEXT,
        notification_refs TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_cause_change_history_cause ON cause_change_history(cause_id);")


def record_cause_modification(
    conn: Any,
    cause_id: str,
    actor_id: str,
    actor_name: str,
    actor_role: str,
    change_type: str,
    changed_fields: List[str],
    previous_values: Dict[str, Any],
    new_values: Dict[str, Any],
    reason: Optional[str] = None,
) -> Dict[str, Any]:
    """Records an auditable cause modification and triggers targeted stakeholder notifications."""
    ensure_cause_change_history_tables(conn)
    cursor = conn.cursor()

    change_id = f"cchg-{uuid.uuid4().hex[:12]}"
    now_iso = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute("SELECT title, organizer_id, status FROM causes WHERE id = ?;", (cause_id,))
    cause_row = cursor.fetchone()
    cause_title = cause_row["title"] if cause_row else cause_id

    notification_ids = []

    if change_type == "status_change":
        new_status = new_values.get("status", "unknown")
        notif_msg = f"Campaign Status Update: '{cause_title}' has been {new_status} by {actor_name}."
        if reason:
            notif_msg += f" Reason: {reason}"
    else:
        notif_msg = f"Campaign Update: Details for '{cause_title}' were updated by {actor_name}."

    recipients_to_notify: Dict[str, str] = {}

    # 1. Organiser
    if cause_row and cause_row["organizer_id"]:
        recipients_to_notify[cause_row["organizer_id"]] = "organiser"

    # 2. Associated performers and venue providers from scheduled events linked to this cause
    cursor.execute("""
    SELECT DISTINCT e.performer_id, sv.provider_id
    FROM events e
    LEFT JOIN stage_venues sv ON e.venue_id = sv.id
    WHERE e.cause_id = ? AND e.status NOT IN ('cancelled', 'completed');
    """, (cause_id,))
    for er in cursor.fetchall():
        if er["performer_id"]:
            recipients_to_notify[er["performer_id"]] = "performer"
        if er["provider_id"]:
            recipients_to_notify[er["provider_id"]] = "provider"

    # 3. Audiences with bookings on active events linked to this cause
    if change_type == "status_change":
        cursor.execute("""
        SELECT DISTINCT b.user_id
        FROM bookings b
        JOIN events e ON b.event_id = e.id
        WHERE e.cause_id = ? AND e.status NOT IN ('cancelled', 'completed')
          AND b.status = 'confirmed' AND b.user_id IS NOT NULL;
        """, (cause_id,))
        for br in cursor.fetchall():
            if br["user_id"]:
                recipients_to_notify[br["user_id"]] = "audience"

    # Validate that recipient_id exists in users table before inserting
    for uid, urole in recipients_to_notify.items():
        cursor.execute("SELECT id FROM users WHERE id = ?;", (uid,))
        if cursor.fetchone():
            notif_id = f"notif-cchg-{uuid.uuid4().hex[:8]}"
            dedup_k = f"cause.{new_values.get('status', 'modified')}:{uid}:{change_id}"
            cursor.execute("""
            INSERT OR IGNORE INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, created_at, dedup_key)
            VALUES (?, ?, ?, ?, ?, 'Just now', 0, 'alert', ?, ?);
            """, (
                notif_id,
                urole,
                uid,
                f"Cause Campaign: {cause_title}",
                notif_msg,
                now_iso,
                dedup_k,
            ))
            notification_ids.append(notif_id)

    outbox_event_type = f"cause.{new_values.get('status', 'modified')}" if change_type == "status_change" else "cause.modified"
    record_outbox_event(
        conn=conn,
        event_type=outbox_event_type,
        aggregate_type="cause",
        aggregate_id=cause_id,
        payload={
            "change_id": change_id,
            "cause_id": cause_id,
            "cause_title": cause_title,
            "actor_id": actor_id,
            "actor_name": actor_name,
            "actor_role": actor_role,
            "change_type": change_type,
            "changed_fields": changed_fields,
            "previous_values": previous_values,
            "new_values": new_values,
            "reason": reason,
            "notification_ids": notification_ids,
            "timestamp": now_iso,
        }
    )

    cursor.execute("""
    INSERT INTO cause_change_history (
        id, cause_id, actor_id, actor_name, actor_role,
        change_type, changed_fields, previous_values, new_values,
        reason, notification_refs, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """, (
        change_id,
        cause_id,
        actor_id,
        actor_name,
        actor_role,
        change_type,
        json.dumps(changed_fields),
        json.dumps(previous_values),
        json.dumps(new_values),
        reason or "Authorized cause campaign update via STAGE platform",
        json.dumps(notification_ids),
        now_iso
    ))

    return {
        "id": change_id,
        "cause_id": cause_id,
        "change_type": change_type,
        "changed_fields": changed_fields,
        "previous_values": previous_values,
        "new_values": new_values,
        "notifications_generated": len(notification_ids),
        "timestamp": now_iso,
    }


def get_cause_change_history(conn: Any, cause_id: str) -> List[Dict[str, Any]]:
    """Retrieve full chronological change history for a cause campaign."""
    ensure_cause_change_history_tables(conn)
    cursor = conn.cursor()
    cursor.execute("""
    SELECT id, cause_id, actor_id, actor_name, actor_role,
           change_type, changed_fields, previous_values, new_values,
           reason, notification_refs, created_at
    FROM cause_change_history
    WHERE cause_id = ?
    ORDER BY created_at DESC, rowid DESC;
    """, (cause_id,))
    rows = cursor.fetchall()
    results = []
    for r in rows:
        results.append({
            "id": r["id"],
            "causeId": r["cause_id"],
            "actorId": r["actor_id"],
            "actorName": r["actor_name"],
            "actorRole": r["actor_role"],
            "changeType": r["change_type"],
            "changedFields": json.loads(r["changed_fields"]) if r["changed_fields"] else [],
            "previousValues": json.loads(r["previous_values"]) if r["previous_values"] else {},
            "newValues": json.loads(r["new_values"]) if r["new_values"] else {},
            "reason": r["reason"],
            "notificationRefs": json.loads(r["notification_refs"]) if r["notification_refs"] else [],
            "createdAt": r["created_at"],
        })
    return results
