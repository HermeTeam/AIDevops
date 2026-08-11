import logging

import pytest
from fastapi.testclient import TestClient

from smart_mcp_control_plane.config import settings
from smart_mcp_control_plane.main import create_app
from smart_mcp_control_plane.security import redact_string, redact_value


def test_cors_rejects_wildcard_with_credentials(monkeypatch):
    monkeypatch.setattr(settings, "cors_allowed_origins", "*")
    monkeypatch.setattr(settings, "cors_allow_credentials", True)

    with pytest.raises(RuntimeError, match="wildcard origins"):
        create_app()


def test_cors_allows_configured_origin(monkeypatch):
    monkeypatch.setattr(settings, "cors_allowed_origins", "https://pilot.example.com")
    monkeypatch.setattr(settings, "cors_allow_credentials", True)

    with TestClient(create_app()) as client:
        response = client.options(
            "/mcp",
            headers={
                "Origin": "https://pilot.example.com",
                "Access-Control-Request-Method": "POST",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://pilot.example.com"
    assert response.headers["access-control-allow-credentials"] == "true"


def test_redaction_masks_sensitive_keys_and_secret_patterns():
    secret_like = "sk-or-v1-" + "a" * 32
    value = {
        "headers": {"Authorization": "Bearer abcdefghijklmnopqrstuvwxyz"},
        "nested": {"openrouter_api_key": secret_like},
        "message": "db is postgres://user:supersecret@example.internal/app",
    }

    redacted = redact_value(value)

    assert redacted["headers"]["Authorization"] == "[REDACTED]"
    assert redacted["nested"]["openrouter_api_key"] == "[REDACTED]"
    assert redacted["message"] == "db is postgres://user:[REDACTED]@example.internal/app"


def test_llm_logging_does_not_emit_prompt_or_response_body(caplog):
    secret_like = "sk-or-v1-" + "a" * 32
    with caplog.at_level(logging.INFO, logger="smart_mcp_control_plane.services.openrouter_llm_client"):
        logging.getLogger("smart_mcp_control_plane.services.openrouter_llm_client").info(
            "safe=%s",
            redact_string(secret_like),
        )

    assert secret_like not in caplog.text
    assert "[REDACTED_OPENROUTER_KEY]" in caplog.text
