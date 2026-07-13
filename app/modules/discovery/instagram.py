from __future__ import annotations

import logging
import re
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx

logger = logging.getLogger(__name__)

_IG_POST = re.compile(
    r"https?://(?:www\.)?instagram\.com/(?:[\w._]+/)?(?:reel|p|tv)/([A-Za-z0-9_-]+)",
    re.I,
)
_IG_PROFILE = re.compile(
    r"https?://(?:www\.)?instagram\.com/([A-Za-z0-9._]+)/?(?:\?.*)?$",
    re.I,
)
_RESERVED = {
    "reel",
    "reels",
    "p",
    "tv",
    "stories",
    "explore",
    "accounts",
    "direct",
    "about",
    "legal",
    "developer",
    "directory",
}


def parse_instagram_username(value: str | None) -> str | None:
    """Extrai username de URL (@user ou https://instagram.com/user/)."""
    raw = (value or "").strip()
    if not raw:
        return None
    if raw.startswith("@"):
        raw = raw[1:]
    if "instagram.com" in raw.lower():
        match = _IG_PROFILE.search(raw.split("?")[0])
        if not match:
            # /user/reel/... → pega user
            parts = [p for p in urlparse(raw).path.split("/") if p]
            if parts and parts[0].lower() not in _RESERVED:
                raw = parts[0]
            else:
                return None
        else:
            raw = match.group(1)
    username = re.sub(r"[^A-Za-z0-9._]", "", raw)
    if not username or username.lower() in _RESERVED:
        return None
    return username


def _normalize_instagram_url(url: str, *, prefer: str = "auto") -> str | None:
    match = _IG_POST.search(url or "")
    if not match:
        return None
    code = match.group(1)
    kind = "reel"
    lower = (url or "").lower()
    if prefer == "post" or ("/p/" in lower and prefer != "reel"):
        kind = "p"
    elif prefer == "reel" or "/reel/" in lower or "/tv/" in lower:
        kind = "reel"
    elif "/p/" in lower:
        kind = "p"
    return f"https://www.instagram.com/{kind}/{code}/"


def _search_queries(theme: str) -> list[str]:
    base = re.sub(r"\s+", " ", (theme or "").strip())
    if not base:
        return []
    queries = [
        f"site:instagram.com/reel {base}",
        f"site:instagram.com/reel {base} reels",
        f"{base} instagram reel",
    ]
    tag = re.sub(r"[^A-Za-z0-9À-ÿ]+", "", base)
    if len(tag) >= 3:
        queries.append(f"site:instagram.com/reel #{tag}")
    deduped: list[str] = []
    seen: set[str] = set()
    for q in queries:
        key = q.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(q)
    return deduped


def _ddgs_text(query: str, limit: int) -> list[dict]:
    try:
        from ddgs import DDGS
    except ImportError:
        logger.warning("Pacote 'ddgs' ausente — instale com: pip install ddgs")
        return []
    try:
        with DDGS() as ddgs:
            return list(ddgs.text(query, max_results=max(limit * 2, limit + 5)))
    except Exception as exc:
        logger.warning("DDGS text falhou (%s): %s", query, exc)
        return []


def _ddgs_urls(query: str, limit: int, *, prefer: str = "auto") -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in _ddgs_text(query, limit):
        href = str(row.get("href") or row.get("link") or "")
        # Limpa lixo do final (ex.: "?hl=pt-br~")
        href = href.split("~")[0].rstrip(").,;")
        url = _normalize_instagram_url(href, prefer=prefer)
        if not url or url in seen:
            continue
        seen.add(url)
        items.append(
            {
                "url": url,
                "title": str(row.get("title") or "")[:500],
                "description": str(row.get("body") or row.get("snippet") or "")[:500],
                "author": "",
                "kind": "reel" if "/reel/" in url else "post",
            }
        )
        if len(items) >= limit:
            break
    return items


def _hashtag_fallback(theme: str, limit: int) -> list[dict[str, str]]:
    import yt_dlp

    from app.modules.discovery.base import base_ytdlp_opts

    tag = re.sub(r"[^A-Za-z0-9_]+", "", (theme or "").replace(" ", ""))
    if len(tag) < 2:
        return []
    search_url = f"https://www.instagram.com/explore/tags/{tag}/"
    opts = {
        **base_ytdlp_opts(),
        "extract_flat": True,
        "playlistend": max(1, limit),
        "ignoreerrors": True,
    }
    items: list[dict[str, str]] = []
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(search_url, download=False)
    except Exception as exc:
        logger.info("Instagram hashtag fallback falhou (%s): %s", tag, exc)
        return []

    for entry in (info or {}).get("entries") or []:
        if not entry:
            continue
        raw = entry.get("url") or entry.get("webpage_url") or ""
        if not raw and entry.get("id"):
            raw = f"https://www.instagram.com/reel/{entry['id']}/"
        url = _normalize_instagram_url(str(raw))
        if not url:
            continue
        items.append(
            {
                "url": url,
                "title": str(entry.get("title") or "")[:500],
                "description": str(entry.get("description") or "")[:500],
                "author": str(entry.get("uploader") or entry.get("channel") or "")[:255],
                "kind": "reel",
            }
        )
        if len(items) >= limit:
            break
    return items


def discover_instagram_items(theme: str, limit: int) -> list[dict[str, str]]:
    """Descobre Reels do Instagram por tema (aba Pesquisar / busca livre)."""
    n = max(1, limit)
    items: list[dict[str, str]] = []
    seen: set[str] = set()

    for query in _search_queries(theme)[:3]:
        if len(items) >= n:
            break
        for item in _ddgs_urls(query, max(4, n - len(items)), prefer="reel"):
            if item["url"] in seen:
                continue
            seen.add(item["url"])
            items.append(item)
            if len(items) >= n:
                break

    if len(items) < n:
        for item in _hashtag_fallback(theme, n - len(items)):
            if item["url"] in seen:
                continue
            seen.add(item["url"])
            items.append(item)
            if len(items) >= n:
                break

    if not items:
        logger.warning("Instagram sem resultados para '%s'", theme)
    else:
        logger.info("Instagram: %s itens para '%s'", len(items), theme)
    return items[:n]


