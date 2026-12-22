from celery import Celery
from celery.signals import worker_process_init

from app.core.config import settings


# Task names, shared by the task definitions and by publishers
# (the outbox dispatcher) that send tasks by name without
# importing the worker code.
EXECUTE_EXPERIMENT_TASK = "evalforge.execute_experiment"


celery_app = Celery(
    "evalforge",
    broker=settings.redis_url,
    include=["app.workers.tasks"],
)


celery_app.conf.update(
    # Only JSON task messages are accepted.
    task_serializer="json",
    accept_content=["json"],

    # Time configuration.
    timezone="UTC",
    enable_utc=True,

    # Worker behaviour.
    worker_prefetch_multiplier=1,

    # Acknowledge a task after it finishes.
    task_acks_late=True,

    # Requeue a task if its worker process is lost.
    task_reject_on_worker_lost=True,

    # Experiment state and progress live in PostgreSQL, so no
    # result backend is configured and task results are not
    # stored.
    task_ignore_result=True,

    # With late acknowledgement, Redis redelivers any task not
    # acknowledged within the visibility timeout (default one
    # hour), even if a worker is still executing it. Because a
    # redelivered task keeps its task ID, it would pass the
    # runner's ownership check and process the same experiment
    # concurrently. The timeout must therefore exceed the
    # longest expected experiment. The trade-off: a task whose
    # whole worker machine dies is only redelivered after this
    # timeout. (A lost child process is requeued immediately
    # by task_reject_on_worker_lost.)
    broker_transport_options={
        "visibility_timeout": settings.celery_visibility_timeout_seconds,
    },
)


@worker_process_init.connect
def init_worker_process(**_kwargs) -> None:
    """
    Per-process setup for each pool process.

    The worker does not import app.main, so logging and tracing
    are configured here. This runs after the fork, so each
    process gets its own span-export thread and its own
    database connections instead of inheriting the parent's.
    """

    from app.db.session import engine
    from app.observability.logging import configure_logging
    from app.observability.tracing import configure_tracing

    # Discard connections inherited from the parent process
    # without closing them under the parent.
    engine.dispose(close=False)

    configure_logging(settings.log_level)

    configure_tracing(
        service_name=settings.worker_service_name,
        enabled=settings.otel_enabled,
        endpoint=settings.otel_exporter_endpoint,
    )
