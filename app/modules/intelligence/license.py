from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum

from app.modules.discovery.registry import get_adapter


class LicenseType(StrEnum):
    ROYALTY_FREE = "royalty_free"
    CREATIVE_COMMONS = "creative_commons"
    EDITORIAL = "editorial"
    COMMERCIAL = "commercial"
    UNKNOWN = "unknown"
    RESTRICTED = "restricted"


COMMERCIAL_SAFE_LICENSES = {
    LicenseType.ROYALTY_FREE,
    LicenseType.COMMERCIAL,
    LicenseType.CREATIVE_COMMONS,
}

SOURCE_LICENSE_DEFAULTS: dict[str, LicenseType] = {
    "pexels": LicenseType.ROYALTY_FREE,
    "pixabay": LicenseType.ROYALTY_FREE,
    "mixkit": LicenseType.ROYALTY_FREE,
    "coverr": LicenseType.ROYALTY_FREE,
    "unsplash": LicenseType.ROYALTY_FREE,
    "videvo": LicenseType.ROYALTY_FREE,
    "youtube_shorts": LicenseType.RESTRICTED,
    "tiktok": LicenseType.RESTRICTED,
    "bilibili": LicenseType.RESTRICTED,
    "instagram": LicenseType.RESTRICTED,
    "pinterest": LicenseType.UNKNOWN,
    "reddit": LicenseType.UNKNOWN,
}

LICENSE_KEYWORDS: dict[LicenseType, tuple[str, ...]] = {
    LicenseType.CREATIVE_COMMONS: (
        "creative commons",
        "cc0",
        "cc-by",
        "cc by",
        "attribution",
    ),
    LicenseType.EDITORIAL: ("editorial", "editorial use", "not for commercial"),
    LicenseType.COMMERCIAL: ("commercial use", "commercial license", "commercial"),
    LicenseType.ROYALTY_FREE: ("royalty free", "royalty-free", "free to use"),
    LicenseType.RESTRICTED: ("all rights reserved", "copyright", "restricted", "dmca"),
}


@dataclass
class LicenseResult:
    license_type: str
    details: str | None = None
    confidence: float = 0.5
    commercial_safe: bool = False


def _parse_metadata_blob(raw_metadata: str | None) -> dict:
    if not raw_metadata:
        return {}
    try:
        data = json.loads(raw_metadata)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _scan_text_for_license(text: str) -> LicenseType | None:
    lowered = text.lower()
    for license_type, keywords in LICENSE_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            return license_type
    return None


def detect_license(
    *,
    source: str,
    info: dict | None = None,
    raw_metadata: str | None = None,
) -> LicenseResult:
    info = info or {}
    metadata = _parse_metadata_blob(raw_metadata)

    # Campos comuns em APIs de stock
    license_fields = [
        info.get("license"),
        metadata.get("license"),
        metadata.get("usage"),
        metadata.get("license_type"),
    ]
    for field in metadata.get("tags") or []:
        if isinstance(field, str):
            license_fields.append(field)

    combined = " ".join(str(value) for value in license_fields if value)
    detected = _scan_text_for_license(combined) if combined else None

    adapter = get_adapter(source)
    default_type = SOURCE_LICENSE_DEFAULTS.get(source, LicenseType.UNKNOWN)
    if adapter and not detected:
        hint = adapter.meta.license_hint
        if hint == "royalty_free":
            default_type = LicenseType.ROYALTY_FREE
        elif hint == "restricted":
            default_type = LicenseType.RESTRICTED
        else:
            default_type = LicenseType.UNKNOWN

    license_type = detected or default_type
    confidence = 0.85 if detected else 0.6 if source in SOURCE_LICENSE_DEFAULTS else 0.4

    details_parts = []
    if info.get("license"):
        details_parts.append(f"info.license={info.get('license')}")
    if metadata.get("license"):
        details_parts.append(f"metadata.license={metadata.get('license')}")
    if adapter:
        details_parts.append(f"source_hint={adapter.meta.license_hint}")

    commercial_safe = license_type in COMMERCIAL_SAFE_LICENSES

    return LicenseResult(
        license_type=license_type.value if isinstance(license_type, LicenseType) else str(license_type),
        details="; ".join(details_parts) if details_parts else None,
        confidence=confidence,
        commercial_safe=commercial_safe,
    )


def is_commercial_safe(license_type: str | None) -> bool:
    if not license_type:
        return False
    try:
        return LicenseType(license_type) in COMMERCIAL_SAFE_LICENSES
    except ValueError:
        return license_type in {item.value for item in COMMERCIAL_SAFE_LICENSES}
