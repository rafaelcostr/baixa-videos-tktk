"""Campos de coleta por perfil Instagram.

Revision ID: 20260713_0002
Revises: 20260710_0001
"""

import sqlalchemy as sa

from alembic import op

revision = "20260713_0002"
down_revision = "20260710_0001"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "collections" not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns("collections")}
    columns = [
        sa.Column("instagram_profile_url", sa.Text(), nullable=True),
        sa.Column("instagram_download_avatar", sa.Boolean(), server_default=sa.false()),
        sa.Column("instagram_download_reels", sa.Boolean(), server_default=sa.false()),
        sa.Column("instagram_download_posts", sa.Boolean(), server_default=sa.false()),
    ]
    for column in columns:
        if column.name not in existing:
            op.add_column("collections", column)


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "collections" not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns("collections")}
    for name in (
        "instagram_download_posts",
        "instagram_download_reels",
        "instagram_download_avatar",
        "instagram_profile_url",
    ):
        if name in existing:
            op.drop_column("collections", name)
