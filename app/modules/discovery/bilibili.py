from __future__ import annotations

import logging
import re
from html import unescape

import httpx
import yt_dlp

from app.modules.discovery.base import base_ytdlp_opts

logger = logging.getLogger(__name__)

# Frases compostas PT → chinês (língua nativa do Bilibili).
_THEME_CN_PHRASES: list[tuple[tuple[str, ...], tuple[str, ...], list[str]]] = [
    (
        ("animal", "animais", "wildlife"),
        ("selva", "floresta", "jungle", "forest", "selvagem", "selvagens"),
        ["丛林动物", "野生动物", "热带雨林动物", "动物世界 纪录片", "非洲野生动物"],
    ),
    (
        ("gta",),
        ("mapa", "map"),
        ["GTA6 地图", "GTA 地图对比", "侠盗猎车手 地图"],
    ),
    (
        ("gta",),
        ("trailer",),
        ["GTA6 预告片", "侠盗猎车手6 预告"],
    ),
    (
        ("natureza", "nature"),
        (),
        ["自然纪录片", "大自然 风景"],
    ),
    (
        ("documentario", "documentário", "documentary"),
        (),
        ["纪录片"],
    ),
]

_PT_EN = {
    "animais": "animals",
    "animal": "animal",
    "selva": "jungle",
    "floresta": "forest",
    "natureza": "nature",
    "selvagem": "wildlife",
    "selvagens": "wildlife",
    "mapa": "map",
    "trailer": "trailer",
    "documentario": "documentary",
    "documentário": "documentary",
}

_WORD_CN = {
    "animals": "动物",
    "animal": "动物",
    "animais": "动物",
    "jungle": "丛林",
    "selva": "丛林",
    "forest": "森林",
    "floresta": "森林",
    "wildlife": "野生动物",
    "nature": "自然",
    "natureza": "自然",
    "map": "地图",
    "mapa": "地图",
    "trailer": "预告片",
    "documentary": "纪录片",
    "documentario": "纪录片",
    "documentário": "纪录片",
    "gta": "GTA",
}

_PT_STOP = {
    "da",
    "de",
    "do",
    "das",
    "dos",
    "e",
    "a",
    "o",
    "os",
    "as",
    "um",
    "uma",
    "no",
    "na",
    "em",
    "com",
    "por",
}

_LOW_QUALITY = re.compile(
    r"\b("
    r"nursery|rhymes?|kids?|children|chu\s*chu|cocomelon|peppa|"
    r"learn(?:ing)?\s+animals?|animal\s+names?|surprise\s+eggs?|"
    r"abc\s+song|baby\s+song|cartoon|desenho|infantil|minecraft|"
    r"mod\b|mods\b"
    r")\b|"
    r"儿歌|儿童|动画片|早教|启蒙|宝宝|双语MV|我的世界|模组|总动员|动画短片",
    re.I,
)

_PREFERRED = re.compile(
    r"纪录片|野生动物|实拍|非洲|雨林|大自然|动物世界|national\s*geographic|bbc",
    re.I,
)

_HAS_CJK = re.compile(r"[\u4e00-\u9fff]")

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.bilibili.com",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5",
}


