import pytest

from app.api.routes import admin

pytestmark = pytest.mark.integration


async def test_dashboard_and_library_stats_are_empty_on_new_database(client, api_headers):
    dashboard = await client.get("/api/dashboard")
    stats = await client.get("/api/stats")

    assert dashboard.status_code == 200
    assert dashboard.json()["total_videos"] == 0
    assert dashboard.json()["total_collections"] == 0
    assert dashboard.json()["storage"]["ready"] is True
    assert stats.status_code == 200
    assert stats.json()["total_videos"] == 0


async def test_empty_video_and_sync_endpoints(client, api_headers):
    videos = await client.get("/api/videos")
    sync = await client.get("/api/contentos/sync", headers=api_headers)

    assert videos.status_code == 200
    assert videos.json() == []
    assert sync.status_code == 200
    assert sync.json() == {"count": 0, "events": []}


async def test_missing_resources_return_404(client, api_headers):
    responses = [
        await client.get("/api/videos/999"),
        await client.post("/api/videos/999/reanalyze", headers=api_headers),
        await client.post("/api/collections/999/stop", headers=api_headers),
        await client.post("/api/collections/999/restart", headers=api_headers),
        await client.delete("/api/collections/999", headers=api_headers),
        await client.patch("/api/schedules/999/toggle", headers=api_headers),
        await client.delete("/api/schedules/999", headers=api_headers),
        await client.delete("/api/webhooks/999", headers=api_headers),
    ]

    assert all(response.status_code == 404 for response in responses)


async def test_admin_endpoints_use_isolated_services(client, api_headers, monkeypatch):
    async def fake_cluster(session):
        return {"clusters": 2, "videos_clustered": 4}

    async def fake_duplicates(session):
        return [{"hash": "abc", "count": 2, "videos": []}]

    monkeypatch.setattr(admin, "run_clustering", fake_cluster)
    monkeypatch.setattr(admin, "find_duplicate_groups", fake_duplicates)

    cluster = await client.post("/api/admin/cluster", headers=api_headers)
    duplicates = await client.get("/api/admin/duplicates", headers=api_headers)
    queue = await client.get("/api/admin/queue", headers=api_headers)
    storage = await client.get("/api/admin/storage", headers=api_headers)
    cleanup = await client.post(
        "/api/admin/storage/cleanup?dry_run=true", headers=api_headers
    )

    assert cluster.json() == {"clusters": 2, "videos_clustered": 4}
    assert duplicates.json()["total"] == 1
    assert queue.status_code == 200
    assert storage.json()["ready"] is True
    assert cleanup.json() == {"dry_run": True, "files": 0, "bytes": 0}


async def test_invalid_collection_and_schedule_payloads(client, api_headers):
    invalid_theme = await client.post(
        "/api/collections", json={"theme": "../segredo"}, headers=api_headers
    )
    invalid_schedule = await client.post(
        "/api/schedules",
        json={"name": "Teste", "theme": "../segredo"},
        headers=api_headers,
    )

    assert invalid_theme.status_code == 400
    assert invalid_schedule.status_code == 400
