from __future__ import annotations

"""Controle de cancelamento de coletas em andamento."""

_cancelled_ids: set[int] = set()


def request_cancel(collection_id: int) -> None:
    _cancelled_ids.add(int(collection_id))


def clear_cancel(collection_id: int) -> None:
    _cancelled_ids.discard(int(collection_id))


def is_cancel_requested(collection_id: int) -> bool:
    return int(collection_id) in _cancelled_ids
