import pytest

from app.api.routes import collections

pytestmark = pytest.mark.integration


async def test_collection_requires_api_key(client):
    response = await client.post("/api/collections", json={"theme": "natureza"})
    assert response.status_code == 401


async def test_collection_crud_without_running_pipeline(client, api_headers, monkeypatch):
    queued = []

    async def fake_enqueue(job, *, label="job"):
        queued.append(label)

    monkeypatch.setattr(collections.job_queue, "enqueue", fake_enqueue)

    created = await client.post(
        "/api/collections",
        json={"theme": "Natureza Brasil", "quantity": 2},
        headers=api_headers,
    )
    assert created.status_code == 200
    payload = created.json()
    collection_id = payload["id"]
    assert payload["theme"] == "Natureza Brasil"
    assert payload["status"] == "pending"
    assert queued == [f"collection-{collection_id}"]

    listed = await client.get("/api/collections")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [collection_id]

    stopped = await client.post(
        f"/api/collections/{collection_id}/stop", headers=api_headers
    )
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "cancelled"

    restarted = await client.post(
        f"/api/collections/{collection_id}/restart", headers=api_headers
    )
    assert restarted.status_code == 200
    assert restarted.json()["status"] == "pending"
    assert queued[-1] == f"collection-{collection_id}-restart"

    deleted = await client.delete(f"/api/collections/{collection_id}", headers=api_headers)
    assert deleted.status_code == 200
    assert deleted.json() == {"ok": True, "id": collection_id}

    missing = await client.get(f"/api/collections/{collection_id}")
    assert missing.status_code == 404
