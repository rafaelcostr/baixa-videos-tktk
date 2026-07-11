from app.modules.discovery import language_filter


def test_portuguese_only_rejects_explicit_english_metadata():
    assert language_filter.should_skip_for_language(
        info={"language": "en", "title": "The whole story explained"},
        languages=["pt"],
    ) is True


def test_portuguese_and_english_configuration_is_permissive():
    assert language_filter.should_skip_for_language(
        info={"language": "en", "title": "The whole story explained"},
        languages=["pt", "en"],
    ) is False


def test_empty_language_configuration_does_not_filter():
    assert language_filter.should_skip_for_language(
        info={"language": "en"},
        languages=[],
    ) is False
