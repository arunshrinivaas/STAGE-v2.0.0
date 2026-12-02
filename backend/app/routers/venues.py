import json
import time
from fastapi import APIRouter, HTTPException, Depends, Header
from typing import List, Optional, Any, Tuple, Dict
from app.database import get_db
from app.schemas.venue import (
    VenueCreate,
    VenueResponse,
    VenueLocation,
    VenueCapacity,
    VenueHost,
    VenueAvailabilityUpdate,
    VenueStatusActionRequest,
)
from app.services import venue_cache
from app.services.venue_cache import invalidate_venue_cache
from app.services.outbox import record_outbox_event
from app.services.auth import require_role, get_user_by_token, get_current_user

router = APIRouter(prefix="/api/venues", tags=["Venues"])

@router.get("/cache/stats")
def get_venue_cache_stats():
    """Retrieve operational cache statistics for venue discovery."""
    return venue_cache.get_cache_stats()

def resolve_venue_image_url(image_url: str | None, venue_type: str, venue_id: str = "") -> str:
    """Resolve category-matched, high-resolution aesthetic imagery when image_url is missing or empty."""
    if image_url and image_url.strip():
        return image_url.strip()

    t = (venue_type or "").lower()
    if "amphitheater" in t or "outdoor" in t or "seaside" in t:
        return "https://images.unsplash.com/photo-1524368535928-5b5e00ddc76b?w=900&auto=format&fit=crop&q=85"
    if "loft" in t or "warehouse" in t or "industrial" in t:
        return "https://images.unsplash.com/photo-1519750157634-b6d493a0f77c?w=900&auto=format&fit=crop&q=85"
    if "garden" in t or "courtyard" in t:
        return "https://images.unsplash.com/photo-1540039155733-5bb30b53aa14?w=900&auto=format&fit=crop&q=85"
    if "cellar" in t or "listening" in t or "underground" in t:
        return "https://images.unsplash.com/photo-1517457373958-b7bdd4587205?w=900&auto=format&fit=crop&q=85"
    if "pavilion" in t or "mandapam" in t or "heritage" in t:
        return "https://images.unsplash.com/photo-1514525253161-7a46d19cd819?w=900&auto=format&fit=crop&q=85"

    return "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?w=900&auto=format&fit=crop&q=85"

def row_to_venue(r) -> VenueResponse:
    suitable_cats = json.loads(r["suitable_categories"]) if r["suitable_categories"] else []
    amenities_list = json.loads(r["amenities"]) if r["amenities"] else []
    resolved_image = resolve_venue_image_url(r["image_url"], r["venue_type"], r["id"])
    keys = set(r.keys())
    return VenueResponse(
        id=r["id"],
        name=r["name"],
        venueType=r["venue_type"],
        location=VenueLocation(
            address=r["address"],
            neighborhood=r["neighborhood"],
            city=r["city"],
        ),
        capacity=VenueCapacity(
            seated=r["seated_capacity"],
            standing=r["standing_capacity"],
            formatted=r["formatted_capacity"],
        ),
        suitableCategories=suitable_cats,
        amenities=amenities_list,
        availabilityNotice=r["availability_notice"],
        availabilityStatus=r["availability_status"],
        host=VenueHost(
            name=r["host_name"],
            role=r["host_role"],
            policy=r["host_policy"],
        ),
        imageUrl=resolved_image,
        isDemonstration=bool(r["is_demonstration"]),
        provider_id=r["provider_id"] if "provider_id" in keys else None,
        isPublished=bool(r["is_published"]) if "is_published" in keys and r["is_published"] is not None else True,
        status=r["status"] if "status" in keys and r["status"] else "published",
        statusReason=r["status_reason"] if "status_reason" in keys and r["status_reason"] else None,
        updatedAt=str(r["updated_at"]) if "updated_at" in keys and r["updated_at"] else None,
    )

@router.get("", response_model=List[VenueResponse])
def get_venues():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM stage_venues ORDER BY created_at DESC;")
        rows = cursor.fetchall()
        return [row_to_venue(r) for r in rows]

@router.get("/{venue_id}", response_model=VenueResponse)
def get_venue(venue_id: str):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM stage_venues WHERE id = ?;", (venue_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Venue not found")
        return row_to_venue(row)

