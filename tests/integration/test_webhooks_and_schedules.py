import pytest

from app.api.routes import schedules

pytestmark = pytest.mark.integration


async def test_webhook_crud_hides_secret_from_list(client, api_headers):
    created = await client.post(
        "/api/webhooks",
        json={
            "name": "ContentOS",
            "url": "https://example.com/media-hook",
            "secret": "do-not-expose",
        },
        headers=api_headers,
    )
    assert created.status_code == 200
    webhook_id = created.json()["id"]

    listed = await client.get("/api/webhooks", headers=api_headers)
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == webhook_id
    assert "secret" not in listed.json()[0]

    deleted = await client.delete(f"/api/webhooks/{webhook_id}", headers=api_headers)
    assert deleted.status_code == 200


async def test_webhook_rejects_private_destination(client, api_headers):
    response = await client.post(
        "/api/webhooks",
        json={"name": "Local", "url": "http://127.0.0.1/hook"},
        headers=api_headers,
    )
    assert response.status_code == 400


async def test_schedule_create_toggle_and_delete(client, api_headers, monkeypatch):
    registered = []
    monkeypatch.setattr(schedules, "register_job", lambda job: registered.append(job.id))

    created = await client.post(
        "/api/schedules",
        json={"name": "Coleta diária", "theme": "natureza", "quantity": 3},
        headers=api_headers,
    )
    assert created.status_code == 200
    schedule_id = created.json()["id"]
    assert registered == [schedule_id]

    toggled = await client.patch(
        f"/api/schedules/{schedule_id}/toggle", headers=api_headers
    )
    assert toggled.status_code == 200
    assert toggled.json()["enabled"] is False

    deleted = await client.delete(f"/api/schedules/{schedule_id}", headers=api_headers)
    assert deleted.status_code == 200
