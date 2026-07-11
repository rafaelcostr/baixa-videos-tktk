from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field


@dataclass
class GraphNode:
    id: str
    type: str
    label: str
    weight: float = 1.0
    meta: dict = field(default_factory=dict)


@dataclass
class GraphEdge:
    source: str
    target: str
    relation: str
    weight: float = 1.0


@dataclass
class SceneGraph:
    scene_index: int
    start_time: float
    end_time: float
    duration: float
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    pace: str | None = None
    transition: str | None = None

    def to_dict(self) -> dict:
        return {
            "scene_index": self.scene_index,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "duration": self.duration,
            "pace": self.pace,
            "transition": self.transition,
            "nodes": [asdict(node) for node in self.nodes],
            "edges": [asdict(edge) for edge in self.edges],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)


@dataclass
class MediaGraph:
    video_id: int | None = None
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    scenes: list[SceneGraph] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "video_id": self.video_id,
            "nodes": [asdict(node) for node in self.nodes],
            "edges": [asdict(edge) for edge in self.edges],
            "scenes": [scene.to_dict() for scene in self.scenes],
            "stats": {
                "node_count": len(self.nodes),
                "edge_count": len(self.edges),
                "scene_count": len(self.scenes),
            },
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def _pace_from_duration(duration: float) -> str:
    if duration <= 1.5:
        return "rapido"
    if duration <= 4.0:
        return "medio"
    return "lento"


def _transition_between(prev_duration: float | None, current_duration: float) -> str:
    if prev_duration is None:
        return "abertura"
    if abs(prev_duration - current_duration) < 0.5:
        return "corte_seco"
    if current_duration < prev_duration * 0.6:
        return "aceleracao"
    if current_duration > prev_duration * 1.4:
        return "desaceleracao"
    return "continuidade"


def build_scene_graph(
    *,
    scene_index: int,
    start_time: float,
    end_time: float,
    duration: float,
    objects: str | None = None,
    visual_objects: str | None = None,
    emotion: str | None = None,
    content_type: str | None = None,
    tags: str | None = None,
    description: str | None = None,
    dominant_color: str | None = None,
    ocr_text: str | None = None,
    motion_score: float | None = None,
    prev_duration: float | None = None,
) -> SceneGraph:
    scene_id = f"scene:{scene_index}"
    graph = SceneGraph(
        scene_index=scene_index,
        start_time=start_time,
        end_time=end_time,
        duration=duration,
        pace=_pace_from_duration(duration),
        transition=_transition_between(prev_duration, duration),
    )

    graph.nodes.append(
        GraphNode(
            id=scene_id,
            type="scene",
            label=f"Cena {scene_index}",
            weight=1.0,
            meta={"start": start_time, "end": end_time, "duration": duration},
        )
    )

    for obj in dict.fromkeys(_split_csv(objects) + _split_csv(visual_objects)):
        node_id = f"object:{obj.lower()}"
        graph.nodes.append(GraphNode(id=node_id, type="object", label=obj, weight=1.0))
        graph.edges.append(GraphEdge(source=scene_id, target=node_id, relation="contains"))

    if emotion:
        node_id = f"emotion:{emotion.lower()}"
        graph.nodes.append(GraphNode(id=node_id, type="emotion", label=emotion, weight=1.0))
        graph.edges.append(GraphEdge(source=scene_id, target=node_id, relation="feels"))

    if content_type:
        node_id = f"content:{content_type.lower()}"
        graph.nodes.append(GraphNode(id=node_id, type="content_type", label=content_type))
        graph.edges.append(GraphEdge(source=scene_id, target=node_id, relation="is_type"))

    if dominant_color:
        node_id = f"color:{dominant_color.lower()}"
        graph.nodes.append(GraphNode(id=node_id, type="color", label=dominant_color))
        graph.edges.append(GraphEdge(source=scene_id, target=node_id, relation="has_color"))

    for tag in _split_csv(tags)[:8]:
        node_id = f"tag:{tag.lower()}"
        graph.nodes.append(GraphNode(id=node_id, type="tag", label=tag))
        graph.edges.append(GraphEdge(source=scene_id, target=node_id, relation="tagged"))

    if description:
        graph.nodes.append(
            GraphNode(
                id=f"text:desc:{scene_index}",
                type="text",
                label=description[:120],
                weight=0.6,
            )
        )
        graph.edges.append(
            GraphEdge(source=scene_id, target=f"text:desc:{scene_index}", relation="describes")
        )

    if ocr_text:
        snippet = " ".join(ocr_text.split()[:12])
        graph.nodes.append(
            GraphNode(id=f"text:ocr:{scene_index}", type="text", label=snippet, weight=0.7)
        )
        graph.edges.append(
            GraphEdge(source=scene_id, target=f"text:ocr:{scene_index}", relation="shows_text")
        )

    if motion_score is not None:
        motion_label = "estatico" if motion_score < 0.2 else "moderado" if motion_score < 0.55 else "dinamico"
        node_id = f"motion:{motion_label}"
        graph.nodes.append(
            GraphNode(
                id=node_id,
                type="motion",
                label=motion_label,
                weight=motion_score,
                meta={"score": motion_score},
            )
        )
        graph.edges.append(GraphEdge(source=scene_id, target=node_id, relation="moves_as"))

    return graph