@router.post("", response_model=VenueResponse, status_code=201)
def create_venue(
    payload: VenueCreate,
    current_user: dict = Depends(require_role(["provider"])),
):
    venue_id = f"venue-{int(time.time() * 1000)}"

    with get_db() as conn:
        cursor = conn.cursor()
        # Check duplicate by name
        cursor.execute("SELECT id FROM stage_venues WHERE LOWER(name) = LOWER(?);", (payload.name.strip(),))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="A venue with this name already exists")

        final_image_url = resolve_venue_image_url(payload.imageUrl, payload.venueType, venue_id)
        raw_provider_id = current_user.get("id")
        provider_id = None
        if raw_provider_id:
            cursor.execute("SELECT id FROM users WHERE id = ?;", (raw_provider_id,))
            if cursor.fetchone():
                provider_id = raw_provider_id

        cursor.execute("PRAGMA table_info(stage_venues);")
        venue_cols = {col["name"] for col in cursor.fetchall()}

        if "provider_id" in venue_cols:
            cursor.execute("""
            INSERT INTO stage_venues (
                id, name, venue_type, address, neighborhood, city,
                seated_capacity, standing_capacity, formatted_capacity,
                suitable_categories, amenities, availability_notice,
                availability_status, host_name, host_role, host_policy,
                image_url, is_demonstration, provider_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?);
            """, (
                venue_id,
                payload.name,
                payload.venueType,
                payload.location.address,
                payload.location.neighborhood,
                payload.location.city,
                payload.capacity.seated,
                payload.capacity.standing,
                payload.capacity.formatted,
                json.dumps(payload.suitableCategories),
                json.dumps(payload.amenities),
                payload.availabilityNotice or "Open for Weekend Dusk & Evening slots",
                payload.availabilityStatus or "open_slots",
                payload.host.name,
                payload.host.role,
                payload.host.policy,
                final_image_url,
                provider_id,
            ))
        else:
            cursor.execute("""
            INSERT INTO stage_venues (
                id, name, venue_type, address, neighborhood, city,
                seated_capacity, standing_capacity, formatted_capacity,
                suitable_categories, amenities, availability_notice,
                availability_status, host_name, host_role, host_policy,
                image_url, is_demonstration
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1);
            """, (
                venue_id,
                payload.name,
                payload.venueType,
                payload.location.address,
                payload.location.neighborhood,
                payload.location.city,
                payload.capacity.seated,
                payload.capacity.standing,
                payload.capacity.formatted,
                json.dumps(payload.suitableCategories),
                json.dumps(payload.amenities),
                payload.availabilityNotice or "Open for Weekend Dusk & Evening slots",
                payload.availabilityStatus or "open_slots",
                payload.host.name,
                payload.host.role,
                payload.host.policy,
                final_image_url,
            ))

        # Push targeted notification for Stage Provider (only if user exists in users table)
        if provider_id:
            notif_id = f"notif-ven-{int(time.time() * 1000)}"
            dedup = f"venue.created:{provider_id}:{venue_id}"
            cursor.execute("""
            INSERT OR IGNORE INTO notifications (
                id, role, recipient_id, title, message, timestamp, read, type,
                source_entity_id, source_entity_type, dedup_key, created_at
            ) VALUES (?, 'provider', ?, 'Venue Listed Successfully', ?, 'Just now', 0, 'system', ?, 'venue', ?, CURRENT_TIMESTAMP);
            """, (notif_id, provider_id, f"'{payload.name}' is now active for performer discovery.", venue_id, dedup))

        # Increment durable cache generation in the SAME database transaction
        venue_cache.increment_durable_generation(conn, namespace="venues")

        # Record transactional outbox event for Kafka publication
        record_outbox_event(
            conn=conn,
            event_type="venue.created",
            aggregate_type="venue",
            aggregate_id=venue_id,
            payload={
                "id": venue_id,
                "name": payload.name,
                "venue_type": payload.venueType,
                "city": payload.location.city,
                "neighborhood": payload.location.neighborhood,
                "seated_capacity": payload.capacity.seated,
                "standing_capacity": payload.capacity.standing,
                "suitable_categories": payload.suitableCategories,
                "amenities": payload.amenities,
                "host_name": payload.host.name,
            },
        )

        cursor.execute("SELECT * FROM stage_venues WHERE id = ?;", (venue_id,))
        row = cursor.fetchone()

    # Invalidate venue search cache strictly after successful DB insert
    invalidate_venue_cache()

    return row_to_venue(row)

