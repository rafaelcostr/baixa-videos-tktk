import asyncio

from app.modules.discovery import service
from app.modules.discovery.contracts import DiscoveryResult
from app.pipeline.context import PipelineContext
from app.pipeline.contracts import StageStatus
from app.pipeline.stages.discovery import DiscoveryStage


def context():
    return PipelineContext(
        collection_id=1,
        theme="natureza",
        sources=["pexels"],
        languages=["pt"],
        media_filter="video",
        target=2,
    )


async def test_discovery_stage_returns_unique_candidates(monkeypatch):
    async def fake_discovery(*args, **kwargs):
        return DiscoveryResult(items=[{"url": "a"}, {"url": "a"}, {"url": "b"}])

    monkeypatch.setattr(service, "run_discovery", fake_discovery)
    result = await DiscoveryStage().run(
        object(), context(), limit=5, require_theme_relevance=True
    )

    assert result.ok is True
    assert result.value == [{"url": "a"}, {"url": "b"}]


async def test_discovery_stage_skips_when_no_new_candidates(monkeypatch):
    current = context()
    current.seen_urls.add("a")

    async def fake_discovery(*args, **kwargs):
        return DiscoveryResult(items=[{"url": "a"}])

    monkeypatch.setattr(service, "run_discovery", fake_discovery)
    result = await DiscoveryStage().run(
        object(), current, limit=5, require_theme_relevance=False
    )

    assert result.status is StageStatus.SKIPPED


async def test_discovery_stage_converts_timeout_to_retryable_failure(monkeypatch):
    async def slow_discovery(*args, **kwargs):
        await asyncio.sleep(0.05)
        return DiscoveryResult()

    monkeypatch.setattr(service, "run_discovery", slow_discovery)
    result = await DiscoveryStage(timeout_seconds=0.001).run(
        object(), context(), limit=5, require_theme_relevance=True
    )

    assert result.status is StageStatus.FAILED
    assert result.retryable is True
    assert "demorou" in result.reason


async def test_discovery_stage_converts_error_to_failure(monkeypatch):
    async def broken_discovery(*args, **kwargs):
        raise RuntimeError("fonte indisponível")

    monkeypatch.setattr(service, "run_discovery", broken_discovery)
    result = await DiscoveryStage().run(
        object(), context(), limit=5, require_theme_relevance=True
    )

    assert result.status is StageStatus.FAILED
    assert result.retryable is True
    assert "fonte indisponível" in result.reason
