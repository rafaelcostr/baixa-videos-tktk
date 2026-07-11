import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.api.routes import discovery
from app.database.migrate import migrate_schema
from app.database.models import Base
from app.modules.discovery.contracts import DiscoveryResult, SourceAttempt

pytestmark = pytest.mark.integration


async def test_discovery_preview_with_persisted_statistics(client, api_headers, monkeypatch):
    async def fake_discovery(*args, **kwargs):
        return DiscoveryResult(
            items=[{"url": "https://example.com/video", "source": "pexels"}],
            expanded_queries=["natureza floresta"],
            ranked_sources=["pexels"],
            source_attempts=[
                SourceAttempt(
                    source="pexels",
                    query="natureza",
                    success=True,
                    urls_found=1,
                    latency_ms=10.0,
                )
            ],
        )

    monkeypatch.setattr(discovery, "run_discovery", fake_discovery)
    response = await client.post(
        "/api/discovery/preview",
        json={"theme": "natureza", "persist_stats": True},
        headers=api_headers,
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["source_attempts"][0]["success"] is True


async def test_discovery_preview_rejects_unsafe_theme(client, api_headers):
    response = await client.post(
        "/api/discovery/preview",
        json={"theme": "../segredo"},
        headers=api_headers,
    )
    assert response.status_code == 400


async def test_sqlite_migration_creates_search_index(tmp_path):
    database = tmp_path / "migration.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{database.as_posix()}")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
            await migrate_schema(connection)
            result = await connection.execute(
                text(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='table' AND name='video_fts'"
                )
            )
            assert result.scalar_one() == "video_fts"
    finally:
        await engine.dispose()
