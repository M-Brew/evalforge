"""add experiment targets and retrieved contexts

Revision ID: c8e5a2d94f10
Revises: b4d2f8a61c37
Create Date: 2026-12-22

Experiments can run against an application's HTTP endpoint
instead of a model: target_type says which, and target_config
describes the endpoint. Model and prompt fields become nullable,
since endpoint experiments have none; a check constraint keeps
each kind complete. Existing experiments are model targets.

Results get retrieved_contexts: the passages an endpoint
returned.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "c8e5a2d94f10"
down_revision: Union[str, Sequence[str], None] = "b4d2f8a61c37"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "experiments",
        sa.Column(
            "target_type",
            sa.String(length=20),
            nullable=False,
            server_default="model",
        ),
    )
    op.add_column(
        "experiments",
        sa.Column(
            "target_config",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )

    for column, type_ in (
        ("model_provider", sa.String(length=100)),
        ("model_name", sa.String(length=150)),
        ("prompt_template", sa.Text()),
    ):
        op.alter_column(
            "experiments",
            column,
            existing_type=type_,
            nullable=True,
        )

    op.create_check_constraint(
        "ck_experiments_target",
        "experiments",
        "(target_type = 'model' AND model_provider IS NOT NULL "
        "AND model_name IS NOT NULL AND prompt_template IS NOT NULL) "
        "OR (target_type = 'http' AND target_config IS NOT NULL)",
    )

    op.add_column(
        "experiment_results",
        sa.Column(
            "retrieved_contexts",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    # Endpoint experiments have no model or prompt, so they cannot
    # be kept once those columns are required again.
    op.execute("DELETE FROM experiments WHERE target_type <> 'model'")

    op.drop_column("experiment_results", "retrieved_contexts")
    op.drop_constraint(
        "ck_experiments_target",
        "experiments",
        type_="check",
    )

    for column, type_ in (
        ("model_provider", sa.String(length=100)),
        ("model_name", sa.String(length=150)),
        ("prompt_template", sa.Text()),
    ):
        op.alter_column(
            "experiments",
            column,
            existing_type=type_,
            nullable=False,
        )

    op.drop_column("experiments", "target_config")
    op.drop_column("experiments", "target_type")
