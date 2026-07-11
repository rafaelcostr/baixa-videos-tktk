from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import RelevanceFeedback
from app.services.embeddings import cosine_similarity, embed_text, embedding_to_json
from app.utils import slugify

logger = logging.getLogger(__name__)

# Tokens fracos demais para exigir overlap com o tema.
STOPWORDS = {
    "a", "o", "os", "as", "de", "da", "do", "das", "dos", "e", "em", "um", "uma",
    "the", "and", "or", "of", "to", "in", "on", "for", "with", "is", "are",
    "video", "videos", "tiktok", "shorts", "viral", "fyp", "foryou", "edit",
}

# Sinônimos PT ↔ EN para overlap de relevância (Bilibili/YouTube gringo).
TOKEN_SYNONYMS: dict[str, set[str]] = {
    "animais": {"animals", "animal", "wildlife", "动物", "野生动物"},
    "animal": {"animals", "animais", "wildlife", "动物"},
    "animals": {"animais", "animal", "wildlife", "动物"},
    "selva": {"jungle", "forest", "rainforest", "丛林", "热带雨林"},
    "jungle": {"selva", "floresta", "forest", "丛林"},
    "floresta": {"forest", "jungle", "woods", "森林"},
    "forest": {"floresta", "selva", "jungle", "森林"},
    "selvagem": {"wildlife", "wild", "野生"},
    "wildlife": {"selvagem", "wild", "animals", "野生动物"},
    "natureza": {"nature", "自然"},
    "nature": {"natureza", "自然"},
    "mapa": {"map", "地图"},
    "map": {"mapa", "地图"},
    "jogo": {"game", "gaming"},
    "game": {"jogo", "gaming"},
    "carro": {"car", "cars"},
    "car": {"carro", "cars"},
    "cidade": {"city"},
    "city": {"cidade"},
    "praia": {"beach"},
    "beach": {"praia"},
    "documentario": {"documentary", "纪录片"},
    "documentário": {"documentary", "纪录片"},
    "documentary": {"documentario", "documentário", "纪录片"},
    "动物": {"animais", "animals", "animal"},
    "丛林": {"selva", "jungle"},
    "野生动物": {"wildlife", "animais", "animals"},
    "纪录片": {"documentary", "documentario"},
}

# Se o tema é sobre jogo/mapa/gameplay, estes termos no título = irrelevante.
OFFTOPIC_PATTERNS = [
    r"\bdanc(e|ing|a|ando|ar)\b",
    r"\bdan[cç]a\b",
    r"\bthirst\b",
    r"\bonlyfans\b",
    r"\bbikini\b",
    r"\blingerie\b",
    r"\bgrwm\b",
    r"\boutfit\b",
    r"\bmakeup\b",
    r"\bmaquiagem\b",
    r"\bcollab\b",
    r"\btrend\s+is\s+so\s+funny\b",
    r"\bhot\s+girl\b",
    r"\bgirl\s+tutorial\b",
]

_OFFTOPIC = [re.compile(p, re.I) for p in OFFTOPIC_PATTERNS]
_TOKEN = re.compile(r"[a-zA-Z0-9À-ÿ\u4e00-\u9fff]{2,}")


@dataclass
class RelevanceVerdict:
    score: float
    accepted: bool
    reason: str


def _theme_key(theme: str) -> str:
    return slugify(theme) or theme.strip().lower()


def _tokens(text: str) -> set[str]:
    return {
        t.lower()
        for t in _TOKEN.findall(text or "")
        if t.lower() not in STOPWORDS and len(t) >= 2
    }


def _expand_tokens(tokens: set[str]) -> set[str]:
    expanded = set(tokens)
    for token in tokens:
        expanded.update(TOKEN_SYNONYMS.get(token, set()))
    return expanded


def _candidate_text(title: str | None, description: str | None, tags: str | None = None) -> str:
    return " ".join(part for part in [title, description, tags] if part).strip()


def _keyword_overlap(theme: str, candidate: str) -> float:
    theme_tokens = _expand_tokens(_tokens(theme))
    cand_tokens = _expand_tokens(_tokens(candidate))
    if not theme_tokens or not cand_tokens:
        return 0.0
    hit = theme_tokens & cand_tokens
    base_theme = _tokens(theme) or theme_tokens
    return min(1.0, len(hit) / max(1, len(base_theme)))


def _looks_offtopic_for_theme(theme: str, candidate: str) -> bool:
    theme_l = theme.lower()
    gamey = any(
        word in theme_l
        for word in ("gta", "mapa", "map", "gameplay", "trailer", "rockstar", "jogo", "game")
    )
    if not gamey:
        return False
    return any(p.search(candidate) for p in _OFFTOPIC)


def _cjk_theme_hit(theme: str, candidate: str) -> float:
    """Overlap por substring CN (chinês não tem espaços — regex sozinho falha)."""
    if not candidate:
        return 0.0
    theme_tokens = _expand_tokens(_tokens(theme))
    # Inclui traduções CN conhecidas do tema
    needles: set[str] = set()
    for token in theme_tokens:
        needles.add(token)
        needles.update(TOKEN_SYNONYMS.get(token, set()))
    # Frases CN curtas relevantes
    cn_needles = [n for n in needles if re.search(r"[\u4e00-\u9fff]", n)]
    if not cn_needles:
        return 0.0
    hits = sum(1 for n in cn_needles if n in candidate)
    return min(1.0, hits / max(1, min(3, len(cn_needles))))


