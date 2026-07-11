import pytest
from pydantic import ValidationError

from app.api.schemas import CollectionCreate, ContentOSBatchRequest, MediaRecommendRequest


def test_collection_defaults_are_safe_and_valid():
    payload = CollectionCreate(theme="natureza")

    assert payload.quantity == 50
    assert payload.languages == ["pt"]
    assert payload.media_filter == "all"


@pytest.mark.parametrize("quantity", [0, 501])
def test_collection_rejects_invalid_quantity(quantity):
    with pytest.raises(ValidationError):
        CollectionCreate(theme="natureza", quantity=quantity)


def test_collection_rejects_unknown_media_filter():
    with pytest.raises(ValidationError):
        CollectionCreate(theme="natureza", media_filter="audio")


def test_recommendation_requires_a_query():
    with pytest.raises(ValidationError):
        MediaRecommendRequest(query="")


def test_batch_requires_at_least_one_request():
    with pytest.raises(ValidationError):
        ContentOSBatchRequest(requests=[])
