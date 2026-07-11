import pytest

pytestmark = pytest.mark.integration


async def test_media_catalog_empty_state(client, api_headers):
    license_stats = await client.get("/api/media/license", headers=api_headers)
    clusters = await client.get("/api/media/clusters", headers=api_headers)
    objects = await client.get("/api/media/objects", headers=api_headers)
    styles = await client.get("/api/media/styles", headers=api_headers)
    cache = await client.get("/api/media/cache/stats", headers=api_headers)
    plugins = await client.get("/api/media/plugins", headers=api_headers)
    sources = await client.get("/api/discovery/sources", headers=api_headers)

    assert license_stats.status_code == 200
    assert license_stats.json()["total"] == 0
    assert clusters.status_code == 200
    assert clusters.json()["total"] == 0
    assert objects.status_code == 200
    assert styles.status_code == 200
    assert cache.status_code == 200
    assert plugins.status_code == 200
    assert sources.status_code == 200
    assert len(sources.json()) > 0


async def test_media_catalog_missing_resources(client, api_headers):
    responses = [
        await client.get("/api/media/quality/999", headers=api_headers),
        await client.get("/api/media/similar/999", headers=api_headers),
        await client.get("/api/media/graph/999", headers=api_headers),
        await client.get("/api/media/relationships/999", headers=api_headers),
        await client.get("/api/media/plugins/999", headers=api_headers),
    ]

    assert all(response.status_code == 404 for response in responses)


async def test_reprocess_requires_video_ids_or_theme(client, api_headers):
    response = await client.post(
        "/api/media/reprocess", json={"video_ids": []}, headers=api_headers
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Nenhum vídeo para reprocessar"
