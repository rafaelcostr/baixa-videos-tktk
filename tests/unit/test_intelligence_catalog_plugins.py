from pathlib import Path
from types import SimpleNamespace

from app.modules.catalog.fingerprint import VisualFingerprint
from app.modules.catalog.similarity import fingerprint_similarity
from app.modules.intelligence.license import detect_license, is_commercial_safe
from app.modules.intelligence.media_score import apply_scores_to_video, compute_media_score
from app.modules.intelligence.scene_graph import build_media_graph, build_scene_graph
from app.modules.plugins import runner
from app.modules.plugins.contracts import PluginMeta, PluginResult
from app.services.intelligence import IntelligenceResult


def test_license_detection_uses_metadata_and_source_defaults():
    explicit = detect_license(
        source="reddit",
        info={"license": "Creative Commons CC-BY"},
    )
    stock = detect_license(source="pexels")
    restricted = detect_license(source="tiktok")

    assert explicit.license_type == "creative_commons"
    assert explicit.commercial_safe is True
    assert stock.license_type == "royalty_free"
    assert restricted.license_type == "restricted"
    assert is_commercial_safe(stock.license_type) is True
    assert is_commercial_safe("invalid") is False
    assert is_commercial_safe(None) is False


def test_media_score_rewards_complete_commercial_media():
    intelligence = IntelligenceResult(
        summary="Cena de natureza",
        content_type="cinematic",
        visual_labels="forest,river",
        visual_objects="tree,water",
        embedding_json="[1, 0]",
        visual_embedding_json="[1, 0]",
    )
    complete = compute_media_score(
        media_type="video",
        width=1080,
        height=1920,
        likes=500,
        views=5000,
        shares=100,
        normalized_path="normalized.mp4",
        transcription="texto",
        ocr_text="legenda",
        tags="natureza",
        thumb_path="thumb.jpg",
        audio_path="audio.mp3",
        codec_audio="aac",
        license_type="royalty_free",
        intelligence=intelligence,
    )
    incomplete = compute_media_score(
        media_type="video",
        width=None,
        height=None,
        likes=None,
        views=None,
        shares=None,
        normalized_path=None,
        transcription=None,
        ocr_text=None,
        tags=None,
        thumb_path=None,
        audio_path=None,
        codec_audio=None,
        license_type="restricted",
        intelligence=None,
    )

    assert complete.total > incomplete.total
    assert complete.resolution == 100
    assert complete.license == 100

    video = SimpleNamespace()
    apply_scores_to_video(
        video,
        intelligence=intelligence,
        license_type="royalty_free",
        license_details="stock",
        breakdown=complete,
    )
    assert video.media_score == complete.total
    assert '"total"' in video.media_score_details


def test_fingerprint_similarity_scores_identical_media_higher(monkeypatch):
    monkeypatch.setattr(
        "app.modules.catalog.similarity.hamming_distance", lambda left, right: 0
    )
    left = VisualFingerprint(
        clip_embedding=[1.0, 0.0],
        perceptual_hash="aaaa",
        color_histogram=[1.0, 0.0],
        dominant_colors=["#ffffff"],
        object_histogram={"tree": 2},
        motion_score=0.2,
    )
    identical = VisualFingerprint.from_json(left.to_json())
    different = VisualFingerprint(
        clip_embedding=[0.0, 1.0],
        perceptual_hash=None,
        color_histogram=[0.0, 1.0],
        dominant_colors=["#000000"],
        object_histogram={"car": 1},
        motion_score=1.0,
    )

    same_score = fingerprint_similarity(left, identical)
    different_score = fingerprint_similarity(left, different)
    assert same_score["total"] > different_score["total"]
    assert same_score["objects"] == 1.0


def test_scene_and_media_graph_include_entities_and_transitions():
    scene = build_scene_graph(
        scene_index=1,
        start_time=0,
        end_time=2,
        duration=2,
        objects="tree,river",
        visual_objects="tree,person",
        emotion="calm",
        content_type="nature",
        tags="green,water",
        description="Uma floresta junto ao rio",
        dominant_color="green",
        ocr_text="proteja a natureza",
        motion_score=0.7,
    )
    graph = build_media_graph(
        video_id=10,
        theme="natureza",
        title="Floresta",
        author="autor",
        source="pexels",
        emotion="calm",
        content_type="nature",
        dominant_color="green",
        objects="tree,river",
        visual_objects="person",
        tags="green,water",
        scenes=[scene.to_dict()],
        motion_score=0.7,
    )

    assert scene.pace == "medio"
    assert scene.transition == "abertura"
    assert any(node.type == "motion" for node in scene.nodes)
    assert graph.to_dict()["stats"]["scene_count"] == 1
    assert '"video_id": 10' in graph.to_json()


def test_plugin_runner_isolates_failure_and_merges_tags(monkeypatch, tmp_path):
    class GoodPlugin:
        meta = PluginMeta("good", "Good", "works")

        def analyze(self, ctx):
            return PluginResult(name="good", tags=["viral", "hook"])

    class BrokenPlugin:
        meta = PluginMeta("broken", "Broken", "fails")

        def analyze(self, ctx):
            raise RuntimeError("plugin failure")

    monkeypatch.setattr(runner, "list_enabled_plugins", lambda: [GoodPlugin(), BrokenPlugin()])
    intelligence = IntelligenceResult(ai_tags="existing")
    extras = runner.apply_plugins(
        intelligence,
        media_path=Path(tmp_path / "video.mp4"),
        theme="natureza",
    )

    assert extras["good"]["ok"] is True
    assert extras["broken"]["ok"] is False
    assert "plugin failure" in extras["broken"]["error"]
    assert intelligence.ai_tags == "existing,viral,hook"


def test_plugin_runner_handles_empty_registry(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "list_enabled_plugins", lambda: [])
    intelligence = IntelligenceResult(plugin_extras={"old": {}})

    assert runner.apply_plugins(intelligence, media_path=tmp_path / "video.mp4") == {}
    assert intelligence.plugin_extras == {}
