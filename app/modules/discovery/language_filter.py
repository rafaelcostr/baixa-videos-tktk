from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)

_PT_MARKERS = re.compile(
    r"\b(não|nao|você|voce|também|tambem|muito|mais|para|com|uma|uns|umas|"
    r"isso|aqui|agora|então|entao|porque|quando|onde|como|sobre|depois|"
    r"antes|ainda|já|ja|só|so|sem|pelo|pela|dos|das|nos|nas|meu|minha|"
    r"seu|sua|nosso|nossa|eles|elas|este|esta|esse|essa|aquele|aquela|"
    r"brasil|brasileiro|brasileira|português|portugues|legendado|"
    r"gameplay|mapa|trailer|vazou|oficial)\b|"
    r"[ãõáéíóúâêôç]",
    re.I,
)

_EN_MARKERS = re.compile(
    r"\b(the|and|with|this|that|from|your|you|are|was|were|have|has|will|"
    r"what|when|where|which|their|they|them|about|into|just|like|really|"
    r"reaction|reacting|watching|explained|storyline|backwards|trailer|"
    r"gameplay|map comparison|whole story)\b",
    re.I,
)

_EN_ONLY_STRONG = re.compile(
    r"\b(reaction to|reacting to|my reaction|watching this|explained|"
    r"the whole story|played backwards|i can't believe|can't believe|"
    r"oh my god|omg)\b",
    re.I,
)


def _normalize_langs(languages: list[str] | None) -> set[str]:
    if not languages:
        return set()
    out: set[str] = set()
    for lang in languages:
        code = (lang or "").strip().lower().replace("_", "-")
        if not code:
            continue
        out.add(code.split("-")[0])
    return out


def detect_text_language(text: str | None) -> str | None:
    blob = re.sub(r"\s+", " ", (text or "").strip())
    if len(blob) < 12:
        return None
    try:
        from langdetect import DetectorFactory, detect

        DetectorFactory.seed = 0
        return detect(blob)
    except Exception:
        return None


def text_matches_allowed_languages(
    text: str | None,
    languages: list[str] | None,
    *,
    info: dict | None = None,
) -> bool:
    """False = idioma fora do permitido (ex.: inglês com só PT marcado)."""
    allowed = _normalize_langs(languages)
    if not allowed:
        return True
    # Se o usuário aceitou inglês, não bloqueia por idioma.
    if "en" in allowed and len(allowed) > 1:
        # PT+EN: só rejeita idiomas claramente fora (ex. zh/ja/ko/ru) se detectável
        pass
    if allowed == {"en"}:
        return True

    parts = [text or ""]
    if info:
        parts.extend(
            [
                str(info.get("title") or ""),
                str(info.get("description") or ""),
                str(info.get("fulltitle") or ""),
            ]
        )
        meta_lang = info.get("language") or info.get("lang")
        if meta_lang:
            meta = str(meta_lang).lower().split("-")[0]
            if meta in allowed:
                return True
            # Metadado explícito fora do permitido
            if meta and meta not in {"und", "unknown", ""} and meta not in allowed:
                # Só confia se for EN e PT-only
                if "pt" in allowed and "en" not in allowed and meta == "en":
                    return False

    blob = " ".join(p for p in parts if p).strip()
    if not blob:
        return True

    if "pt" in allowed and "en" not in allowed:
        if _EN_ONLY_STRONG.search(blob):
            return False
        en_hits = len(_EN_MARKERS.findall(blob))
        pt_hits = len(_PT_MARKERS.findall(blob))
        if en_hits >= 3 and pt_hits == 0:
            return False
        if en_hits >= 5 and pt_hits <= 1:
            return False

    detected = detect_text_language(blob)
    if not detected:
        return True
    if detected in allowed:
        return True
    # PT-only: rejeita inglês/espanhol/etc. detectados
    if "pt" in allowed and "en" not in allowed and detected != "pt":
        logger.info("Idioma detectado '%s' fora do permitido %s", detected, sorted(allowed))
        return False
    if detected not in allowed and detected in {"en", "es", "fr", "de", "it", "ru", "ja", "zh", "ko"}:
        if "en" not in allowed or detected != "en":
            logger.info("Idioma detectado '%s' fora do permitido %s", detected, sorted(allowed))
            return False
    return True


def should_skip_for_language(
    *,
    info: dict | None,
    languages: list[str] | None,
    extra_text: str | None = None,
) -> bool:
    """True = descartar por idioma."""
    allowed = _normalize_langs(languages)
    if not allowed:
        return False
    # PT+EN juntos: não filtra agressivamente (usuário aceitou os dois).
    if "pt" in allowed and "en" in allowed:
        return False
    return not text_matches_allowed_languages(extra_text, languages, info=info)
