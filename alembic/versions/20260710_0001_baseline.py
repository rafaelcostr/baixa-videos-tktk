"""Cria e reconhece o schema inicial do MediaOS.

Revision ID: 20260710_0001
"""

import sqlalchemy as sa

from alembic import op
from app.database.models import Base

revision = "20260710_0001"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    # Bancos SQLite de versões anteriores não possuem alembic_version, mas
    # podem precisar das colunas adicionadas pelas antigas migrações manuais.
    if bind.dialect.name == "sqlite":
        _ensure_legacy_columns(bind)
        op.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS video_fts USING fts5(
                video_id UNINDEXED,
                title,
                description,
                author,
                theme,
                tags,
                transcription,
                ocr_text,
                tokenize='unicode61 remove_diacritics 2'
            )
            """
        )


def _ensure_legacy_columns(bind):
    inspector = sa.inspect(bind)
    migrations = {
        "videos": [
            sa.Column("normalized_path", sa.Text()),
            sa.Column("ocr_text", sa.Text()),
            sa.Column("perceptual_hash", sa.String(64)),
            sa.Column("processing_status", sa.String(32), server_default="pending"),
            sa.Column("processing_error", sa.Text()),
            sa.Column("processed_at", sa.DateTime()),
            sa.Column("cluster_id", sa.Integer()),
            sa.Column("media_type", sa.String(16), server_default="video"),
            sa.Column("media_score", sa.Float()),
            sa.Column("license_type", sa.String(32)),
            sa.Column("license_details", sa.Text()),
            sa.Column("media_score_details", sa.Text()),
            sa.Column("fingerprint_json", sa.Text()),
            sa.Column("graph_json", sa.Text()),
        ],
        "collections": [
            sa.Column("remove_watermark", sa.Boolean(), server_default=sa.true()),
            sa.Column("strip_metadata", sa.Boolean(), server_default=sa.true()),
            sa.Column("strip_audio", sa.Boolean(), server_default=sa.false()),
            sa.Column("media_filter", sa.String(16), server_default="all"),
            sa.Column("only_without_subtitles", sa.Boolean(), server_default=sa.false()),
            sa.Column("skip_react_videos", sa.Boolean(), server_default=sa.false()),
            sa.Column("require_theme_relevance", sa.Boolean(), server_default=sa.true()),
            sa.Column("instagram_profile_url", sa.Text()),
            sa.Column("instagram_download_avatar", sa.Boolean(), server_default=sa.false()),
            sa.Column("instagram_download_reels", sa.Boolean(), server_default=sa.false()),
            sa.Column("instagram_download_posts", sa.Boolean(), server_default=sa.false()),
        ],
        "video_analysis": [
            sa.Column("visual_objects", sa.Text()),
            sa.Column("visual_labels", sa.Text()),
            sa.Column("visual_embedding_json", sa.Text()),
            sa.Column("plugin_json", sa.Text()),
        ],
        "video_scenes": [
            sa.Column("visual_objects", sa.Text()),
            sa.Column("visual_embedding_json", sa.Text()),
            sa.Column("graph_json", sa.Text()),
        ],
    }
    tables = set(inspector.get_table_names())
    for table_name, columns in migrations.items():
        if table_name not in tables:
            continue
        existing = {column["name"] for column in inspector.get_columns(table_name)}
        for column in columns:
            if column.name not in existing:
                op.add_column(table_name, column)

def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.execute("DROP TABLE IF EXISTS video_fts")
    Base.metadata.drop_all(bind=bind)
