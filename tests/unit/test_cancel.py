from app.workers.cancel import clear_cancel, is_cancel_requested, request_cancel


def test_collection_cancel_lifecycle():
    collection_id = 987654
    clear_cancel(collection_id)

    assert is_cancel_requested(collection_id) is False
    request_cancel(collection_id)
    assert is_cancel_requested(collection_id) is True
    clear_cancel(collection_id)
    assert is_cancel_requested(collection_id) is False
