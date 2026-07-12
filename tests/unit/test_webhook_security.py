import httpx

from app.services import webhooks


async def test_webhook_connects_to_validated_ip_with_original_host_and_sni(monkeypatch):
    calls = []

    def fake_resolve(url):
        return url, ["93.184.216.34"]

    class FakeResponse:
        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            calls.append((url, kwargs))
            return FakeResponse()

    monkeypatch.setattr(webhooks, "resolve_external_url", fake_resolve)
    monkeypatch.setattr(webhooks.httpx, "AsyncClient", FakeClient)

    await webhooks._send_webhook(
        "https://hooks.example.com:8443/events?source=mediaos",
        "indexed",
        {"video_id": 7},
        "secret",
    )

    assert calls[0][0] == "https://93.184.216.34:8443/events?source=mediaos"
    assert calls[0][1]["headers"]["Host"] == "hooks.example.com:8443"
    assert calls[0][1]["extensions"]["sni_hostname"] == b"hooks.example.com"
    assert calls[0][1]["headers"]["X-MediaOS-Signature"].startswith("sha256=")


async def test_webhook_tries_next_prevalidated_ip_on_transport_failure(monkeypatch):
    calls = []

    monkeypatch.setattr(
        webhooks,
        "resolve_external_url",
        lambda url: (url, ["93.184.216.34", "93.184.216.35"]),
    )

    class FakeResponse:
        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            calls.append(url)
            if len(calls) == 1:
                raise httpx.ConnectError("indisponível")
            return FakeResponse()

    monkeypatch.setattr(webhooks.httpx, "AsyncClient", FakeClient)

    await webhooks._send_webhook("https://example.com/hook", "indexed", {}, None)

    assert calls == [
        "https://93.184.216.34:443/hook",
        "https://93.184.216.35:443/hook",
    ]
