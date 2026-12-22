# syntax=docker/dockerfile:1
#
# One image for the API, worker, dispatcher and migrate services:
# docker-compose.yml picks the command for each.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # Embedding models for the semantic-similarity evaluator are
    # downloaded here on first use; compose mounts a volume so
    # they survive container rebuilds.
    HF_HOME=/models/huggingface

WORKDIR /app

# CPU-only torch first: the default wheel bundles CUDA and is
# several GB larger. sentence-transformers then reuses it.
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install torch --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt

# Run as an unprivileged user.
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /models/huggingface \
    && chown -R app:app /models

COPY --chown=app:app . .

USER app

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
