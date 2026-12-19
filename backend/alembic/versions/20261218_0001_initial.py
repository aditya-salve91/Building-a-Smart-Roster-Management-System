"""Create initial DataStraw schema.

Revision ID: 20261218_0001
Revises: None
"""
from alembic import op
import sqlalchemy as sa
from app.database import Base

revision = "20261218_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
