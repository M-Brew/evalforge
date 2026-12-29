from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.evaluation.evaluators.exact_match import ExactMatchEvaluator
from app.main import app
from app.services.evaluator_service import (
    describe_evaluator,
    list_evaluators,
)


def by_name(listing):
    return {item["name"]: item for item in listing["evaluators"]}


def test_judge_evaluators_are_listed_unavailable_without_a_judge():
    listing = list_evaluators(judge_model="")

    assert listing["judge_configured"] is False

    evaluators = by_name(listing)

    for name in ("llm_judge", "faithfulness", "context_precision", "context_recall"):
        assert evaluators[name]["needs_judge"] is True
        assert evaluators[name]["available"] is False

    assert evaluators["exact_match"]["available"] is True


def test_judge_evaluators_are_available_with_a_judge():
    evaluators = by_name(list_evaluators(judge_model="openai/gpt-4o-mini"))

    assert all(item["available"] for item in evaluators.values())


def test_retrieval_evaluators_do_not_need_an_answer():
    evaluators = by_name(list_evaluators(judge_model="j"))

    no_answer = {
        name for name, item in evaluators.items()
        if not item["needs_output"]
    }

    assert no_answer == {
        "retrieval_hit_rate",
        "retrieval_recall",
        "retrieval_precision",
        "retrieval_mrr",
        "retrieval_ndcg",
        "context_precision",
        "context_recall",
    }
    assert all(evaluators[name]["category"] == "retrieval" for name in no_answer)


def test_every_evaluator_has_a_description():
    for item in list_evaluators(judge_model="j")["evaluators"]:
        assert item["description"], item["name"]


def test_listing_is_grouped_by_category():
    categories = [
        item["category"]
        for item in list_evaluators(judge_model="j")["evaluators"]
    ]

    assert categories == sorted(
        categories,
        key=["reference", "generation", "retrieval"].index,
    )


def test_options_report_types_defaults_and_bounds():
    evaluators = by_name(list_evaluators(judge_model="j"))

    options = {o["name"]: o for o in evaluators["retrieval_recall"]["options"]}
    assert options["k"] == {
        "name": "k", "type": "integer", "default": 5,
        "minimum": 1, "maximum": 1000,
    }
    assert options["threshold"]["default"] == 0.8
    assert options["threshold"]["type"] == "number"

    # Stored as a ThresholdConfig, reported as a number.
    [threshold] = evaluators["semantic_similarity"]["options"]
    assert threshold["default"] == 0.75
    assert threshold["minimum"] == 0.0 and threshold["maximum"] == 1.0

    abstention = {o["name"]: o for o in evaluators["abstention"]["options"]}
    assert abstention["phrases"]["type"] == "string_list"
    assert "i don't know" in abstention["phrases"]["default"]


def test_defaults_follow_the_evaluator_settings():
    item = describe_evaluator(
        ExactMatchEvaluator(case_sensitive=True),
        judge_configured=False,
    )

    options = {o["name"]: o for o in item["options"]}
    assert options["case_sensitive"]["default"] is True
    assert options["case_sensitive"]["type"] == "boolean"


@pytest.fixture
def client(authenticated):
    return TestClient(app, raise_server_exceptions=False)


def test_route_lists_evaluators(client):
    with patch("app.services.evaluator_service.settings") as settings:
        settings.judge_model = None
        response = client.get("/api/v1/evaluators")

    assert response.status_code == 200
    body = response.json()
    assert body["judge_configured"] is False
    assert "retrieval_ndcg" in by_name(body)


def test_route_requires_a_user():
    response = TestClient(app).get("/api/v1/evaluators")

    assert response.status_code == 401
