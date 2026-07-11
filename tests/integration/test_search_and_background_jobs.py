import pytest

from app.api.routes import admin, media, search, semantic

pytestmark = pytest.mark.integration


async def test_search_and_semantic_contracts(client, monkeypatch):
    async def fake_search(*args, **kwargs):
        return [], 0

    async def fake_semantic(*args, **kwargs):
        return [], 0

    monkeypatch.setattr(search, "search_videos", fake_search)
    monkeypatch.setattr(semantic, "semantic_search", fake_semantic)

    regular = await client.get("/api/search?q=natureza")
    semantic_response = await client.get("/api/semantic-search?q=natureza")

    assert regular.status_code == 200
    assert regular.json() == {"total": 0, "items": []}
    assert semantic_response.status_code == 200
    assert semantic_response.json() == {"total": 0, "items": []}


async def test_background_jobs_are_queued_without_execution(
    client, api_headers, monkeypatch
):
    labels = []

    async def fake_enqueue(job, *, label="job"):
        labels.append(label)

    monkeypatch.setattr(admin.job_queue, "enqueue", fake_enqueue)
    monkeypatch.setattr(media.job_queue, "enqueue", fake_enqueue)

    reindex = await client.post("/api/admin/reindex-all", headers=api_headers)
    reprocess = await client.post(
        "/api/media/reprocess",
        json={"video_ids": [10, 20]},
        headers=api_headers,
    )

    assert reindex.status_code == 200
    assert reprocess.status_code == 200
    assert reprocess.json()["queued"] == 2
    assert labels == ["reindex-all", "reprocess-2"]


async def test_media_recommendation_contract(client, api_headers, monkeypatch):
    async def fake_recommend(*args, **kwargs):
        return {
            "query": "natureza",
            "theme": None,
            "total": 0,
            "suggested_themes": [],
            "expanded_queries": [],
            "items": [],
        }

    monkeypatch.setattr(media, "recommend_media", fake_recommend)
    response = await client.post(
        "/api/media/recommend",
        json={"query": "natureza"},
        headers=api_headers,
    )

    assert response.status_code == 200
    assert response.json()["total"] == 0
