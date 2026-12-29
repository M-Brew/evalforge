# EvalForge

EvalForge is an LLM evaluation and observability platform
for measuring, comparing and monitoring the quality and
performance of LLM-powered applications.

## Features

- Evaluation dataset management
- Model and prompt experimentation
- LLM response evaluation
- RAG evaluation
- LLM observability
- Token and cost tracking
- Quality regression detection
- Experiment analytics

## Technology Stack

- Python 3.12
- FastAPI
- PostgreSQL
- SQLAlchemy
- Alembic
- Redis
- Celery
- Next.js
- Docker

## Architecture

The application follows a layered architecture:

- API layer
- Application services
- Database and infrastructure layer
- Background execution workers
- Frontend dashboard

## Local Development

### Requirements

- Python 3.12
- Docker Desktop
- Git

### Installation

Clone the repository and enter the project directory.

Create a virtual environment:

    python3.12 -m venv .venv

Activate it:

    source .venv/bin/activate

Install dependencies:

    pip install -r requirements.txt

Create environment configuration:

    cp .env.example .env

To use the judge-based evaluators (`llm_judge`, `faithfulness`,
`context_precision`, `context_recall`), set `JUDGE_MODEL` in
`.env` to a LiteLLM model, such as `openai/gpt-4o-mini`, with that
provider's API key. Without it, experiments that use them fail at
run time.

### Start PostgreSQL

    docker compose up -d db

### Apply migrations

Create the database tables from the migrations in
`migrations/versions/`:

    alembic upgrade head

The migrations already exist, so don't generate new ones
when setting up.

### Start the application

    docker compose up --build

### Changing the database schema

After changing the models in `app/models/`, generate a
migration. Run this only when the database is up to date
(`alembic upgrade head`); otherwise Alembic stops with
"Target database is not up to date".

    alembic revision --autogenerate -m "describe the change"

Inspect the generated migration before applying it with
`alembic upgrade head`.

## Datasets and Prompt Templates

See [docs/datasets-and-prompts.md](docs/datasets-and-prompts.md)
for the dataset format, which fields are sent to the model, and
prompt template examples for RAG and non-RAG applications.

To evaluate your own RAG service rather than a model and prompt,
see [docs/endpoint-targets.md](docs/endpoint-targets.md):
experiments can call your HTTP endpoint and evaluate the answer
and the passages it retrieved.

## Deleting

Projects, datasets and experiments can be deleted from their
pages or lists in the UI, or with `DELETE /api/v1/projects/{id}`,
`/datasets/{id}` and `/experiments/{id}`. A delete is refused
(409) while something depends on the item, so delete from the
bottom up:

| Item       | Refused while                                               | Also deletes                     |
|------------|-------------------------------------------------------------|----------------------------------|
| Experiment | it is queued or running                                     | its results and evaluations      |
| Dataset    | any experiment, of any status, uses one of its versions     | its versions and examples        |
| Project    | it has experiments or datasets, or any experiment is active | nothing else: it must be empty   |

The 409 response names what is in the way (`DATASET_IN_USE`
lists the experiments). The project endpoint keeps its
`?force=true` option for scripts: it deletes the project and
everything in it, but is still refused while experiments are
queued or running. The UI never uses it.

## API Documentation

Once the application is running:

- API: http://localhost:8000
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Testing

Run:

    pytest -v
