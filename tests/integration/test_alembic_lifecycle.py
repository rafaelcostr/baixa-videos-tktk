import sqlite3

import pytest

from app.database.alembic_runner import downgrade_database, upgrade_database

pytestmark = pytest.mark.integration


def table_names(database_path):
    with sqlite3.connect(database_path) as connection:
        return {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            )
        }


def test_alembic_creates_repeats_and_downgrades_schema(tmp_path):
    database_path = tmp_path / "alembic.db"
    database_url = f"sqlite+aiosqlite:///{database_path.as_posix()}"

    upgrade_database(database_url)
    created = table_names(database_path)
    assert "alembic_version" in created
    assert "collections" in created
    assert "videos" in created
    assert "video_fts" in created

    # Deve ser idempotente quando a aplicação reinicia.
    upgrade_database(database_url)
    assert "videos" in table_names(database_path)

    downgrade_database(database_url)
    remaining = table_names(database_path)
    assert "collections" not in remaining
    assert "videos" not in remaining
    assert "video_fts" not in remaining


def test_alembic_adopts_legacy_sqlite_database_without_losing_rows(tmp_path):
    database_path = tmp_path / "legacy.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "CREATE TABLE collections (id INTEGER PRIMARY KEY, theme VARCHAR(255), "
            "theme_slug VARCHAR(255), sources TEXT, languages TEXT, quantity_requested INTEGER)"
        )
        connection.execute(
            "INSERT INTO collections "
            "(id, theme, theme_slug, sources, languages, quantity_requested) "
            "VALUES (1, 'natureza', 'natureza', 'pexels', 'pt', 1)"
        )
        connection.execute(
            "CREATE TABLE videos (id INTEGER PRIMARY KEY, file_hash VARCHAR(64), "
            "source VARCHAR(64), title VARCHAR(512), description TEXT, author VARCHAR(255), "
            "theme VARCHAR(255), tags TEXT, transcription TEXT)"
        )

    database_url = f"sqlite+aiosqlite:///{database_path.as_posix()}"
    upgrade_database(database_url)

    with sqlite3.connect(database_path) as connection:
        collection_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(collections)")
        }
        video_columns = {row[1] for row in connection.execute("PRAGMA table_info(videos)")}
        theme = connection.execute(
            "SELECT theme FROM collections WHERE id = 1"
        ).fetchone()[0]

    assert theme == "natureza"
    assert {"media_filter", "strip_audio", "require_theme_relevance"} <= collection_columns
    assert {"media_type", "media_score", "fingerprint_json", "graph_json"} <= video_columns
