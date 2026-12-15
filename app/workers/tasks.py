import logging
from uuid import UUID

from celery import Task
from opentelemetry import propagate
from sqlalchemy.exc import OperationalError

from app.workers.celery_app import celery_app
from app.db.session import SessionLocal

from app.adapters.litellm_adapter import LiteLLMAdapter
from app.evaluation import create_evaluation_engine
from app.experiments.evaluation_bridge import (
    ExperimentEvaluationBridge,
)
from app.experiments.prompt_renderer import PromptRenderer
from app.experiments.runner import (
    ExperimentRunner,
    mark_experiment_failed,
)
from app.observability.tracing import get_tracer

logger = logging.getLogger(__name__)

tracer = get_tracer(__name__)

# A lost database connection is retried. Retrying is cheap
# because a retry keeps the task ID, so the runner resumes:
# completed examples are skipped, not executed again.
MAX_DATABASE_RETRIES = 3
DATABASE_RETRY_DELAY_SECONDS = 30


@celery_app.task(
    bind=True,
    name="evalforge.execute_experiment",
    ignore_result=True,
)
def execute_experiment(
    self: Task,
    experiment_id: str,
    trace_context: dict[str, str] | None = None,
):
    """
    Execute or resume an experiment in a Celery worker.

    ``trace_context`` carries the W3C trace headers injected by
    the API, so the worker's spans join the request's trace.
    """

    task_id = self.request.id

    log_extra = {
        "experiment_id": experiment_id,
        "celery_task_id": task_id,
        "retries": self.request.retries,
    }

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
                    create_evaluation_engine()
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

    except OperationalError as exc:
        if self.request.retries < MAX_DATABASE_RETRIES:
            logger.warning(
                "Database unavailable; retrying experiment task",
                extra=log_extra,
            )

            raise self.retry(
                exc=exc,
                countdown=DATABASE_RETRY_DELAY_SECONDS,
                max_retries=MAX_DATABASE_RETRIES,
            )

        _fail_experiment(db, experiment_id, task_id, log_extra)
        raise

    except Exception:
        _fail_experiment(db, experiment_id, task_id, log_extra)
        raise

    finally:
        db.close()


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
