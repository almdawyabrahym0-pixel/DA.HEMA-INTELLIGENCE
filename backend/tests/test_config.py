"""Configuration is validated, not trusted."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_defaults_are_zero_budget_local_values():
    settings = Settings(_env_file=None)
    assert settings.environment == "local"
    assert settings.database_url.startswith("sqlite://")
    assert settings.log_level == "INFO"
    assert settings.api_v1_prefix == "/api/v1"


def test_environment_variable_overrides(monkeypatch):
    monkeypatch.setenv("DAHEMA_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("DAHEMA_ENVIRONMENT", "staging")
    settings = Settings(_env_file=None)
    assert settings.log_level == "DEBUG"
    assert settings.environment == "staging"


def test_invalid_log_level_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, log_level="LOUD")


def test_unsupported_database_url_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="mysql://localhost/db")


def test_prefix_is_normalised():
    settings = Settings(_env_file=None, api_v1_prefix="/api/v1/")
    assert settings.api_v1_prefix == "/api/v1"


def test_prefix_must_start_with_a_slash():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_v1_prefix="api")
