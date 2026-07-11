from __future__ import annotations


def merge_csv_field(*parts: str | None) -> str | None:
    merged: list[str] = []
    for part in parts:
        if not part:
            continue
        for item in part.split(","):
            item = item.strip()
            if item and item not in merged:
                merged.append(item)
    return ",".join(merged) if merged else None
