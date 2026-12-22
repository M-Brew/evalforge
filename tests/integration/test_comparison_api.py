"""
The comparison API's validation path, unmocked.
"""

from tests.integration.conftest import login


def test_comparison_rejects_different_dataset_versions(
    api,
    make_user,
    make_project,
    make_version,
    make_experiment,
):
    owner = make_user()
    project = make_project(owner)

    baseline = make_experiment(project, make_version(project), status="completed")
    candidate = make_experiment(project, make_version(project), status="completed")

    response = api.post(
        "/api/v1/experiments/comparisons",
        json={
            "baseline_experiment_id": str(baseline.id),
            "candidate_experiment_id": str(candidate.id),
            "score_regression_threshold": 0.05,
            "latency_regression_threshold_percentage": 20,
            "cost_regression_threshold_percentage": 20,
        },
        headers=login(api, owner),
    )

    assert response.status_code == 422
    assert response.json() == {
        "error": {
            "code": "INVALID_COMPARISON",
            "message": "Experiments must use the same dataset version.",
        }
    }
