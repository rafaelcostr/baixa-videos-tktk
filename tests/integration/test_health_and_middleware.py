import pytest

import app.main as main_module
from app.config import settings

pytestmark = pytest.mark.integration


async def test_liveness_and_security_headers(client):
    response = await client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in response.headers["content-security-policy"]


async def test_readiness_returns_503_when_dependency_is_unavailable(client, monkeypatch):
    async def unavailable():
        return {"ready": False, "checks": {"database": {"ready": False}}}

    monkeypatch.setattr(main_module, "readiness_status", unavailable)
    response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["ready"] is False


async def test_request_size_limit_rejects_large_payload(client, monkeypatch):
    monkeypatch.setattr(settings, "max_request_body_bytes", 8)

    response = await client.post(
        "/api/collections",
        content=b'{"theme":"payload muito grande"}',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["detail"] == "Requisição muito grande"
