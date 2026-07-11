from app.config import Settings


def test_release_environment_value_disables_debug():
    assert Settings(debug="release").debug is False


def test_development_environment_value_enables_debug():
    assert Settings(debug="development").debug is True
