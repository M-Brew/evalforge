"""add reference_doc_ids to dataset examples

Revision ID: b4d2f8a61c37
Revises: a7c3e91f5b20
Create Date: 2026-12-22

Gold relevance labels for retrieval evaluators: a list of the
relevant passage ids, or an object of {id: grade}. Nullable:
existing examples are unlabelled.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "b4d2f8a61c37"
down_revision: Union[str, Sequence[str], None] = "a7c3e91f5b20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "dataset_examples",
        sa.Column(
            "reference_doc_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("dataset_examples", "reference_doc_ids")
