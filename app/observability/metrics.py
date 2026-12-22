from prometheus_client import Counter, Histogram


MODEL_REQUESTS = Counter(
    "evalforge_model_requests_total",
    "Total number of model requests",
    ["provider", "model", "status"],
)

MODEL_LATENCY = Histogram(
    "evalforge_model_request_duration_seconds",
    "Model request duration in seconds",
    ["provider", "model"],
    buckets=(
        0.1,
        0.25,
        0.5,
        1.0,
        2.0,
        5.0,
        10.0,
        20.0,
        30.0,
    ),
)

MODEL_INPUT_TOKENS = Counter(
    "evalforge_model_input_tokens_total",
    "Total input tokens consumed",
    ["provider", "model"],
)

MODEL_OUTPUT_TOKENS = Counter(
    "evalforge_model_output_tokens_total",
    "Total output tokens generated",
    ["provider", "model"],
)

MODEL_COST = Counter(
    "evalforge_model_estimated_cost_total",
    "Total estimated model cost",
    ["provider", "model", "currency"],
)

EXPERIMENTS = Counter(
    "evalforge_experiments_total",
    "Total experiments by final status",
    ["status"],
)

EXAMPLE_RESULTS = Counter(
    "evalforge_example_results_total",
    "Total example results by status",
    ["status"],
)

# --- API -------------------------------------------------------------
#
# Labelled by route template ("/api/v1/experiments/{experiment_id}"),
# never the concrete path: IDs in labels would create a new time
# series per resource. Request and experiment IDs belong in logs
# and traces instead.

API_REQUESTS = Counter(
    "evalforge_api_requests_total",
    "Total API requests",
    ["method", "route", "status"],
)

API_REQUEST_LATENCY = Histogram(
    "evalforge_api_request_duration_seconds",
    "API request duration in seconds",
    ["method", "route"],
    buckets=(
        0.005,
        0.01,
        0.025,
        0.05,
        0.1,
        0.25,
        0.5,
        1.0,
        2.5,
        5.0,
        10.0,
    ),
)

# --- Execution -------------------------------------------------------

MODEL_RETRIES = Counter(
    "evalforge_model_retries_total",
    "Model calls retried after a transient provider error",
    ["provider"],
)

EVALUATOR_FAILURES = Counter(
    "evalforge_evaluator_failures_total",
    "Evaluator runs that raised an error",
    ["evaluator"],
)

OUTBOX_EVENTS = Counter(
    "evalforge_outbox_events_total",
    "Outbox events processed by the dispatcher, by outcome",
    ["event_type", "outcome"],
)
