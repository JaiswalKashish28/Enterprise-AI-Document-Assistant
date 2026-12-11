"""add persistent document file path

Revision ID: d24a6fc916db
Revises: cb41d1f6c2a8
Create Date: 2026-12-11 13:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d24a6fc916db"
down_revision: Union[str, Sequence[str], None] = "cb41d1f6c2a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("file_path", sa.String(length=1024), nullable=True))


def downgrade() -> None:
    op.drop_column("documents", "file_path")
