from fastapi import FastAPI

from app.api.v1 import health
from app.api.v1 import datasets
from app.core.config import settings


app = FastAPI(
    title=settings.app_name,
    description=(
        "An LLM evaluation and observability platform."
    ),
    version="0.1.0",
    debug=settings.debug,
)


app.include_router(
    health.router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    datasets.router,
    prefix=settings.api_v1_prefix,
)


@app.get("/")
def root():
    return {
        "application": settings.app_name,
        "version": "0.1.0",
        "status": "running",
    }