def discover_instagram_profile_items(
    profile: str,
    *,
    download_reels: bool = True,
    download_posts: bool = True,
    limit: int = 50,
) -> list[dict[str, str]]:
    """Lista Reels e/ou posts públicos de um perfil (via busca indexada)."""
    username = parse_instagram_username(profile)
    if not username:
        logger.warning("Perfil Instagram inválido: %s", profile)
        return []

    n = max(1, min(int(limit or 50), 500))
    items: list[dict[str, str]] = []
    seen: set[str] = set()

    queries: list[tuple[str, str]] = []
    if download_reels:
        queries.extend(
            [
                (f"site:instagram.com/{username}/reel", "reel"),
                (f"site:instagram.com/reel {username}", "reel"),
            ]
        )
    if download_posts:
        queries.extend(
            [
                (f"site:instagram.com/{username}/p", "post"),
                (f"site:instagram.com/{username}/p/", "post"),
            ]
        )

    per = max(6, (n + max(1, len(queries)) - 1) // max(1, len(queries)))
    for query, prefer in queries:
        if len(items) >= n:
            break
        for item in _ddgs_urls(query, per, prefer=prefer):
            # Garante que o link é do usuário (quando a URL traz /user/reel/)
            href_check = item["url"]
            if f"/{username}/" in (query) and username.lower() not in item.get("title", "").lower():
                # Ainda aceita short links /reel/CODE sem username no path
                pass
            if item["url"] in seen:
                continue
            # Filtra resultados de outros perfis quando o title/url deixam claro
            title_l = (item.get("title") or "").lower()
            if username.lower() not in title_l and f"/{username.lower()}/" not in href_check.lower():
                # URLs canônicas /reel/CODE não têm username — mantém
                if f"/{username.lower()}/" not in query.lower() and "/reel/" not in item["url"]:
                    continue
            seen.add(item["url"])
            item["author"] = username
            items.append(item)
            if len(items) >= n:
                break

    logger.info(
        "Instagram perfil @%s: %s itens (reels=%s posts=%s)",
        username,
        len(items),
        download_reels,
        download_posts,
    )
    return items[:n]


def download_instagram_avatar(profile: str, dest_dir: Path) -> Path | None:
    """Baixa a foto de perfil (melhor esforço sem login)."""
    username = parse_instagram_username(profile)
    if not username:
        return None
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / f"{username}_avatar.jpg"

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ),
        "Referer": f"https://www.instagram.com/{username}/",
    }

    # 1) Tenta URL pública comum de CDN via busca de imagens
    candidates: list[str] = []
    try:
        from ddgs import DDGS

        with DDGS() as ddgs:
            rows = list(
                ddgs.images(
                    f"{username} instagram profile picture",
                    max_results=10,
                )
            )
        for row in rows:
            img = str(row.get("image") or row.get("url") or "")
            if not img:
                continue
            lower = img.lower()
            if any(x in lower for x in ("cdninstagram", "fbcdn", "instagram")):
                candidates.append(img)
            elif "profile" in lower and username.lower() in lower:
                candidates.append(img)
    except Exception as exc:
        logger.debug("DDGS avatar falhou: %s", exc)

    # 2) Fallback: primeiro reel do perfil → não é avatar, mas salva capa se nada vier
    if not candidates:
        reels = discover_instagram_profile_items(
            username, download_reels=True, download_posts=False, limit=1
        )
        if reels:
            try:
                import yt_dlp

                from app.modules.discovery.base import base_ytdlp_opts

                with yt_dlp.YoutubeDL({**base_ytdlp_opts(), "skip_download": True}) as ydl:
                    info = ydl.extract_info(reels[0]["url"], download=False)
                if info and info.get("thumbnail"):
                    # Não é avatar; marca nome diferente
                    target = dest_dir / f"{username}_cover.jpg"
                    candidates.append(str(info["thumbnail"]))
            except Exception as exc:
                logger.debug("Fallback cover avatar falhou: %s", exc)

    for url in candidates[:5]:
        try:
            with httpx.Client(headers=headers, follow_redirects=True, timeout=30) as client:
                response = client.get(unquote(url.replace("\\u0026", "&")))
            if response.status_code >= 400 or len(response.content) < 1000:
                continue
            ctype = (response.headers.get("content-type") or "").lower()
            if "image" not in ctype and not url.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                continue
            suffix = ".jpg"
            if "png" in ctype or url.lower().endswith(".png"):
                suffix = ".png"
            elif "webp" in ctype or url.lower().endswith(".webp"):
                suffix = ".webp"
            out = target.with_suffix(suffix)
            out.write_bytes(response.content)
            logger.info("Avatar Instagram salvo: %s", out)
            return out
        except Exception as exc:
            logger.debug("Falha ao baixar avatar candidato: %s", exc)

    logger.warning(
        "Não foi possível baixar a foto de perfil de @%s (Instagram exige login para avatar oficial)",
        username,
    )
    return None


def discover_instagram_urls(theme: str, limit: int) -> list[str]:
    return [item["url"] for item in discover_instagram_items(theme, limit)]


def is_instagram_url(url: str | None) -> bool:
    if not url:
        return False
    try:
        host = urlparse(url).netloc.lower()
    except Exception:
        return False
    return "instagram.com" in host
