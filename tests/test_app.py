"""Tests for application wiring: health check, configuration, scheduler gating."""

import pytest

from app import create_app
from config import Config


def test_healthz_reports_ok(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "database": "ok"}


def test_healthz_route_is_registered(app):
    rules = {rule.rule for rule in app.url_map.iter_rules()}
    assert "/healthz" in rules


def test_background_scheduler_disabled_under_testing(app):
    assert app.config["TESTING"] is True
    assert app.config["ENABLE_SCHEDULER"] is False


def test_production_requires_secret_key(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    import importlib

    import config as config_module

    with pytest.raises(RuntimeError, match="SECRET_KEY must be set"):
        importlib.reload(config_module)
    # Restore a valid module state for the rest of the test session.
    monkeypatch.undo()
    importlib.reload(config_module)


def test_development_generates_secret_key_when_missing(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    import importlib

    import config as config_module

    reloaded = importlib.reload(config_module)
    assert len(reloaded.Config.SECRET_KEY) >= 32
    monkeypatch.undo()
    importlib.reload(config_module)


def test_config_reads_boolean_env(monkeypatch):
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "false")
    import importlib

    import config as config_module

    reloaded = importlib.reload(config_module)
    assert reloaded.Config.SESSION_COOKIE_SECURE is False
    monkeypatch.undo()
    importlib.reload(config_module)


def test_create_app_is_reusable():
    first = create_app(Config)
    second = create_app(Config)
    assert first is not second
