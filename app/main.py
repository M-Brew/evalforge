from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import health
from app.api.v1 import datasets
from app.api.v1 import projects
from app.core.config import settings

from app.experiments.evaluation_bridge import (
    ExperimentEvaluationBridge,
)
from app.evaluation import create_evaluation_engine
from app.api.v1 import experiments

from opentelemetry.instrumentation.fastapi import (
    FastAPIInstrumentor,
)

from app.api.v1 import metrics

from app.core.config import settings

from app.observability.logging import configure_logging
from app.observability.tracing import configure_tracing

from app.api.v1 import comparisons

configure_logging(settings.log_level)

configure_tracing(
    service_name=settings.service_name,
    enabled=settings.otel_enabled,
    endpoint=settings.otel_exporter_endpoint,
)


app = FastAPI(
    title=settings.app_name,
    description=(
        "An LLM evaluation and observability platform."
    ),
    version="0.1.0",
    debug=settings.debug,
)

# Lets the frontend (a different origin, e.g. localhost:3000)
# call the API from the browser. Origins are listed explicitly
# rather than "*" so that only known frontends are allowed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
    # Lets the browser read the total from GET /projects.
    expose_headers=["X-Total-Count"],
)

FastAPIInstrumentor.instrument_app(app)

app.state.evaluation_bridge = ExperimentEvaluationBridge(
    create_evaluation_engine()
)


app.include_router(
    health.router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    projects.router,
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

app.include_router(metrics.router)

app.include_router(
    comparisons.router,
    prefix=settings.api_v1_prefix,
)


@app.get("/")
def root():
    return {
        "application": settings.app_name,
        "version": "0.1.0",
        "status": "running",
    }