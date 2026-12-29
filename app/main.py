import logging
import time

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from opentelemetry.instrumentation.fastapi import (
    FastAPIInstrumentor,
)
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.dependencies import CSRF_HEADER
from app.api.v1 import (
    auth,
    comparisons,
    datasets,
    evaluators,
    experiments,
    health,
    metrics,
    projects,
    targets,
)
from app.core.config import settings
from app.core.exceptions import ApplicationError, error_body
from app.core.request_context import (
    REQUEST_ID_HEADER,
    request_id_var,
    resolve_request_id,
)
from app.observability.logging import configure_logging
from app.observability.metrics import (
    API_REQUEST_LATENCY,
    API_REQUESTS,
)
from app.observability.tracing import configure_tracing

configure_logging(settings.log_level)

configure_tracing(
    service_name=settings.service_name,
    enabled=settings.otel_enabled,
    endpoint=settings.otel_exporter_endpoint,
)

logger = logging.getLogger(__name__)


app = FastAPI(
    title=settings.app_name,
    description=(
        "An LLM evaluation and observability platform."
    ),
    version="0.1.0",
    debug=settings.debug,
)


# --- Error contract --------------------------------------------------
#
# Every error response has the same shape:
#
#   {"error": {"code": "...", "message": "...", "details": ...}}
#
# so clients handle one structure whether the error came from a
# service, from request validation or from routing.

# Codes for errors raised by the framework (unknown route, wrong
# method) rather than by the application.
_HTTP_ERROR_CODES = {
    400: "BAD_REQUEST",
    401: "NOT_AUTHENTICATED",
    403: "PERMISSION_DENIED",
    404: "RESOURCE_NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "RESOURCE_CONFLICT",
    413: "REQUEST_TOO_LARGE",
    422: "VALIDATION_ERROR",
    429: "TOO_MANY_REQUESTS",
    503: "SERVICE_UNAVAILABLE",
}


@app.exception_handler(ApplicationError)
async def application_error_handler(
    request: Request,
    exc: ApplicationError,
):
    headers = (
        {"WWW-Authenticate": "Bearer"}
        if exc.status_code == 401
        else None
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=jsonable_encoder(
            error_body(exc.code, exc.message, exc.details)
        ),
        headers=headers,
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(
    request: Request,
    exc: StarletteHTTPException,
):
    return JSONResponse(
        status_code=exc.status_code,
        content=jsonable_encoder(
            error_body(
                _HTTP_ERROR_CODES.get(exc.status_code, "HTTP_ERROR"),
                str(exc.detail),
            )
        ),
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(RequestValidationError)
async def request_validation_error_handler(
    request: Request,
    exc: RequestValidationError,
):
    # "input" is dropped: it echoes the submitted value, which may
    # be a password.
    details = [
        {
            "loc": list(error.get("loc", ())),
            "msg": error.get("msg", ""),
            "type": error.get("type", ""),
        }
        for error in exc.errors()
    ]

    return JSONResponse(
        status_code=422,
        content=jsonable_encoder(
            error_body(
                "VALIDATION_ERROR",
                "The request is invalid.",
                details,
            )
        ),
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    # Starlette runs this outside the middleware stack, after the
    # request ID context has been reset, so the ID is read from
    # the request. The exception is logged with it; the client
    # gets only the ID, never internal details.
    request_id = getattr(request.state, "request_id", None)

    logger.error(
        "Unhandled error",
        exc_info=exc,
        extra={"request_id": request_id},
    )

    return JSONResponse(
        status_code=500,
        content=error_body(
            "INTERNAL_ERROR",
            "An unexpected error occurred.",
            {"request_id": request_id},
        ),
        headers=(
            {REQUEST_ID_HEADER: request_id} if request_id else None
        ),
    )


# --- Middleware ------------------------------------------------------
#
# Registered innermost first: each app.middleware / add_middleware
# call wraps everything added before it.


def _route_template(request: Request) -> str:
    """
    The matched route as a template, e.g.
    "/api/v1/projects/{project_id}", for metric labels.

    Built from the request path by putting each path parameter's
    name back in place of its value, because included routers do
    not expose the full template. Requests that matched no route
    share one label, so scanning for URLs cannot create new time
    series.
    """

    if request.scope.get("route") is None:
        return "unmatched"

    names_by_value = {
        str(value): name
        for name, value in request.scope.get("path_params", {}).items()
    }

    return "/".join(
        f"{{{names_by_value[segment]}}}"
        if segment in names_by_value
        else segment
        for segment in request.url.path.split("/")
    )


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    start = time.perf_counter()
    status_code = 500

    try:
        response = await call_next(request)
        status_code = response.status_code
        return response

    finally:
        route_label = _route_template(request)

        API_REQUESTS.labels(
            method=request.method,
            route=route_label,
            status=str(status_code),
        ).inc()

        API_REQUEST_LATENCY.labels(
            method=request.method,
            route=route_label,
        ).observe(time.perf_counter() - start)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    """
    Give every request an ID, returned in X-Request-ID and added
    to every log record and to scheduled experiments' outbox
    events, so a browser request can be followed into the API's
    and the worker's logs. A client-supplied ID is accepted only
    if it is short and contains no unusual characters; it is used
    for correlation only, never for identity.
    """

    request_id = resolve_request_id(
        request.headers.get(REQUEST_ID_HEADER)
    )

    request.state.request_id = request_id
    token = request_id_var.set(request_id)

    try:
        response = await call_next(request)
    finally:
        request_id_var.reset(token)

    response.headers[REQUEST_ID_HEADER] = request_id

    return response


# Lets the frontend (a different origin, e.g. localhost:3000)
# call the API from the browser. Origins are listed explicitly
# rather than "*" so that only known frontends are allowed; with
# allow_credentials, browsers send the session cookie, which they
# would refuse to do for "*".
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        REQUEST_ID_HEADER,
        CSRF_HEADER,
    ],
    # Lets the browser read the total from GET /projects and the
    # request ID of any response.
    expose_headers=["X-Total-Count", REQUEST_ID_HEADER],
)

FastAPIInstrumentor.instrument_app(app)


# --- Routes ----------------------------------------------------------

app.include_router(
    health.router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    auth.router,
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

app.include_router(
    targets.router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    evaluators.router,
    prefix=settings.api_v1_prefix,
)


@app.get("/")
def root():
    return {
        "application": settings.app_name,
        "version": "0.1.0",
        "status": "running",
    }
