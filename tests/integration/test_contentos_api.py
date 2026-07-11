import pytest

from app.api.routes import contentos

pytestmark = pytest.mark.integration


async def test_contentos_empty_clip_queries(client, api_headers):
    single = await client.post("/api/contentos/clips", json={}, headers=api_headers)
    batch = await client.post(
        "/api/contentos/clips/batch",
        json={"requests": [{}, {"theme": "natureza"}]},
        headers=api_headers,
    )

    assert single.status_code == 200
    assert single.json() == {"total": 0, "items": []}
    assert batch.status_code == 200
    assert [result["total"] for result in batch.json()["results"]] == [0, 0]


async def test_contentos_semantic_results_are_filtered(client, api_headers, monkeypatch):
    async def fake_semantic_search(*args, **kwargs):
        return (
            [
                {
                    "type": "scene",
                    "score": 0.9,
                    "video_id": 1,
                    "scene_id": 2,
                    "theme": "natureza",
                    "title": "Floresta",
                    "source": "pexels",
                    "duration": 8.0,
                    "width": 1080,
                    "height": 1920,
                    "objects": "tree,river",
                    "media_score": 80.0,
                    "license_type": "royalty_free",
                },
                {
                    "type": "scene",
                    "score": 0.5,
                    "video_id": 3,
                    "duration": 120.0,
                    "width": 640,
                    "height": 360,
                    "objects": "car",
                    "license_type": "restricted",
                },
            ],
            2,
        )

    monkeypatch.setattr(contentos, "semantic_search", fake_semantic_search)
    response = await client.post(
        "/api/contentos/clips",
        json={
            "query": "rio na floresta",
            "objects": ["tree"],
            "max_duration": 20,
            "commercial_only": True,
        },
        headers=api_headers,
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["title"] == "Floresta"


async def test_contentos_missing_video_endpoints(client, api_headers):
    scenes = await client.get("/api/contentos/video/999/scenes", headers=api_headers)
    reanalyze = await client.post(
        "/api/contentos/video/999/reanalyze", headers=api_headers
    )

    assert scenes.status_code == 404
    assert reanalyze.status_code == 404
