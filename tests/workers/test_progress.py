from app.schemas.experiments import (
    ExperimentProgressRead,
)


def test_progress_percentage():
    progress = ExperimentProgressRead(
        status="running",
        total_examples=100,
        processed_examples=35,
        successful_examples=33,
        failed_examples=2,
    )

    assert progress.progress_percentage == 35.0


def test_zero_examples_have_zero_progress():
    progress = ExperimentProgressRead(
        status="pending",
        total_examples=0,
        processed_examples=0,
        successful_examples=0,
        failed_examples=0,
    )

    assert progress.progress_percentage == 0.0