def score_relevance(
    theme: str,
    *,
    title: str | None = None,
    description: str | None = None,
    tags: str | None = None,
    accepted_embeddings: list[list[float]] | None = None,
    rejected_embeddings: list[list[float]] | None = None,
) -> RelevanceVerdict:
    """Pontua 0..1 se o candidato combina com o tema."""
    candidate = _candidate_text(title, description, tags)
    if not candidate:
        return RelevanceVerdict(0.15, False, "sem título/descrição")

    if _looks_offtopic_for_theme(theme, candidate):
        return RelevanceVerdict(0.05, False, "fora do tema (ex.: dança/trend)")

    overlap = max(_keyword_overlap(theme, candidate), _cjk_theme_hit(theme, candidate))
    semantic = 0.0
    theme_vec = embed_text(theme)
    cand_vec = embed_text(candidate)
    if theme_vec and cand_vec:
        semantic = max(0.0, float(cosine_similarity(theme_vec, cand_vec)))

    learn_boost = 0.0
    if cand_vec and accepted_embeddings:
        sims = [cosine_similarity(cand_vec, vec) for vec in accepted_embeddings if vec]
        if sims:
            learn_boost += 0.15 * max(sims)
    if cand_vec and rejected_embeddings:
        sims = [cosine_similarity(cand_vec, vec) for vec in rejected_embeddings if vec]
        if sims:
            learn_boost -= 0.20 * max(sims)

    # Overlap de palavras-chave pesa forte para temas específicos ("mapa", "gta 6").
    score = (0.45 * semantic) + (0.45 * overlap) + learn_boost
    score = max(0.0, min(1.0, score))

    min_score = getattr(settings, "relevance_min_score", 0.42)
    # Exige algum overlap mínimo quando o tema tem tokens claros
    theme_tokens = _tokens(theme)
    if len(theme_tokens) >= 2 and overlap <= 0.0 and semantic < 0.50:
        return RelevanceVerdict(score * 0.5, False, "sem palavras do tema")

    # Título CN com hit de tema: aceita com limiar um pouco menor
    if overlap >= 0.34 and re.search(r"[\u4e00-\u9fff]", candidate):
        min_score = min(min_score, 0.32)

    accepted = score >= min_score
    reason = "ok" if accepted else f"score baixo ({score:.2f})"
    return RelevanceVerdict(score, accepted, reason)


async def load_learning_embeddings(
    session: AsyncSession,
    theme: str,
    *,
    limit: int = 40,
) -> tuple[list[list[float]], list[list[float]]]:
    key = _theme_key(theme)
    result = await session.execute(
        select(RelevanceFeedback)
        .where(RelevanceFeedback.theme_key == key)
        .order_by(RelevanceFeedback.created_at.desc())
        .limit(limit)
    )
    accepted: list[list[float]] = []
    rejected: list[list[float]] = []
    for row in result.scalars().all():
        if not row.embedding_json:
            continue
        try:
            vec = json.loads(row.embedding_json)
        except json.JSONDecodeError:
            continue
        if not isinstance(vec, list):
            continue
        if row.decision == "accept":
            accepted.append(vec)
        elif row.decision == "reject":
            rejected.append(vec)
    return accepted, rejected


async def record_relevance_feedback(
    session: AsyncSession,
    *,
    theme: str,
    decision: str,
    title: str | None = None,
    description: str | None = None,
    url: str | None = None,
    source: str | None = None,
    score: float | None = None,
    reason: str | None = None,
) -> None:
    text = _candidate_text(title, description)
    embedding = embed_text(text) if text else None
    session.add(
        RelevanceFeedback(
            theme_key=_theme_key(theme),
            theme=theme,
            decision=decision,
            title=(title or "")[:512] or None,
            description=(description or "")[:2000] or None,
            url=url,
            source=source,
            score=score,
            reason=reason,
            embedding_json=embedding_to_json(embedding) if embedding else None,
            created_at=datetime.now(timezone.utc),
        )
    )


async def learned_query_boosts(session: AsyncSession, theme: str, *, limit: int = 8) -> list[str]:
    """Sugere termos extras a partir de títulos aceitos no passado."""
    key = _theme_key(theme)
    result = await session.execute(
        select(RelevanceFeedback)
        .where(
            RelevanceFeedback.theme_key == key,
            RelevanceFeedback.decision == "accept",
        )
        .order_by(RelevanceFeedback.created_at.desc())
        .limit(30)
    )
    counts: dict[str, int] = {}
    theme_tokens = _tokens(theme)
    for row in result.scalars().all():
        for token in _tokens(row.title or ""):
            if token in theme_tokens:
                continue
            counts[token] = counts.get(token, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: item[1], reverse=True)
    return [f"{theme} {token}" for token, _ in ranked[:limit]]