def bilibili_search_queries(theme: str) -> list[str]:
    """Prioriza chinês (nativo do Bilibili); EN só como fallback."""
    base = re.sub(r"\s+", " ", (theme or "").strip())
    if not base:
        return []

    words = re.findall(r"[A-Za-zÀ-ÿ0-9]+", base.lower())
    blob = " ".join(words)
    queries: list[str] = []

    for primary, secondary, phrases in _THEME_CN_PHRASES:
        if not any(key in blob for key in primary):
            continue
        if secondary and not any(key in blob for key in secondary):
            continue
        queries.extend(phrases)

    # Tradução palavra a palavra → CN
    cn_words = []
    for word in words:
        if word in _PT_STOP:
            continue
        cn_words.append(_WORD_CN.get(word) or _WORD_CN.get(_PT_EN.get(word, word), ""))
    cn_words = [w for w in cn_words if w]
    if cn_words:
        queries.append(" ".join(dict.fromkeys(cn_words)))

    # EN curto só no fim (pior recall de conteúdo nativo)
    en_words = [_PT_EN.get(w, w) for w in words if w not in _PT_STOP]
    en = " ".join(en_words).strip()
    if en and en.lower() != base.lower():
        queries.append(en)

    # Não coloca o PT no topo — Bilibili quase não indexa PT.
    queries.append(base)

    deduped: list[str] = []
    seen: set[str] = set()
    for query in queries:
        key = query.strip()
        if not key or key.lower() in seen:
            continue
        seen.add(key.lower())
        deduped.append(key)
    return deduped


def _clean_title(value: str) -> str:
    text = unescape(re.sub(r"<[^>]+>", " ", value or ""))
    return re.sub(r"\s+", " ", text).strip()[:500]


def _is_low_quality(item: dict[str, str]) -> bool:
    blob = f"{item.get('title') or ''} {item.get('description') or ''}"
    return bool(_LOW_QUALITY.search(blob))


def _rank_key(item: dict[str, str]) -> tuple[int, int, int]:
    """Prefere chinês + documental/real; evita infantil/jogo."""
    title = item.get("title") or ""
    blob = f"{title} {item.get('description') or ''}"
    has_cjk = 1 if _HAS_CJK.search(title) else 0
    low = 0 if _is_low_quality(item) else 1
    preferred = 1 if _PREFERRED.search(blob) else 0
    return (low, preferred, has_cjk)


def _search_html(query: str, limit: int, client: httpx.Client) -> list[dict[str, str]]:
    """Busca BV ids na página; metadados só dos primeiros (evita travar a coleta)."""
    response = client.get(
        "https://search.bilibili.com/all",
        params={"keyword": query},
        timeout=20.0,
    )
    response.raise_for_status()
    bvids = list(dict.fromkeys(re.findall(r"BV\w{10}", response.text)))[: max(limit, 1)]
    items: list[dict[str, str]] = []

    # No máximo N chamadas de metadados por query — o resto vai só com URL.
    meta_budget = min(len(bvids), max(6, limit))

    for index, bvid in enumerate(bvids):
        title = ""
        description = ""
        author = ""
        if index < meta_budget:
            try:
                view = client.get(
                    "https://api.bilibili.com/x/web-interface/view",
                    params={"bvid": bvid},
                    timeout=12.0,
                )
                payload = view.json()
                if int(payload.get("code", -1)) == 0 and isinstance(payload.get("data"), dict):
                    data = payload["data"]
                    title = _clean_title(str(data.get("title") or ""))
                    description = _clean_title(str(data.get("desc") or ""))[:500]
                    owner = data.get("owner") or {}
                    author = str(owner.get("name") or "")[:255]
            except Exception as exc:
                logger.debug("Falha ao obter metadados %s: %s", bvid, exc)

        items.append(
            {
                "url": f"https://www.bilibili.com/video/{bvid}",
                "title": title,
                "description": description,
                "author": author,
            }
        )
        if len(items) >= limit:
            break
    return items


def _ytdlp_opts(*, flat: bool, limit: int) -> dict:
    return {
        **base_ytdlp_opts(),
        "extract_flat": "in_playlist" if flat else False,
        "playlistend": limit,
        "skip_download": True,
        "ignoreerrors": True,
        "noplaylist": False,
        "http_headers": dict(_HEADERS),
    }


