"""STAGE Platform — Background Transactional Outbox Publisher.

Periodically polls unpublished outbox records from SQLite and relays them to
Apache Kafka. Ensures reliable at-least-once delivery with confirmation-based
marking of published_at timestamps.

Hardened in Phase 3.1:
- Atomic database-level claim batches with unique publisher identity (publisher_id).
- Lease expiration for recovery if a publisher worker crashes mid-flight.
- Network calls to Kafka occur outside SQLite transactions (never holding DB locks).
- Failure recording automatically transitions poison events to 'dead_letter' upon reaching max attempts.
"""
import os
import time
import uuid
import socket
import logging
import threading
from typing import Optional

from app.config import settings
from app.database import get_db
from app.services.outbox import (
    claim_pending_outbox_batch,
    get_pending_outbox_events,
    mark_outbox_event_published,
    record_outbox_publish_failure,
)
from app.services.kafka_producer import kafka_producer

logger = logging.getLogger(__name__)


class OutboxPublisher:
    """Manages background polling and publishing of SQLite transactional outbox events."""

    def __init__(self, publisher_id: Optional[str] = None):
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._running = False
        hostname = socket.gethostname() if hasattr(socket, "gethostname") else "localhost"
        self.publisher_id = publisher_id or f"pub-{hostname}:{os.getpid()}:{uuid.uuid4().hex[:6]}"

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        """Start the background outbox publisher thread."""
        with self._lock:
            if self._running:
                return

            self._stop_event.clear()
            self._running = True
            self._thread = threading.Thread(
                target=self._run_loop,
                name=f"stage-outbox-publisher-{self.publisher_id}",
                daemon=True,
            )
            self._thread.start()
            logger.info("Background transactional outbox publisher [%s] started.", self.publisher_id)

    def stop(self, timeout: float = 3.0) -> None:
        """Signal publisher to stop and wait for current batch completion."""
        with self._lock:
            if not self._running:
                return

            self._stop_event.set()
            if self._thread is not None:
                self._thread.join(timeout=timeout)
                self._thread = None
            self._running = False
            logger.info("Background transactional outbox publisher [%s] stopped.", self.publisher_id)

    def publish_pending_batch(self, limit: Optional[int] = None) -> int:
        """Process a single batch of pending outbox events.

        Returns:
            Number of successfully published events.
        """
        batch_size = limit or settings.kafka_outbox_batch_size
        success_count = 0

        # Step 1: Claim batch inside short DB transaction
        claimed_events = []
        try:
            with get_db() as conn:
                max_retries = getattr(settings, "kafka_outbox_max_attempts", 10)
                claimed_events = claim_pending_outbox_batch(
                    conn=conn,
                    publisher_id=self.publisher_id,
                    limit=batch_size,
                    claim_timeout_seconds=30,
                    max_attempts=max_retries,
                )
        except Exception as exc:
            logger.warning("Outbox publisher [%s] failed to claim batch (%s).", self.publisher_id, type(exc).__name__)
            return 0

        if not claimed_events:
            return 0

        # Step 2: Relay to Kafka outside database write transaction
        for ev in claimed_events:
            if self._stop_event.is_set():
                break

            event_id = ev["event_id"]
            try:
                # Network call to Kafka
                kafka_producer.publish_event(
                    event_dict=ev,
                    topic=settings.kafka_topic,
                    timeout=3.0,
                )

                # Step 3: Mark published inside short DB transaction
                with get_db() as conn:
                    mark_outbox_event_published(conn, event_id, publisher_id=self.publisher_id)
                success_count += 1
            except Exception as exc:
                # Step 4: Record failure / dead-letter inside short DB transaction
                try:
                    with get_db() as conn:
                        max_retries = getattr(settings, "kafka_outbox_max_attempts", 10)
                        record_outbox_publish_failure(
                            conn=conn,
                            event_id=event_id,
                            error_message=str(exc),
                            max_attempts=max_retries,
                            publisher_id=self.publisher_id,
                        )
                except Exception as db_exc:
                    logger.warning("Failed to record failure for event %s (%s).", event_id, type(db_exc).__name__)

                logger.warning(
                    "Failed to publish outbox event %s to Kafka (%s).",
                    event_id,
                    type(exc).__name__,
                )

        return success_count

    def _run_loop(self) -> None:
        """Background worker thread execution loop."""
        poll_interval = settings.kafka_outbox_poll_interval_seconds
        while not self._stop_event.is_set():
            try:
                published = self.publish_pending_batch()
                # If we published a full batch, poll again quickly; otherwise wait interval
                wait_time = 0.05 if published >= settings.kafka_outbox_batch_size else poll_interval
                self._stop_event.wait(wait_time)
            except Exception as exc:
                logger.warning("Unexpected error in outbox publisher loop (%s).", type(exc).__name__)
                self._stop_event.wait(poll_interval)


# Module singleton
outbox_publisher = OutboxPublisher()
