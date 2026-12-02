"""STAGE Platform — Event Observability API.

Provides real-time metrics for the transactional event outbox, dead-letter queue,
and Apache Kafka consumer groups. Hardened with administrative access control
and safe re-drive operations.
"""
from typing import Optional, Dict, Any, List
from pydantic import BaseModel
from fastapi import APIRouter, HTTPException, Depends
from app.database import get_db
from app.config import settings
from app.services.outbox import (
    get_outbox_metrics,
    redrive_outbox_event,
    get_dead_letter_events,
)
from app.services.kafka_consumers import (
    consumer_manager,
    get_consumer_metrics,
    get_consumer_dead_letter_events,
    resolve_consumer_dead_letter_event,
    get_analytics_summary,
)
from app.services.kafka_producer import kafka_producer
from app.services.auth import require_role

router = APIRouter(prefix="/api/events", tags=["Kafka & Outbox Observability"])


class OutboxRedriveRequest(BaseModel):
    reason: Optional[str] = None


class ConsumerFailureResolveRequest(BaseModel):
    action: str = "resolved"  # "resolved" or "ignored"
    note: Optional[str] = None


@router.get("/stats")
def get_event_stats():
    """Retrieve high-level operational status for outbox publication and consumer processing."""
    with get_db() as conn:
        outbox_stats = get_outbox_metrics(conn)
        consumer_stats = get_consumer_metrics(conn)

    connected = kafka_producer.is_connected(timeout=1.0)
    return {
        "status": "healthy" if connected else "degraded",
        "kafka_connected": connected,
        "broker": settings.kafka_bootstrap_servers,
        "topic": settings.kafka_topic,
        "outbox": {
            "pending_count": outbox_stats["pending_count"],
            "published_count": outbox_stats["published_count"],
            "failed_count": outbox_stats["failed_count"],
            "dead_letter_count": outbox_stats["dead_letter_count"],
            "total_count": outbox_stats["total_count"],
        },
        "consumers": consumer_stats,
    }


@router.get("/consumers/stats")
def get_admin_consumer_metrics(
    current_user: dict = Depends(require_role(["admin"])),
):
    """
    Retrieve comprehensive operational metrics for Kafka consumer groups.
    Restricted to trusted administrators only.
    """
    with get_db() as conn:
        connected = kafka_producer.is_connected(timeout=1.0)
        consumer_metrics = consumer_manager.get_all_metrics(conn)
        outbox_stats = get_outbox_metrics(conn)
        analytics_stats = get_analytics_summary(conn)
        return {
            "status": "healthy" if connected else "degraded",
            "kafka_connected": connected,
            "broker": settings.kafka_bootstrap_servers,
            "topic": settings.kafka_topic,
            "consumer_groups": consumer_metrics,
            "outbox": {
                "pending_count": outbox_stats["pending_count"],
                "failed_count": outbox_stats["failed_count"],
                "dead_letter_count": outbox_stats["dead_letter_count"],
            },
            "analytics": analytics_stats,
        }


@router.get("/consumers/failures")
def list_consumer_failures(
    consumer_group: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = "unresolved",
    limit: int = 50,
    offset: int = 0,
    current_user: dict = Depends(require_role(["admin"])),
):
    """
    List failed, missing-entity, or dead-lettered consumer events for administrative inspection.
    Restricted to trusted administrators only.
    """
    with get_db() as conn:
        return get_consumer_dead_letter_events(
            conn=conn,
            consumer_group=consumer_group,
            category=category,
            status=status,
            limit=limit,
            offset=offset,
        )


@router.post("/consumers/failures/{failure_id}/resolve")
def resolve_consumer_failure(
    failure_id: str,
    payload: Optional[ConsumerFailureResolveRequest] = None,
    current_user: dict = Depends(require_role(["admin"])),
):
    """
    Administratively mark a consumer dead-letter event as resolved or ignored.
    Restricted to trusted administrators only.
    """
    action = payload.action if payload and payload.action else "resolved"
    note = payload.note if payload and payload.note else None
    with get_db() as conn:
        try:
            result = resolve_consumer_dead_letter_event(
                conn=conn,
                failure_id=failure_id,
                resolved_by=current_user.get("id", "admin"),
                action=action,
                note=note,
            )
            return {
                "status": "success",
                "message": f"Consumer failure '{failure_id}' has been marked '{action}'.",
                "failure": result,
            }
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Consumer failure record '{failure_id}' not found.")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))


@router.get("/analytics/summary")
def get_platform_analytics_summary(
    current_user: dict = Depends(require_role(["admin"])),
):
    """
    Retrieve aggregated platform event analytics.
    Restricted to trusted administrators only.
    """
    with get_db() as conn:
        return get_analytics_summary(conn)


@router.get("/outbox/stats")
def get_admin_outbox_metrics(
    current_user: dict = Depends(require_role(["admin"])),
):
    """
    Retrieve comprehensive administrative operational metrics.
    Restricted to trusted administrators only.
    """
    with get_db() as conn:
        return get_outbox_metrics(conn)


@router.get("/outbox/dead-letter")
def list_dead_letter_events(
    limit: int = 50,
    current_user: dict = Depends(require_role(["admin"])),
):
    """
    List dead-lettered events for administrative inspection.
    Restricted to trusted administrators only.
    """
    with get_db() as conn:
        return get_dead_letter_events(conn, limit=limit)


@router.post("/outbox/{event_id}/redrive")
def redrive_event(
    event_id: str,
    payload: Optional[OutboxRedriveRequest] = None,
    current_user: dict = Depends(require_role(["admin"])),
):
    """
    Safely re-drive a failed or dead-lettered outbox event.
    Restricted to trusted administrators only.
    Guarantees:
    - Never modifies business payload.
    - Rejects already-published events (HTTP 400).
    - Resets attempts to 0 and status to 'pending'.
    - Records audit history in outbox_redrive_history.
    """
    reason = payload.reason if payload and payload.reason else None
    with get_db() as conn:
        try:
            result = redrive_outbox_event(
                conn=conn,
                event_id=event_id,
                redriven_by=current_user.get("id", "admin"),
                reason=reason,
            )
            return {
                "status": "success",
                "message": f"Outbox event '{event_id}' has been reset to pending for re-drive.",
                "redrive": result,
            }
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Outbox event '{event_id}' not found.")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
