"""add users, project ownership, outbox and execution leases

Revision ID: a7c3e91f5b20
Revises: 4e34f58eae82
Create Date: 2026-12-21

Project ownership is added in three steps so existing databases
upgrade cleanly:

1. Add projects.owner_id as nullable.
2. Assign projects that have no owner to a placeholder user,
   created only if such projects exist. It is inactive and has
   no usable password, so nobody can sign in as it. Hand its
   projects to a real account with:

       python -m app.cli transfer-projects \\
           --from legacy-owner@evalforge.invalid --to you@example.com

3. Make owner_id NOT NULL.

Slugs become unique per owner instead of globally.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "a7c3e91f5b20"
down_revision: Union[str, Sequence[str], None] = "4e34f58eae82"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


LEGACY_OWNER_ID = "00000000-0000-0000-0000-00000000a11e"
LEGACY_OWNER_EMAIL = "legacy-owner@evalforge.invalid"


def upgrade() -> None:
    # --- Users ------------------------------------------------------
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_users_email"),
        "users",
        ["email"],
        unique=True,
    )

    # --- Project ownership: expand ---------------------------------
    op.add_column(
        "projects",
        sa.Column("owner_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_projects_owner_id_users",
        "projects",
        "users",
        ["owner_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        op.f("ix_projects_owner_id"),
        "projects",
        ["owner_id"],
        unique=False,
    )

    # --- Project ownership: backfill -------------------------------
    connection = op.get_bind()

    orphaned = connection.scalar(
        sa.text("SELECT count(*) FROM projects WHERE owner_id IS NULL")
    )

    if orphaned:
        # "!" is never produced by a password hasher, so no
        # password verifies against it.
        connection.execute(
            sa.text(
                "INSERT INTO users (id, email, password_hash, is_active) "
                "VALUES (:id, :email, '!', false) "
                "ON CONFLICT (email) DO NOTHING"
            ),
            {"id": LEGACY_OWNER_ID, "email": LEGACY_OWNER_EMAIL},
        )
        connection.execute(
            sa.text(
                "UPDATE projects SET owner_id = "
                "(SELECT id FROM users WHERE email = :email) "
                "WHERE owner_id IS NULL"
            ),
            {"email": LEGACY_OWNER_EMAIL},
        )

    # --- Project ownership: enforce --------------------------------
    op.alter_column("projects", "owner_id", nullable=False)

    op.drop_index(op.f("ix_projects_slug"), table_name="projects")
    op.create_index(
        op.f("ix_projects_slug"),
        "projects",
        ["slug"],
        unique=False,
    )
    op.create_unique_constraint(
        "uq_projects_owner_slug",
        "projects",
        ["owner_id", "slug"],
    )

    # --- Execution leases and evaluation status --------------------
    op.add_column(
        "experiment_results",
        sa.Column("evaluation_status", sa.String(length=30), nullable=True),
    )
    op.add_column(
        "experiment_results",
        sa.Column("lease_token", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "experiment_results",
        sa.Column(
            "lease_expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "experiment_results",
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.add_column(
        "experiment_results",
        sa.Column(
            "execution_started_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "experiment_results",
        sa.Column(
            "model_completed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    # Before this revision a result row was only created after
    # the model call, so any row with an output has one saved.
    op.execute(
        "UPDATE experiment_results "
        "SET model_completed_at = created_at, attempt_count = 1 "
        "WHERE generated_output IS NOT NULL"
    )
    op.execute(
        "UPDATE experiment_results "
        "SET evaluation_status = 'completed' "
        "WHERE status = 'completed'"
    )

    # --- Transactional outbox --------------------------------------
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "attempts",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_outbox_events_status_available_at",
        "outbox_events",
        ["status", "available_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_outbox_events_status_available_at",
        table_name="outbox_events",
    )
    op.drop_table("outbox_events")

    for column in (
        "model_completed_at",
        "execution_started_at",
        "attempt_count",
        "lease_expires_at",
        "lease_token",
        "evaluation_status",
    ):
        op.drop_column("experiment_results", column)

    # Fails if two owners use the same slug; rename one first.
    op.drop_constraint(
        "uq_projects_owner_slug",
        "projects",
        type_="unique",
    )
    op.drop_index(op.f("ix_projects_slug"), table_name="projects")
    op.create_index(
        op.f("ix_projects_slug"),
        "projects",
        ["slug"],
        unique=True,
    )

    op.drop_index(op.f("ix_projects_owner_id"), table_name="projects")
    op.drop_constraint(
        "fk_projects_owner_id_users",
        "projects",
        type_="foreignkey",
    )
    op.drop_column("projects", "owner_id")

    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
