import logging
import random
from uuid import UUID

from celery import Task
from kombu.exceptions import OperationalError as BrokerOperationalError
from opentelemetry import propagate
from sqlalchemy.exc import OperationalError

from app.core.config import settings
from app.core.request_context import request_id_var
from app.workers.celery_app import EXECUTE_EXPERIMENT_TASK, celery_app
from app.db.session import SessionLocal

from app.adapters.litellm_adapter import LiteLLMAdapter
from app.evaluation import create_evaluation_engine
from app.experiments.evaluation_bridge import (
    ExperimentEvaluationBridge,
)
from app.experiments.prompt_renderer import PromptRenderer
from app.experiments.runner import (
    ExamplesStillLeasedError,
    ExperimentAlreadyFinishedError,
    ExperimentRunner,
    mark_experiment_failed,
)
from app.observability.tracing import get_tracer

logger = logging.getLogger(__name__)

tracer = get_tracer(__name__)

# Infrastructure errors that are usually transient: the database
# or broker connection dropped. Retrying is cheap because a retry
# keeps the task ID, so the runner resumes: finished examples are
# skipped, and saved model outputs are not generated again.
#
# Everything else (a bad dataset version, a bug) is not retried:
# repeating it would fail the same way. Provider errors are
# retried per model call by the adapter, not here, so one flaky
# example does not repeat the whole experiment.
TRANSIENT_INFRASTRUCTURE_ERRORS = (
    OperationalError,
    BrokerOperationalError,
    ConnectionError,
)

MAX_INFRASTRUCTURE_RETRIES = 3
INFRASTRUCTURE_RETRY_BASE_SECONDS = 30
INFRASTRUCTURE_RETRY_MAX_SECONDS = 300

# Times the task waits for examples leased by another worker.
# Each wait lasts until the lease expires, and an example is
# started at most max_example_attempts times, so this is a
# safety net rather than the usual limit.
MAX_LEASE_WAITS = 20


def infrastructure_retry_delay(retries: int) -> float:
    """Exponential backoff with full jitter, capped."""

    ceiling = min(
        INFRASTRUCTURE_RETRY_BASE_SECONDS * (2 ** retries),
        INFRASTRUCTURE_RETRY_MAX_SECONDS,
    )

    return random.uniform(ceiling / 2, ceiling)


@celery_app.task(
    bind=True,
    name=EXECUTE_EXPERIMENT_TASK,
    ignore_result=True,
    # The two kinds of retry below have their own limits,
    # tracked in the task's kwargs; Celery's shared counter would
    # let one use up the other's.
    max_retries=None,
)
def execute_experiment(
    self: Task,
    experiment_id: str,
    trace_context: dict[str, str] | None = None,
    request_id: str | None = None,
    infrastructure_retries: int = 0,
    lease_waits: int = 0,
):
    """
    Execute or resume an experiment in a Celery worker.

    ``trace_context`` carries the W3C trace headers captured when
    the experiment was scheduled, so the worker's spans join the
    request's trace. ``request_id`` is the scheduling request's
    ID, added to the worker's log records.
    """

    task_id = self.request.id

    log_extra = {
        "experiment_id": experiment_id,
        "celery_task_id": task_id,
        "retries": self.request.retries,
    }

    retry_kwargs = {
        "trace_context": trace_context,
        "request_id": request_id,
        "infrastructure_retries": infrastructure_retries,
        "lease_waits": lease_waits,
    }

    request_id_token = request_id_var.set(request_id)
    parent_context = propagate.extract(trace_context or {})

    db = SessionLocal()

    try:
        with tracer.start_as_current_span(
            "experiment.execute",
            context=parent_context,
        ) as span:
            span.set_attribute("experiment.id", experiment_id)
            span.set_attribute("celery.task_id", task_id)

            logger.info(
                "Background experiment task started",
                extra=log_extra,
            )

            runner = ExperimentRunner(
                db=db,
                model_adapter=LiteLLMAdapter(),
                evaluation_bridge=ExperimentEvaluationBridge(
                    create_evaluation_engine(
                        judge_model=settings.judge_model,
                        judge_api_key=settings.judge_api_key,
                    )
                ),
                prompt_renderer=PromptRenderer(),
            )

            summary = runner.run(
                experiment_id=UUID(experiment_id),
                task_id=task_id,
            )

            logger.info(
                "Background experiment task finished",
                extra={**log_extra, "status": summary["status"]},
            )

    except ExperimentAlreadyFinishedError:
        # A duplicate delivery of a task whose experiment another
        # delivery already finished.
        logger.info(
            "Experiment already finished; nothing to do",
            extra=log_extra,
        )

    except ExamplesStillLeasedError as exc:
        if lease_waits < MAX_LEASE_WAITS:
            logger.info(
                "Examples still leased by another worker; "
                "retrying when the leases expire",
                extra={
                    **log_extra,
                    "unfinished_examples": exc.unfinished,
                    "retry_after_seconds": exc.retry_after_seconds,
                },
            )

            raise self.retry(
                countdown=exc.retry_after_seconds,
                kwargs={**retry_kwargs, "lease_waits": lease_waits + 1},
            )

        _fail_experiment(db, experiment_id, task_id, log_extra)
        raise

    except TRANSIENT_INFRASTRUCTURE_ERRORS as exc:
        if infrastructure_retries < MAX_INFRASTRUCTURE_RETRIES:
            logger.warning(
                "Infrastructure unavailable; retrying experiment task",
                extra={**log_extra, "error_type": type(exc).__name__},
            )

            raise self.retry(
                exc=exc,
                countdown=infrastructure_retry_delay(infrastructure_retries),
                kwargs={
                    **retry_kwargs,
                    "infrastructure_retries": infrastructure_retries + 1,
                },
            )

        _fail_experiment(db, experiment_id, task_id, log_extra)
        raise

    except Exception:
        _fail_experiment(db, experiment_id, task_id, log_extra)
        raise

    finally:
        db.close()
        request_id_var.reset(request_id_token)


def _fail_experiment(
    db,
    experiment_id: str,
    task_id: str,
    log_extra: dict,
) -> None:
    """
    Record an unrecoverable task failure on the experiment.

    Without this, an experiment would stay ``running`` forever:
    a task that raises is acknowledged, so it is not
    redelivered. mark_experiment_failed only changes an
    experiment this task owns, so a task rejected by the
    runner's claim cannot fail another task's experiment.
    """

    logger.exception(
        "Background experiment task failed",
        extra=log_extra,
    )

    try:
        db.rollback()

        mark_experiment_failed(
            db,
            experiment_id=UUID(experiment_id),
            task_id=task_id,
        )

    except Exception:
        logger.exception(
            "Could not mark experiment as failed",
            extra=log_extra,
        )
