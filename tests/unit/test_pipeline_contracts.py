from types import SimpleNamespace

from app.pipeline.context import PipelineContext
from app.pipeline.contracts import StageResult, StageStatus


def collection():
    return SimpleNamespace(id=10, theme="natureza", sources="tiktok, youtube_shorts", languages="pt,en", media_filter="video", quantity_requested=3)

def test_context_configuration_and_progress():
    context = PipelineContext.from_collection(collection())
    assert context.sources == ["tiktok", "youtube_shorts"]
    assert context.remaining == 3
    context.register_saved()
    context.register_skipped()
    assert (context.downloaded, context.skipped, context.remaining) == (1, 1, 2)

def test_context_deduplicates_candidates():
    context = PipelineContext.from_collection(collection())
    assert context.register_candidates([{"url": "a"}, {"url": "a"}, {"url": "b"}, {}]) == [{"url": "a"}, {"url": "b"}]
    assert context.register_candidates([{"url": "a"}]) == []

def test_stage_result_factories():
    assert StageResult.success([1]).ok is True
    failure = StageResult.failed("timeout", retryable=True)
    assert failure.status is StageStatus.FAILED
    assert failure.retryable is True
