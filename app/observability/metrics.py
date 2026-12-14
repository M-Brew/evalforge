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