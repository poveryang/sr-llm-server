from __future__ import annotations

from types import SimpleNamespace

import pytest

import app.config as config_module
import app.security as security_module


@pytest.fixture(autouse=True)
def disable_api_token_for_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = SimpleNamespace(api_token="")
    monkeypatch.setattr(config_module, "get_settings", lambda: settings)
    monkeypatch.setattr(security_module, "get_settings", lambda: settings)
