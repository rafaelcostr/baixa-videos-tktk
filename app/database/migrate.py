VIDEO_MIGRATIONS = [
    ("normalized_path", "TEXT"),
    ("ocr_text", "TEXT"),
    ("perceptual_hash", "VARCHAR(64)"),
    ("processing_status", "VARCHAR(32) DEFAULT 'pending'"),
    ("processing_error", "TEXT"),
    ("processed_at", "DATETIME"),
]

ANALYSIS_MIGRATIONS = [
    ("visual_objects", "TEXT"),
    ("visual_labels", "TEXT"),
    ("visual_embedding_json", "TEXT"),
    ("plugin_json", "TEXT"),
]

SCENE_MIGRATIONS = [
    ("visual_objects", "TEXT"),
    ("visual_embedding_json", "TEXT"),
]

VIDEO_PHASE5 = [
    ("cluster_id", "INTEGER"),
]

VIDEO_PHASE6 = [
    ("media_type", "VARCHAR(16) DEFAULT 'video'"),
]

COLLECTION_PHASE6 = [
    ("remove_watermark", "BOOLEAN DEFAULT 1"),
    ("strip_metadata", "BOOLEAN DEFAULT 1"),
    ("strip_audio", "BOOLEAN DEFAULT 0"),
    ("media_filter", "VARCHAR(16) DEFAULT 'all'"),
    ("only_without_subtitles", "BOOLEAN DEFAULT 0"),
]

COLLECTION_PHASE10 = [
    ("skip_react_videos", "BOOLEAN DEFAULT 0"),
    ("require_theme_relevance", "BOOLEAN DEFAULT 1"),
]

VIDEO_PHASE7 = [
    ("media_score", "FLOAT"),
    ("license_type", "VARCHAR(32)"),
    ("license_details", "TEXT"),
    ("media_score_details", "TEXT"),
]

VIDEO_PHASE8 = [
    ("fingerprint_json", "TEXT"),
]

VIDEO_PHASE9 = [
    ("graph_json", "TEXT"),
]

SCENE_PHASE9 = [
    ("graph_json", "TEXT"),
]


def _dialect_name(conn) -> str:
    try:
        return conn.engine.dialect.name
    except Exception:
        return "sqlite"


async def migrate_schema(conn) -> None:
    """Migrações incrementais. Em Postgres, create_all já cria o schema atual."""
    if _dialect_name(conn) != "sqlite":
        return

    result = await conn.exec_driver_sql("PRAGMA table_info(videos)")
    existing = {row[1] for row in result.fetchall()}

    for column_name, column_type in (
        VIDEO_MIGRATIONS
        + VIDEO_PHASE5
        + VIDEO_PHASE6
        + VIDEO_PHASE7
        + VIDEO_PHASE8
        + VIDEO_PHASE9
    ):
        if column_name not in existing:
            await conn.exec_driver_sql(
                f"ALTER TABLE videos ADD COLUMN {column_name} {column_type}"
            )

    result = await conn.exec_driver_sql("PRAGMA table_info(collections)")
    collection_cols = {row[1] for row in result.fetchall()}
    for column_name, column_type in COLLECTION_PHASE6 + COLLECTION_PHASE10:
        if column_name not in collection_cols:
            await conn.exec_driver_sql(
                f"ALTER TABLE collections ADD COLUMN {column_name} {column_type}"
            )

    for table, migrations in (
        ("video_analysis", ANALYSIS_MIGRATIONS),
        ("video_scenes", SCENE_MIGRATIONS + SCENE_PHASE9),
    ):
        result = await conn.exec_driver_sql(f"PRAGMA table_info({table})")
        table_cols = {row[1] for row in result.fetchall()}
        for column_name, column_type in migrations:
            if column_name not in table_cols:
                await conn.exec_driver_sql(
                    f"ALTER TABLE {table} ADD COLUMN {column_name} {column_type}"
                )

    fts_check = await conn.exec_driver_sql(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='video_fts'"
    )
    if not fts_check.fetchone():
        await conn.exec_driver_sql(
            """
            CREATE VIRTUAL TABLE video_fts USING fts5(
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

        result = await conn.exec_driver_sql(
            """
            SELECT id, title, description, author, theme, tags, transcription, ocr_text
            FROM videos
            """
        )
        rows = result.fetchall()
        for row in rows:
            await conn.exec_driver_sql(
                """
                INSERT INTO video_fts (
                    video_id, title, description, author, theme, tags, transcription, ocr_text
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row[0],
                    row[1] or "",
                    row[2] or "",
                    row[3] or "",
                    row[4] or "",
                    row[5] or "",
                    row[6] or "",
                    row[7] or "",
                ),
            )