@router.put("/{venue_id}", response_model=VenueResponse)
def update_venue(
    venue_id: str,
    payload: VenueCreate,
    authorization: Optional[str] = Header(None),
):
    """Update a stage venue with strict host authority validation and outbox tracking."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Please provide a valid Bearer token."
        )

    token = authorization.split("Bearer ", 1)[1].strip()
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session token."
        )

    actor_id = user["id"]
    actor_name = user["name"]
    actor_role = user.get("session_role") or user["role"]
    if actor_role not in ("provider", "admin"):
        raise HTTPException(
            status_code=403,
            detail=f"Forbidden: Role '{actor_role}' is not authorized to edit venue spaces."
        )

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM stage_venues WHERE id = ?;", (venue_id,))
        existing = cursor.fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail=f"Venue '{venue_id}' not found.")

        existing_keys = set(existing.keys())
        provider_id = existing["provider_id"] if "provider_id" in existing_keys else None

        # Strict Server-Side Ownership Verification: ID-based only, strictly no display-name or domain matching
        if actor_role != "admin":
            if provider_id and provider_id != actor_id:
                raise HTTPException(
                    status_code=403,
                    detail="Forbidden: You do not have ownership rights to edit this venue space."
                )
            if not provider_id:
                raise HTTPException(
                    status_code=403,
                    detail="Forbidden: Unassigned legacy venue spaces can only be modified by an authorized administrator."
                )

        # Ensure image URL
        resolved_img = resolve_venue_image_url(payload.imageUrl, payload.venueType, venue_id)

        update_provider_sql = ""
        update_params = [
            payload.name, payload.venueType, payload.location.address, payload.location.neighborhood, payload.location.city,
            payload.capacity.seated, payload.capacity.standing, payload.capacity.formatted,
            json.dumps(payload.suitableCategories), json.dumps(payload.amenities),
            payload.availabilityNotice, payload.availabilityStatus,
            payload.host.name, payload.host.role, payload.host.policy,
            resolved_img,
        ]

        if "provider_id" in existing_keys:
            new_provider_id = provider_id
            update_provider_sql = ", provider_id = ?"
            update_params.append(new_provider_id)

        update_params.append(venue_id)

        cursor.execute(f"""
        UPDATE stage_venues SET
            name = ?, venue_type = ?, address = ?, neighborhood = ?, city = ?,
            seated_capacity = ?, standing_capacity = ?, formatted_capacity = ?,
            suitable_categories = ?, amenities = ?, availability_notice = ?,
            availability_status = ?, host_name = ?, host_role = ?, host_policy = ?,
            image_url = ?{update_provider_sql}
        WHERE id = ?;
        """, tuple(update_params))

        record_outbox_event(
            conn=conn,
            event_type="venue.modified",
            aggregate_type="venue",
            aggregate_id=venue_id,
            payload={"venue_id": venue_id, "name": payload.name, "actor_id": actor_id}
        )

        cursor.execute("SELECT * FROM stage_venues WHERE id = ?;", (venue_id,))
        row = cursor.fetchone()

    invalidate_venue_cache()
    return row_to_venue(row)


def _authorize_venue_provider(venue: Any, user: dict):
    actor_id = user.get("id")
    actor_name = user.get("name") or "Venue Host"
    actor_role = user.get("session_role") or user.get("role")
    is_admin = bool(user.get("is_admin")) or actor_role == "admin"

    if is_admin:
        return (actor_id or "admin", actor_name, "admin")

    if actor_role != "provider":
        raise HTTPException(
            status_code=403,
            detail=f"Forbidden: Role '{actor_role}' is not authorized to manage venue spaces."
        )

    keys = set(venue.keys()) if hasattr(venue, "keys") else ()
    provider_id = venue["provider_id"] if "provider_id" in keys else None

    if provider_id:
        if provider_id != actor_id:
            raise HTTPException(
                status_code=403,
                detail="Forbidden: You do not have ownership rights to manage this venue space."
            )
    else:
        raise HTTPException(
            status_code=403,
            detail="Forbidden: Unassigned legacy venue spaces can only be modified by an authorized administrator."
        )

    return (actor_id, actor_name, actor_role)


@router.patch("/{venue_id}/availability", response_model=VenueResponse)
def update_venue_availability(
    venue_id: str,
    payload: VenueAvailabilityUpdate,
    authorization: Optional[str] = Header(None),
):
    """
    Update venue availability status, notice, or blocked dates without submitting full venue payload.
    Strictly verifies provider ownership and rejects date blocking conflicts with active scheduled events.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required. Please provide a valid Bearer token.")

    token = authorization.split("Bearer ", 1)[1].strip()
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired session token.")

    now_iso = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM stage_venues WHERE id = ?;", (venue_id,))
        venue = cursor.fetchone()
        if not venue:
            raise HTTPException(status_code=404, detail="Venue not found")

        actor_id, actor_name, actor_role = _authorize_venue_provider(venue, user)

        # Validate conflicting reservations on blocked dates
        if payload.blockedDates:
            for b_date in payload.blockedDates:
                cursor.execute("""
                SELECT id, title, date FROM events
                WHERE venue_id = ? AND date = ? AND status NOT IN ('cancelled', 'withdrawn');
                """, (venue_id, b_date))
                conflict = cursor.fetchone()
                if conflict:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Cannot block date '{b_date}': Confirmed event '{conflict['title']}' is already scheduled on this date."
                    )

        updates = []
        params = []

        if payload.availabilityStatus is not None:
            updates.append("availability_status = ?")
            params.append(payload.availabilityStatus)

        if payload.availabilityNotice is not None:
            updates.append("availability_notice = ?")
            params.append(payload.availabilityNotice)

        # Append to status history
        hist = []
        v_keys = set(venue.keys()) if hasattr(venue, "keys") else ()
        if "status_history" in v_keys and venue["status_history"]:
            try:
                hist = json.loads(venue["status_history"])
            except Exception:
                hist = []

        hist.append({
            "timestamp": now_iso,
            "action": "availability_updated",
            "actorId": actor_id,
            "actorName": actor_name,
            "actorRole": actor_role,
            "status": venue["status"] if "status" in v_keys else "published",
            "availabilityStatus": payload.availabilityStatus or venue["availability_status"],
            "reason": payload.reason or "Availability updated by venue host.",
        })

        updates.append("status_history = ?")
        params.append(json.dumps(hist))
        updates.append("updated_at = ?")
        params.append(now_iso)

        params.append(venue_id)
        cursor.execute(f"UPDATE stage_venues SET {', '.join(updates)} WHERE id = ?;", params)

        record_outbox_event(
            conn=conn,
            event_type="venue.availability_updated",
            aggregate_type="venue",
            aggregate_id=venue_id,
            payload={
                "id": venue_id,
                "name": venue["name"],
                "availability_status": payload.availabilityStatus or venue["availability_status"],
                "availability_notice": payload.availabilityNotice or venue["availability_notice"],
                "blocked_dates": payload.blockedDates,
                "actor_id": actor_id,
                "timestamp": now_iso,
            }
        )

        venue_cache.increment_durable_generation(conn, namespace="venues")
        cursor.execute("SELECT * FROM stage_venues WHERE id = ?;", (venue_id,))
        updated_row = cursor.fetchone()

    invalidate_venue_cache()
    return row_to_venue(updated_row)


