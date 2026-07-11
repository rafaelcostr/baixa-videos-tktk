from __future__ import annotations

import json
import logging
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import QueryExpansion

logger = logging.getLogger(__name__)

GENERIC_SUFFIXES = [
    "luxury",
    "night",
    "drone",
    "aerial",
    "skyline",
    "business",
    "beach",
    "downtown",
    "cinematic",
    "4k",
]

THEME_EXPANSIONS: dict[str, list[str]] = {
    "dubai": [
        "Dubai luxury",
        "Dubai skyline",
        "Dubai night",
        "Dubai millionaire",
        "Dubai business",
        "Dubai drone",
        "Burj Khalifa",
        "UAE",
        "Luxury cars Dubai",
        "Dubai beach",
        "Dubai aerial",
        "Dubai downtown",
    ],
    "gta": [
        "GTA 6",
        "GTA gameplay",
        "GTA cinematic",
        "GTA luxury",
        "GTA night city",
    ],
    "luxury": [
        "luxury lifestyle",
        "luxury cars",
        "luxury hotel",
        "millionaire lifestyle",
        "supercars",
    ],
}

TRANSLATIONS: dict[str, dict[str, str]] = {
    "carro": "car",
    "praia": "beach",
    "noite": "night",
    "luxo": "luxury",
    "cidade": "city",
    "viagem": "travel",
    "dinheiro": "money",
    "negócios": "business",
    "negocios": "business",
}


def _normalize_key(theme: str) -> str:
    return re.sub(r"\s+", " ", theme.strip().lower())


def _expand_with_suffixes(theme: str, max_terms: int) -> list[str]:
    base = theme.strip()
    terms = [base]
    for suffix in GENERIC_SUFFIXES:
        terms.append(f"{base} {suffix}")
        if len(terms) >= max_terms:
            break
    return terms


def expand_query(
    theme: str,
    *,
    languages: list[str] | None = None,
    max_terms: int | None = None,
) -> list[str]:
    if not settings.enable_query_expansion:
        return [theme.strip()]

    limit = max_terms or settings.query_expansion_max_terms
    key = _normalize_key(theme)
    terms: list[str] = [theme.strip()]

    # Temas específicos (mapa, trailer, leak...) — não diluir com "luxury/drone".
    specific = any(
        token in key
        for token in (
            "mapa",
            "map",
            "trailer",
            "gameplay",
            "leak",
            "leaked",
            "vice city",
            "loading",
        )
    )
    if specific:
        # Mantém o tema original + 1-2 variações leves em inglês/pt.
        extras = [theme.strip()]
        if "mapa" in key and "map" not in key:
            extras.append(re.sub(r"mapa", "map", theme, flags=re.I))
        if "map" in key and "mapa" not in key:
            extras.append(re.sub(r"\bmap\b", "mapa", theme, flags=re.I))
        for item in extras:
            if item and item not in terms:
                terms.append(item)
        return terms[: max(3, min(limit, 5))]

    if key in THEME_EXPANSIONS:
        terms.extend(THEME_EXPANSIONS[key])
    else:
        for dict_key, values in THEME_EXPANSIONS.items():
            if dict_key in key or key in dict_key:
                terms.extend(values[:4])

    terms.append(theme.strip())
    terms.extend(_expand_with_suffixes(theme, max(3, limit // 2)))

    lang_codes = [(lang or "").lower().split("-")[0] for lang in (languages or []) if lang]
    pt_only = bool(lang_codes) and all(code == "pt" for code in lang_codes)

    if languages:
        for lang in languages:
            if lang.startswith("pt"):
                for pt_word, en_word in TRANSLATIONS.items():
                    if pt_word in key:
                        # Com só PT, não empurra busca para inglês.
                        if not pt_only:
                            terms.append(re.sub(pt_word, en_word, key, flags=re.IGNORECASE))
                            terms.append(f"{en_word} {theme}")
                if pt_only:
                    base = theme.strip()
                    terms.extend(
                        [
                            f"{base} português",
                            f"{base} brasil",
                            f"{base} brasileiro",
                            f"{base} br",
                        ]
                    )

    deduped: list[str] = []
    seen: set[str] = set()
    for term in terms:
        cleaned = re.sub(r"\s+", " ", term.strip())
        if not cleaned:
            continue
        lowered = cleaned.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        deduped.append(cleaned)
        if len(deduped) >= limit:
            break

    return deduped or [theme.strip()]


async def get_cached_expansion(session: AsyncSession, theme: str) -> list[str] | None:
    key = _normalize_key(theme)
    row = await session.scalar(select(QueryExpansion).where(QueryExpansion.theme_key == key))
    if not row:
        return None
    try:
        return json.loads(row.expanded_terms_json)
    except json.JSONDecodeError:
        return None


async def cache_expansion(session: AsyncSession, theme: str, terms: list[str]) -> None:
    key = _normalize_key(theme)
    row = await session.scalar(select(QueryExpansion).where(QueryExpansion.theme_key == key))
    payload = json.dumps(terms, ensure_ascii=False)
    if row:
        row.theme = theme.strip()
        row.expanded_terms_json = payload
    else:
        session.add(
            QueryExpansion(
                theme_key=key,
                theme=theme.strip(),
                expanded_terms_json=payload,
            )
        )
    await session.flush()


async def expand_query_cached(
    session: AsyncSession | None,
    theme: str,
    *,
    languages: list[str] | None = None,
) -> list[str]:
    if session is not None:
        cached = await get_cached_expansion(session, theme)
        if cached:
            return cached

    terms = expand_query(theme, languages=languages)
    if session is not None:
        await cache_expansion(session, theme, terms)
    return terms