def build_media_graph(
    *,
    video_id: int | None,
    theme: str | None,
    title: str | None,
    author: str | None,
    source: str | None,
    emotion: str | None,
    content_type: str | None,
    dominant_color: str | None,
    objects: str | None,
    visual_objects: str | None,
    tags: str | None,
    scenes: list[dict],
    motion_score: float | None = None,
) -> MediaGraph:
    graph = MediaGraph(video_id=video_id)
    root_id = f"video:{video_id or 'unknown'}"
    graph.nodes.append(
        GraphNode(
            id=root_id,
            type="video",
            label=title or theme or root_id,
            meta={"source": source, "theme": theme},
        )
    )

    if theme:
        theme_id = f"theme:{theme.lower()}"
        graph.nodes.append(GraphNode(id=theme_id, type="theme", label=theme))
        graph.edges.append(GraphEdge(source=root_id, target=theme_id, relation="about"))

    if author:
        author_id = f"author:{author.lower()}"
        graph.nodes.append(GraphNode(id=author_id, type="author", label=author))
        graph.edges.append(GraphEdge(source=root_id, target=author_id, relation="created_by"))

    if source:
        source_id = f"source:{source.lower()}"
        graph.nodes.append(GraphNode(id=source_id, type="source", label=source))
        graph.edges.append(GraphEdge(source=root_id, target=source_id, relation="from"))

    if emotion:
        emotion_id = f"emotion:{emotion.lower()}"
        graph.nodes.append(GraphNode(id=emotion_id, type="emotion", label=emotion))
        graph.edges.append(GraphEdge(source=root_id, target=emotion_id, relation="feels"))

    if content_type:
        type_id = f"content:{content_type.lower()}"
        graph.nodes.append(GraphNode(id=type_id, type="content_type", label=content_type))
        graph.edges.append(GraphEdge(source=root_id, target=type_id, relation="is_type"))

    if dominant_color:
        color_id = f"color:{dominant_color.lower()}"
        graph.nodes.append(GraphNode(id=color_id, type="color", label=dominant_color))
        graph.edges.append(GraphEdge(source=root_id, target=color_id, relation="has_color"))

    for obj in dict.fromkeys(_split_csv(objects) + _split_csv(visual_objects)):
        obj_id = f"object:{obj.lower()}"
        graph.nodes.append(GraphNode(id=obj_id, type="object", label=obj))
        graph.edges.append(GraphEdge(source=root_id, target=obj_id, relation="contains"))

    for tag in _split_csv(tags)[:12]:
        tag_id = f"tag:{tag.lower()}"
        graph.nodes.append(GraphNode(id=tag_id, type="tag", label=tag))
        graph.edges.append(GraphEdge(source=root_id, target=tag_id, relation="tagged"))

    prev_duration: float | None = None
    for scene in scenes:
        scene_graph = build_scene_graph(
            scene_index=int(scene.get("scene_index") or 0),
            start_time=float(scene.get("start_time") or 0),
            end_time=float(scene.get("end_time") or 0),
            duration=float(scene.get("duration") or 0),
            objects=scene.get("objects"),
            visual_objects=scene.get("visual_objects"),
            emotion=scene.get("emotion"),
            content_type=scene.get("content_type"),
            tags=scene.get("tags"),
            description=scene.get("description"),
            dominant_color=dominant_color,
            motion_score=motion_score,
            prev_duration=prev_duration,
        )
        graph.scenes.append(scene_graph)
        scene_node_id = f"scene:{scene_graph.scene_index}"
        graph.nodes.append(
            GraphNode(
                id=scene_node_id,
                type="scene",
                label=f"Cena {scene_graph.scene_index}",
                meta={"duration": scene_graph.duration, "pace": scene_graph.pace},
            )
        )
        graph.edges.append(GraphEdge(source=root_id, target=scene_node_id, relation="has_scene"))
        prev_duration = scene_graph.duration

    # Liga cenas em sequência
    for index in range(len(graph.scenes) - 1):
        left = f"scene:{graph.scenes[index].scene_index}"
        right = f"scene:{graph.scenes[index + 1].scene_index}"
        graph.edges.append(
            GraphEdge(
                source=left,
                target=right,
                relation="next",
                weight=1.0,
            )
        )

    return graph
