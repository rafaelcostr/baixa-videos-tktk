from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings
from app.database.db import get_db
from app.database.models import Base
from app.main import app

pytestmark = pytest.mark.integration


@pytest_asyncio.fixture
async def test_database(tmp_path: Path):
    database_path = tmp_path / "integration.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path.as_posix()}")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async def override_database():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_database
    try:
        yield session_factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        await engine.dispose()


@pytest_asyncio.fixture
async def client(test_database, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "require_api_key", True)
    monkeypatch.setattr(settings, "contentos_api_key", "integration-secret")
    monkeypatch.setattr(settings, "media_dir", tmp_path / "media")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http_client:
        yield http_client


@pytest.fixture
def api_headers():
    return {"X-Api-Key": "integration-secret"}
