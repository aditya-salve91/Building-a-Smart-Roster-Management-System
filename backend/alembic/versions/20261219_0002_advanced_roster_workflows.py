"""Add advanced roster workflow records.

Revision ID: 20261219_0002
Revises: 20261218_0001
"""
from alembic import op
import sqlalchemy as sa

from app.database import Base
from app.models import core as _core

revision = "20261219_0002"
down_revision = "20261218_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    existing_columns = {
        column["name"] for column in sa.inspect(bind).get_columns("rosters")
    }
    if "approval_status" not in existing_columns:
        op.add_column(
            "rosters",
            sa.Column(
                "approval_status",
                sa.String(length=40),
                nullable=False,
                server_default=sa.text("'draft'"),
            ),
        )
    existing_user_columns = {
        column["name"] for column in sa.inspect(bind).get_columns("users")
    }
    if "employee_id" not in existing_user_columns:
        op.add_column(
            "users",
            sa.Column("employee_id", sa.Integer(), nullable=True),
        )
    user_foreign_keys = sa.inspect(bind).get_foreign_keys("users")
    if not any("employee_id" in key["constrained_columns"] for key in user_foreign_keys):
        if bind.dialect.name == "sqlite":
            with op.batch_alter_table("users") as batch_op:
                batch_op.create_foreign_key(
                    "fk_users_employee_id_employees",
                    "employees",
                    ["employee_id"],
                    ["id"],
                )
        else:
            op.create_foreign_key(
                "fk_users_employee_id_employees",
                "users",
                "employees",
                ["employee_id"],
                ["id"],
            )
    user_indexes = {
        index["name"] for index in sa.inspect(bind).get_indexes("users")
    }
    if "ix_users_employee_id" not in user_indexes:
        op.create_index("ix_users_employee_id", "users", ["employee_id"])
    Base.metadata.create_all(
        bind=bind,
        tables=[
            Base.metadata.tables["employee_preferences"],
            Base.metadata.tables["roster_approval_history"],
            Base.metadata.tables["roster_alternatives"],
            Base.metadata.tables["notifications"],
            Base.metadata.tables["export_history"],
        ],
    )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(
        bind=bind,
        tables=[
            Base.metadata.tables["export_history"],
            Base.metadata.tables["notifications"],
            Base.metadata.tables["roster_alternatives"],
            Base.metadata.tables["roster_approval_history"],
            Base.metadata.tables["employee_preferences"],
        ],
    )
    user_foreign_keys = sa.inspect(bind).get_foreign_keys("users")
    if any(key["name"] == "fk_users_employee_id_employees" for key in user_foreign_keys):
        if bind.dialect.name == "sqlite":
            with op.batch_alter_table("users") as batch_op:
                batch_op.drop_constraint("fk_users_employee_id_employees", type_="foreignkey")
        else:
            op.drop_constraint("fk_users_employee_id_employees", "users", type_="foreignkey")
    if "ix_users_employee_id" in {
        index["name"] for index in sa.inspect(bind).get_indexes("users")
    }:
        op.drop_index("ix_users_employee_id", table_name="users")
    if "employee_id" in {
        column["name"] for column in sa.inspect(bind).get_columns("users")
    }:
        op.drop_column("users", "employee_id")
    op.drop_column("rosters", "approval_status")
