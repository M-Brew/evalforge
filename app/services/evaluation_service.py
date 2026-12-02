from sqlalchemy.orm import Session

from app.evaluation.contracts import EvaluationOutcome
from app.models.entities import EvaluationResult


def persist_evaluation_outcomes(
    db: Session,
    experiment_result_id,
    outcomes: list[EvaluationOutcome],
) -> list[EvaluationResult]:

    records = []

    for outcome in outcomes:

        record = EvaluationResult(
            experiment_result_id=experiment_result_id,
            evaluator_name=outcome.evaluator_name,
            score=outcome.score,
            passed=outcome.passed,
            explanation=outcome.explanation,
            details=outcome.details,
        )

        records.append(record)

    db.add_all(records)

    # Send the inserts to the database without committing
    # the surrounding transaction.
    db.flush()

    return records