@router.post("/{venue_id}/unpublish", response_model=VenueResponse)
def unpublish_venue(
    venue_id: str,
    payload: Optional[VenueStatusActionRequest] = None,
    authorization: Optional[str] = Header(None),
):
    """
    Unpublish a venue space.
    Only venue owner or authorized administrator.
    Unpublished venues cannot accept new pitches or new events, while preserving existing confirmed events.
    Idempotent if already unpublished.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required. Please provide a valid Bearer token.")

    token = authorization.split("Bearer ", 1)[1].strip()
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired session token.")

    now_iso = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM stage_venues WHERE id = ?;", (venue_id,))
        venue = cursor.fetchone()
        if not venue:
            raise HTTPException(status_code=404, detail="Venue not found")

        actor_id, actor_name, actor_role = _authorize_venue_provider(venue, user)

        v_keys = set(venue.keys()) if hasattr(venue, "keys") else ()
        curr_status = venue["status"] if "status" in v_keys else "published"
        curr_pub = venue["is_published"] if "is_published" in v_keys else 1

        # Idempotent return
        if curr_status == "unpublished" and curr_pub == 0:
            return row_to_venue(venue)

        reason = payload.reason if payload and payload.reason else "Venue unpublished by host"

        hist = []
        if "status_history" in v_keys and venue["status_history"]:
            try:
                hist = json.loads(venue["status_history"])
            except Exception:
                hist = []

        hist.append({
            "timestamp": now_iso,
            "action": "unpublish",
            "fromStatus": curr_status,
            "toStatus": "unpublished",
            "actorId": actor_id,
            "actorName": actor_name,
            "actorRole": actor_role,
            "reason": reason,
        })

        cursor.execute("""
        UPDATE stage_venues
        SET is_published = 0, status = 'unpublished', status_reason = ?,
            status_history = ?, updated_at = ?
        WHERE id = ?;
        """, (reason, json.dumps(hist), now_iso, venue_id))

        # Targeted notification to provider
        if actor_id:
            cursor.execute("SELECT id FROM users WHERE id = ?;", (actor_id,))
            if cursor.fetchone():
                notif_id = f"notif-unpub-{int(time.time() * 1000)}"
                cursor.execute("""
                INSERT OR IGNORE INTO notifications (id, role, recipient_id, title, message, timestamp, read, type, created_at, dedup_key)
                VALUES (?, 'provider', ?, 'Venue Space Unpublished', ?, 'Just now', 0, 'alert', ?, ?);
                """, (
                    notif_id,
                    actor_id,
                    f"'{venue['name']}' has been unpublished. Existing confirmed bookings are preserved; new pitches and events are closed.",
                    now_iso,
                    f"venue.unpublished:{actor_id}:{venue_id}"
                ))

        record_outbox_event(
            conn=conn,
            event_type="venue.unpublished",
            aggregate_type="venue",
            aggregate_id=venue_id,
            payload={
                "id": venue_id,
                "name": venue["name"],
                "status": "unpublished",
                "reason": reason,
                "actor_id": actor_id,
                "timestamp": now_iso,
            }
        )

        venue_cache.increment_durable_generation(conn, namespace="venues")
        cursor.execute("SELECT * FROM stage_venues WHERE id = ?;", (venue_id,))
        updated_row = cursor.fetchone()

    invalidate_venue_cache()
    return row_to_venue(updated_row)


@router.post("/{venue_id}/publish", response_model=VenueResponse)
def publish_venue(
    venue_id: str,
    payload: Optional[VenueStatusActionRequest] = None,
    authorization: Optional[str] = Header(None),
):
    """
    Publish or resume an unpublished venue space.
    Only venue owner or authorized administrator.
    Idempotent if already published.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required. Please provide a valid Bearer token.")

    token = authorization.split("Bearer ", 1)[1].strip()
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired session token.")

    now_iso = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM stage_venues WHERE id = ?;", (venue_id,))
        venue = cursor.fetchone()
        if not venue:
            raise HTTPException(status_code=404, detail="Venue not found")

        actor_id, actor_name, actor_role = _authorize_venue_provider(venue, user)

        v_keys = set(venue.keys()) if hasattr(venue, "keys") else ()
        curr_status = venue["status"] if "status" in v_keys else "published"
        curr_pub = venue["is_published"] if "is_published" in v_keys else 1

        # Idempotent return
        if curr_status == "published" and curr_pub == 1:
            return row_to_venue(venue)

        reason = payload.reason if payload and payload.reason else "Venue published by host"

        hist = []
        if "status_history" in v_keys and venue["status_history"]:
            try:
                hist = json.loads(venue["status_history"])
            except Exception:
                hist = []

        hist.append({
            "timestamp": now_iso,
            "action": "publish",
            "fromStatus": curr_status,
            "toStatus": "published",
            "actorId": actor_id,
            "actorName": actor_name,
            "actorRole": actor_role,
            "reason": reason,
        })

        cursor.execute("""
        UPDATE stage_venues
        SET is_published = 1, status = 'published', status_reason = ?,
            status_history = ?, updated_at = ?
        WHERE id = ?;
        """, (reason, json.dumps(hist), now_iso, venue_id))

        record_outbox_event(
            conn=conn,
            event_type="venue.published",
            aggregate_type="venue",
            aggregate_id=venue_id,
            payload={
                "id": venue_id,
                "name": venue["name"],
                "status": "published",
                "reason": reason,
                "actor_id": actor_id,
                "timestamp": now_iso,
            }
        )

        venue_cache.increment_durable_generation(conn, namespace="venues")
        cursor.execute("SELECT * FROM stage_venues WHERE id = ?;", (venue_id,))
        updated_row = cursor.fetchone()

    invalidate_venue_cache()
    return row_to_venue(updated_row)