def _entry_to_item(entry: dict) -> dict[str, str] | None:
    if not entry:
        return None
    video_id = str(entry.get("id") or "")
    url = entry.get("webpage_url") or entry.get("url")
    if not url and video_id:
        if video_id.startswith("BV"):
            url = f"https://www.bilibili.com/video/{video_id}"
        else:
            url = f"https://www.bilibili.com/video/av{video_id}"
    if not url:
        return None
    url_s = str(url)
    if url_s.startswith("http://"):
        url_s = "https://" + url_s[len("http://") :]
    if "bilibili.com" not in url_s or "/cheese/" in url_s or "/live/" in url_s:
        return None
    return {
        "url": url_s.split("?")[0],
        "title": str(entry.get("title") or "")[:500],
        "description": str(entry.get("description") or "")[:500],
        "author": str(entry.get("uploader") or entry.get("channel") or "")[:255],
    }


def _search_ytdlp(query: str, limit: int) -> list[dict[str, str]]:
    n = max(1, limit)
    search_expr = f"bilisearch{n}:{query}"
    try:
        with yt_dlp.YoutubeDL(_ytdlp_opts(flat=False, limit=n)) as ydl:
            info = ydl.extract_info(search_expr, download=False)
    except Exception as exc:
        logger.warning("Bilibili yt-dlp search falhou (%s): %s", query, exc)
        return []

    items: list[dict[str, str]] = []
    seen: set[str] = set()
    for entry in (info or {}).get("entries") or []:
        item = _entry_to_item(entry or {})
        if not item or item["url"] in seen:
            continue
        seen.add(item["url"])
        items.append(item)
        if len(items) >= limit:
            break
    return items


def _search_once(query: str, limit: int, client: httpx.Client | None = None) -> list[dict[str, str]]:
    owns_client = client is None
    http = client or httpx.Client(headers=_HEADERS, follow_redirects=True, timeout=25.0)
    try:
        if owns_client:
            try:
                http.get("https://www.bilibili.com", timeout=15.0)
            except Exception:
                pass
        try:
            items = _search_html(query, limit, http)
            if items:
                return items
        except Exception as exc:
            logger.warning("Bilibili HTML search falhou (%s): %s", query, exc)
        return _search_ytdlp(query, limit)
    finally:
        if owns_client:
            http.close()


def discover_bilibili_items(theme: str, limit: int) -> list[dict[str, str]]:
    """Busca no Bilibili priorizando queries em chinês (rápido, sem travar)."""
    queries = bilibili_search_queries(theme)
    if not queries:
        return []

    # Cap duro: coleta não pode ficar minutos em busca.
    hard_limit = min(max(1, limit), 24)
    preferred = [q for q in queries if _HAS_CJK.search(q)]
    fallback = [q for q in queries if not _HAS_CJK.search(q)]
    ordered = (preferred + fallback)[:2]  # 2 queries CN bastam

    raw: list[dict[str, str]] = []
    seen: set[str] = set()
    per_query = max(6, (hard_limit + 1) // max(1, len(ordered)))

    with httpx.Client(headers=_HEADERS, follow_redirects=True, timeout=20.0) as client:
        try:
            client.get("https://www.bilibili.com", timeout=10.0)
        except Exception:
            pass

        for query in ordered:
            if len(raw) >= hard_limit * 2:
                break
            try:
                batch = _search_once(query, per_query, client=client)
            except Exception as exc:
                logger.warning("Falha ao buscar Bilibili para '%s': %s", query, exc)
                continue
            for item in batch:
                if item["url"] in seen:
                    continue
                seen.add(item["url"])
                raw.append(item)

    cleaned = [item for item in raw if not _is_low_quality(item)]
    if not cleaned:
        cleaned = raw
    cleaned.sort(key=_rank_key, reverse=True)

    if not cleaned:
        logger.warning("Bilibili sem resultados para tema '%s' (queries=%s)", theme, ordered)
    else:
        logger.info(
            "Bilibili: %s itens para '%s' via %s",
            len(cleaned[:hard_limit]),
            theme,
            ordered,
        )
    return cleaned[:hard_limit]


def discover_bilibili_urls(theme: str, limit: int) -> list[str]:
    return [item["url"] for item in discover_bilibili_items(theme, limit)]
