from fastapi import FastAPI

from app.api.v1 import health
from app.api.v1 import datasets
from app.core.config import settings

from app.experiments.evaluation_bridge import (
    ExperimentEvaluationBridge,
)
from app.evaluation import create_evaluation_engine
from app.api.v1 import experiments


app = FastAPI(
    title=settings.app_name,
    description=(
        "An LLM evaluation and observability platform."
    ),
    version="0.1.0",
    debug=settings.debug,
)

app.state.evaluation_bridge = ExperimentEvaluationBridge(
    create_evaluation_engine()
)


app.include_router(
    health.router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    datasets.router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    experiments.router,
    prefix=settings.api_v1_prefix,
)


@app.get("/")
def root():
    return {
        "application": settings.app_name,
        "version": "0.1.0",
        "status": "running",
    }