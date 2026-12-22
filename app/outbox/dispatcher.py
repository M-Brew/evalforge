"""
Transactional outbox dispatcher.

Publishes pending outbox events to the task queue. Run it as its
own process, next to the API and the workers:

    python -m app.outbox.dispatcher

Guarantees and limits
---------------------

* Events are claimed with ``SELECT ... FOR UPDATE SKIP LOCKED``,
  so several dispatchers can run without publishing the same
  event at the same time.
* An event is marked published in the transaction that claimed
  it. If the dispatcher dies after publishing but before that
  commit, the event is published again: delivery is
  at-least-once. Workers tolerate this; the duplicate task has
  the same task ID, and per-example leases stop two workers
  executing the same example.
* A failed publish is retried with exponential backoff. After
  ``outbox_max_attempts`` failures the event is marked
  ``failed`` (dead-lettered) and its experiment is returned to
  ``pending`` so the user can schedule it again.
"""

import logging
import signal
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import Experiment, OutboxEvent
from app.observability.metrics import OUTBOX_EVENTS

logger = logging.getLogger(__name__)

EXECUTE_EXPERIMENT_EVENT = "experiment.execute"

MAX_ERROR_LENGTH = 2000


class UnknownEventTypeError(Exception):
    """No publisher handles this event type. Never retried."""


# A publisher sends one event's message to the broker; a
# dead-letter handler cleans up after an event that could not be
# published.
Publisher = Callable[[dict[str, Any]], None]
DeadLetterHandler = Callable[[Session, OutboxEvent], None]


# --- experiment.execute ----------------------------------------------


def publish_experiment_task(payload: dict[str, Any]) -> None:
    # Imported here so the module can be imported (and tested)
    # without a broker configured.
    from app.workers.celery_app import EXECUTE_EXPERIMENT_TASK, celery_app

    celery_app.send_task(
        EXECUTE_EXPERIMENT_TASK,
        args=[payload["experiment_id"]],
        kwargs={
            "trace_context": payload.get("trace_context") or {},
            "request_id": payload.get("request_id"),
        },
        task_id=payload["task_id"],
        # Fail fast when the broker is down: the outbox retries,
        # and a blocked publish would hold the event's row lock.
        retry=False,
    )


def release_unpublished_experiment(
    db: Session,
    event: OutboxEvent,
) -> None:
    """
    Return the experiment to ``pending``, if it is still queued
    for this event's task, so it can be scheduled again. Clearing
    the task ID also means that, if a message was in fact
    delivered, the worker's ownership check rejects it.
    """

    db.execute(
        update(Experiment)
        .where(
            Experiment.id == UUID(event.payload["experiment_id"]),
            Experiment.status == "queued",
            Experiment.celery_task_id == event.payload["task_id"],
        )
        .values(status="pending", celery_task_id=None)
    )


DEFAULT_PUBLISHERS: dict[str, Publisher] = {
    EXECUTE_EXPERIMENT_EVENT: publish_experiment_task,
}

DEFAULT_DEAD_LETTER_HANDLERS: dict[str, DeadLetterHandler] = {
    EXECUTE_EXPERIMENT_EVENT: release_unpublished_experiment,
}


# --- Dispatching -----------------------------------------------------


@dataclass
class DispatchSummary:
    published: int = 0
    retried: int = 0
    dead_lettered: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def processed(self) -> int:
        return self.published + self.retried + self.dead_lettered


def retry_delay_seconds(attempts: int) -> int:
    """2, 4, 8... seconds, capped."""

    return min(
        2 ** attempts,
        settings.outbox_retry_backoff_max_seconds,
    )


