import importlib
from types import SimpleNamespace

import pytest

from app.config import settings
from app.pipeline.contracts import StageResult
from app.pipeline.errors import CollectionCancelled
from app.workers.pipeline import CollectionPipeline

pipeline_module = importlib.import_module("app.workers.pipeline")


class FakeSession:
    def __init__(self, collection=None, *, database_status=None):
        self.collection = collection
        self.database_status = database_status
        self.commits = 0

    async def get(self, model, identifier):
        return self.collection

    async def scalar(self, statement):
        return self.database_status

    async def commit(self):
        self.commits += 1

    def add(self, value):
        pass


class SessionContext:
    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, *args):
        return False


def collection(**overrides):
    values = {
        "id": 7,
        "status": "pending",
        "error_message": None,
        "completed_at": None,
        "theme": "natureza",
        "sources": "pexels",
        "languages": "pt",
        "media_filter": "video",
        "quantity_requested": 1,
        "skip_duplicates": True,
        "skip_react_videos": False,
        "require_theme_relevance": False,
        "max_duration": 30,
        "download_subtitles": False,
        "only_without_subtitles": False,
        "download_music": False,
        "strip_audio": False,
        "save_thumbnail": False,
        "save_stats": False,
        "min_duration": None,
        "min_resolution_w": 1080,
        "min_resolution_h": 1920,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


async def test_pipeline_run_ignores_missing_collection(monkeypatch):
    session = FakeSession()
    monkeypatch.setattr(pipeline_module, "SessionLocal", lambda: SessionContext(session))

    await CollectionPipeline().run(999)

    assert session.commits == 0


async def test_pipeline_run_marks_pre_cancelled_collection(monkeypatch):
    current = collection(status="cancelled")
    session = FakeSession(current)
    monkeypatch.setattr(pipeline_module, "SessionLocal", lambda: SessionContext(session))

    await CollectionPipeline().run(current.id)

    assert current.status == "cancelled"
    assert "parada" in current.error_message
    assert session.commits == 1


async def test_pipeline_run_records_unexpected_failure(monkeypatch):
    current = collection(status="processing")
    session = FakeSession(current)
    instance = CollectionPipeline()
    monkeypatch.setattr(pipeline_module, "SessionLocal", lambda: SessionContext(session))

    async def broken_execute(*args):
        raise RuntimeError("falha controlada")

    monkeypatch.setattr(instance, "_execute", broken_execute)
    await instance.run(current.id)

    assert current.status == "failed"
    assert current.error_message == "falha controlada"


async def test_cancel_guard_checks_memory_and_database(monkeypatch):
    instance = CollectionPipeline()
    current = collection()
    session = FakeSession(current, database_status="cancelled")
    monkeypatch.setattr(pipeline_module, "is_cancel_requested", lambda identifier: False)

    with pytest.raises(CollectionCancelled):
        await instance._ensure_not_cancelled(session, current)
    assert current.status == "cancelled"

    monkeypatch.setattr(pipeline_module, "is_cancel_requested", lambda identifier: True)
    with pytest.raises(CollectionCancelled):
        await instance._ensure_not_cancelled(session, current)


async def test_pipeline_refuses_unavailable_storage(monkeypatch):
    instance = CollectionPipeline()
    current = collection()
    session = FakeSession(current)
    monkeypatch.setattr(
        pipeline_module, "get_storage_usage", lambda: SimpleNamespace(ready=False)
    )

    with pytest.raises(RuntimeError, match="Armazenamento indisponível"):
        await instance._execute(session, current)


async def test_try_save_item_rejects_duplicate_url(monkeypatch, tmp_path):
    instance = CollectionPipeline()
    current = collection()
    monkeypatch.setattr(settings, "enable_relevance_agent", False)

    async def duplicate(*args, **kwargs):
        return True

    monkeypatch.setattr(pipeline_module, "is_duplicate", duplicate)
    saved = await instance._try_save_item(
        FakeSession(current),
        current,
        item={"url": "https://example.com/a", "source": "pexels"},
        paths={"videos": tmp_path},
        media_filter="video",
    )
    assert saved is False


async def test_try_save_item_rejects_language_before_download(monkeypatch, tmp_path):
    instance = CollectionPipeline()
    current = collection(skip_duplicates=False)
    monkeypatch.setattr(settings, "enable_relevance_agent", False)
    language = importlib.import_module("app.modules.discovery.language_filter")
    monkeypatch.setattr(language, "should_skip_for_language", lambda **kwargs: True)

    saved = await instance._try_save_item(
        FakeSession(current),
        current,
        item={"url": "https://example.com/a", "source": "pexels", "title": "English"},
        paths={"videos": tmp_path},
        media_filter="video",
    )
    assert saved is False


async def test_try_save_item_handles_download_failure(monkeypatch, tmp_path):
    instance = CollectionPipeline()
    current = collection(skip_duplicates=False, languages="")
    monkeypatch.setattr(settings, "enable_relevance_agent", False)
    monkeypatch.setattr(pipeline_module, "download_video", lambda *args, **kwargs: None)

    saved = await instance._try_save_item(
        FakeSession(current),
        current,
        item={"url": "https://example.com/a", "source": "pexels"},
        paths={"videos": tmp_path},
        media_filter="video",
    )
    assert saved is False


class FakeStorage:
    name = "local"

    def __init__(self, root):
        self.root = root

    def ensure_theme_dirs(self, theme, source=None):
        base = self.root / (source or "theme")
        videos = base / "videos"
        videos.mkdir(parents=True, exist_ok=True)
        return {"base": base, "videos": videos}


async def prepare_execute(monkeypatch, instance, tmp_path):
    monkeypatch.setattr(
        pipeline_module, "get_storage_usage", lambda: SimpleNamespace(ready=True)
    )
    monkeypatch.setattr(pipeline_module, "get_storage", lambda: FakeStorage(tmp_path))

    async def not_cancelled(*args):
        return None

    async def event(*args, **kwargs):
        return None

    monkeypatch.setattr(instance, "_ensure_not_cancelled", not_cancelled)
    monkeypatch.setattr(pipeline_module, "emit_event", event)


async def test_execute_completes_when_discovery_has_no_candidates(monkeypatch, tmp_path):
    class EmptyDiscovery:
        async def run(self, *args, **kwargs):
            return StageResult.skipped("Nenhum candidato novo encontrado")

    instance = CollectionPipeline(discovery_stage=EmptyDiscovery())
    current = collection(progress_total=0, progress_current=0)
    session = FakeSession(current)
    await prepare_execute(monkeypatch, instance, tmp_path)

    await instance._execute(session, current)

    assert current.status == "completed"
    assert "Nenhum candidato" not in current.error_message
    assert "Não encontrou mídia" in current.error_message
    assert current.progress_total == 1


async def test_execute_tracks_saved_candidate(monkeypatch, tmp_path):
    class OneCandidate:
        async def run(self, *args, **kwargs):
            return StageResult.success(
                [{"url": "https://example.com/a", "source": "pexels", "title": "Rio"}]
            )

    instance = CollectionPipeline(discovery_stage=OneCandidate())
    current = collection(progress_total=0, progress_current=0)
    session = FakeSession(current)
    await prepare_execute(monkeypatch, instance, tmp_path)

    async def save(*args, **kwargs):
        return True

    monkeypatch.setattr(instance, "_try_save_item", save)
    await instance._execute(session, current)

    assert current.status == "completed"
    assert current.progress_current == 1
    assert current.error_message is None


async def test_execute_counts_filtered_candidate(monkeypatch, tmp_path):
    class CandidateThenEmpty:
        calls = 0

        async def run(self, *args, **kwargs):
            self.calls += 1
            if self.calls == 1:
                return StageResult.success(
                    [{"url": "https://example.com/a", "source": "pexels"}]
                )
            return StageResult.skipped("fim")

    instance = CollectionPipeline(discovery_stage=CandidateThenEmpty())
    current = collection(progress_total=0, progress_current=0)
    session = FakeSession(current)
    await prepare_execute(monkeypatch, instance, tmp_path)

    async def reject(*args, **kwargs):
        return False

    monkeypatch.setattr(instance, "_try_save_item", reject)
    await instance._execute(session, current)

    assert current.status == "completed"
    assert "Tentativas filtradas: 1" in current.error_message


async def test_execute_handles_unexpected_discovery_error(monkeypatch, tmp_path):
    class BrokenDiscovery:
        async def run(self, *args, **kwargs):
            raise RuntimeError("adaptador quebrado")

    instance = CollectionPipeline(discovery_stage=BrokenDiscovery())
    current = collection(progress_total=0, progress_current=0)
    session = FakeSession(current)
    await prepare_execute(monkeypatch, instance, tmp_path)

    await instance._execute(session, current)

    assert current.status == "completed"
    assert "Não encontrou mídia" in current.error_message


async def run_download_filter(
    monkeypatch,
    tmp_path,
    *,
    info,
    media_type="video",
    media_filter="video",
    **collection_overrides,
):
    instance = CollectionPipeline()
    current = collection(skip_duplicates=False, languages="", **collection_overrides)
    monkeypatch.setattr(settings, "enable_relevance_agent", False)
    media_file = tmp_path / "download.mp4"
    media_file.write_bytes(b"fake-media")
    monkeypatch.setattr(
        pipeline_module,
        "download_video",
        lambda *args, **kwargs: {
            "file_path": media_file,
            "info": info,
            "media_type": media_type,
        },
    )
    return await instance._try_save_item(
        FakeSession(current),
        current,
        item={"url": "https://example.com/a", "source": "pexels"},
        paths={"videos": tmp_path},
        media_filter=media_filter,
    )


async def test_try_save_item_rejects_wrong_media_type(monkeypatch, tmp_path):
    saved = await run_download_filter(
        monkeypatch,
        tmp_path,
        info={"duration": 10},
        media_type="image",
        media_filter="video",
    )
    assert saved is False


async def test_try_save_item_rejects_short_duration(monkeypatch, tmp_path):
    saved = await run_download_filter(
        monkeypatch,
        tmp_path,
        info={"duration": 3},
        min_duration=5,
    )
    assert saved is False


async def test_try_save_item_rejects_long_duration(monkeypatch, tmp_path):
    saved = await run_download_filter(
        monkeypatch,
        tmp_path,
        info={"duration": 60},
        max_duration=30,
    )
    assert saved is False


async def test_try_save_item_rejects_low_resolution(monkeypatch, tmp_path):
    saved = await run_download_filter(
        monkeypatch,
        tmp_path,
        info={"duration": 10, "width": 640, "height": 360},
    )
    assert saved is False
