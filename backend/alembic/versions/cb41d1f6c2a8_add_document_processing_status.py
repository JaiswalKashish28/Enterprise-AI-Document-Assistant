"""add document processing status

Revision ID: cb41d1f6c2a8
Revises: 864d753fb44e
Create Date: 2026-12-09 12:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "cb41d1f6c2a8"
down_revision: Union[str, Sequence[str], None] = "864d753fb44e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("documents") as batch_op:
        batch_op.add_column(
            sa.Column("status", sa.String(length=16), server_default="completed", nullable=False)
        )
        batch_op.add_column(sa.Column("error_message", sa.String(length=500), nullable=True))
        batch_op.create_check_constraint(
            "ck_documents_status",
            "status IN ('pending', 'processing', 'completed', 'failed')",
        )


def downgrade() -> None:
    with op.batch_alter_table("documents") as batch_op:
        batch_op.drop_constraint("ck_documents_status", type_="check")
        batch_op.drop_column("error_message")
        batch_op.drop_column("status")
