import pytest
from fastapi import HTTPException

from app.core import auth


def test_api_key_is_optional_when_not_configured(monkeypatch):
    monkeypatch.setattr(auth.settings, "contentos_api_key", "")
    monkeypatch.setattr(auth.settings, "require_api_key", False)

    assert auth.require_api_key(None) is None


def test_api_key_required_but_missing_from_server_configuration(monkeypatch):
    monkeypatch.setattr(auth.settings, "contentos_api_key", "")
    monkeypatch.setattr(auth.settings, "require_api_key", True)

    with pytest.raises(HTTPException) as error:
        auth.require_api_key(None)

    assert error.value.status_code == 503


def test_api_key_rejects_wrong_key(monkeypatch):
    monkeypatch.setattr(auth.settings, "contentos_api_key", "correct-key")

    with pytest.raises(HTTPException) as error:
        auth.require_api_key("wrong-key")

    assert error.value.status_code == 401


def test_api_key_accepts_correct_key(monkeypatch):
    monkeypatch.setattr(auth.settings, "contentos_api_key", "correct-key")

    assert auth.require_api_key("correct-key") is None