def dispatch_pending_events(
    db: Session,
    *,
    publishers: dict[str, Publisher] | None = None,
    dead_letter_handlers: dict[str, DeadLetterHandler] | None = None,
    batch_size: int | None = None,
    max_attempts: int | None = None,
) -> DispatchSummary:
    """
    Publish one batch of due events, in creation order.

    Stops at the first failed publish: the broker is most likely
    unavailable, and the rest of the batch would fail too.
    """

    publishers = publishers or DEFAULT_PUBLISHERS
    dead_letter_handlers = (
        dead_letter_handlers or DEFAULT_DEAD_LETTER_HANDLERS
    )
    batch_size = batch_size or settings.outbox_batch_size
    max_attempts = max_attempts or settings.outbox_max_attempts

    summary = DispatchSummary()
    now = datetime.now(timezone.utc)

    try:
        events = db.scalars(
            select(OutboxEvent)
            .where(
                OutboxEvent.status == "pending",
                OutboxEvent.available_at <= now,
            )
            .order_by(OutboxEvent.created_at, OutboxEvent.id)
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        ).all()

        for event in events:
            log_extra = {
                "outbox_event_id": str(event.id),
                "event_type": event.event_type,
                "experiment_id": event.payload.get("experiment_id"),
                "celery_task_id": event.payload.get("task_id"),
                "request_id": event.payload.get("request_id"),
            }

            try:
                publisher = publishers.get(event.event_type)

                if publisher is None:
                    raise UnknownEventTypeError(
                        f"No publisher for event type "
                        f"'{event.event_type}'."
                    )

                publisher(event.payload)

            except Exception as exc:
                event.attempts += 1
                event.last_error = (
                    f"{type(exc).__name__}: {exc}"[:MAX_ERROR_LENGTH]
                )
                summary.errors.append(event.last_error)

                permanent = isinstance(exc, UnknownEventTypeError)

                if permanent or event.attempts >= max_attempts:
                    event.status = "failed"
                    summary.dead_lettered += 1

                    handler = dead_letter_handlers.get(event.event_type)

                    if handler is not None:
                        handler(db, event)

                    OUTBOX_EVENTS.labels(
                        event_type=event.event_type,
                        outcome="dead_lettered",
                    ).inc()

                    logger.error(
                        "Outbox event dead-lettered",
                        extra={**log_extra, "attempts": event.attempts},
                    )

                else:
                    event.available_at = now + timedelta(
                        seconds=retry_delay_seconds(event.attempts)
                    )
                    summary.retried += 1

                    OUTBOX_EVENTS.labels(
                        event_type=event.event_type,
                        outcome="retried",
                    ).inc()

                    logger.warning(
                        "Outbox event publish failed; will retry",
                        extra={**log_extra, "attempts": event.attempts},
                    )

                if not permanent:
                    break

                continue

            event.status = "published"
            event.published_at = datetime.now(timezone.utc)
            summary.published += 1

            OUTBOX_EVENTS.labels(
                event_type=event.event_type,
                outcome="published",
            ).inc()

            logger.info("Outbox event published", extra=log_extra)

        db.commit()

    except Exception:
        db.rollback()
        raise

    return summary


# --- Process ---------------------------------------------------------


class _Stopper:
    def __init__(self) -> None:
        self.stopping = False

    def stop(self, *_args) -> None:
        self.stopping = True


def run_forever(
    session_factory: Callable[[], Session] | None = None,
    *,
    poll_interval: float | None = None,
) -> None:
    """
    Dispatch events until SIGINT or SIGTERM. A full batch is
    followed immediately by the next; otherwise the dispatcher
    sleeps for the poll interval.
    """

    if session_factory is None:
        from app.db.session import SessionLocal

        session_factory = SessionLocal

    poll_interval = poll_interval or settings.outbox_poll_interval_seconds

    stopper = _Stopper()
    signal.signal(signal.SIGTERM, stopper.stop)
    signal.signal(signal.SIGINT, stopper.stop)

    logger.info("Outbox dispatcher started")

    while not stopper.stopping:
        try:
            with session_factory() as db:
                summary = dispatch_pending_events(db)

        except Exception:
            # Usually the database is unavailable. Keep running;
            # pending events stay in PostgreSQL.
            logger.exception("Outbox dispatch failed")
            summary = DispatchSummary()
            time.sleep(min(poll_interval * 5, 30))
            continue

        batch_full = (
            summary.published == settings.outbox_batch_size
        )

        if not batch_full:
            time.sleep(poll_interval)

    logger.info("Outbox dispatcher stopped")


def main() -> None:
    from app.observability.logging import configure_logging

    configure_logging(settings.log_level)
    run_forever()


if __name__ == "__main__":
    main()
