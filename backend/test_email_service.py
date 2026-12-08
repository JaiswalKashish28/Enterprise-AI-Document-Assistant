import httpx
import pytest
import truststore

from app.services import email_service
from app.services.password_reset_service import build_reset_link


def test_send_password_reset_email_calls_brevo(monkeypatch):
    captured = {}

    def mock_post(url, *, headers, json, timeout, verify):
        captured.update(url=url, headers=headers, payload=json, timeout=timeout, verify=verify)
        return httpx.Response(201, json={"messageId": "mock-message-id"}, request=httpx.Request("POST", url))

    monkeypatch.setattr(email_service.httpx, "post", mock_post)
    monkeypatch.setattr(email_service.settings, "brevo_api_key", "test-api-key")
    monkeypatch.setattr(email_service.settings, "brevo_sender_email", "sender@example.com")
    monkeypatch.setattr(email_service.settings, "brevo_sender_name", "DocuMind Test")
    monkeypatch.setattr(email_service.settings, "brevo_request_timeout_seconds", 10.0)

    email_service.send_password_reset_email("recipient@example.com", "https://example.test/reset?token=opaque")

    assert captured["url"] == "https://api.brevo.com/v3/smtp/email"
    assert captured["headers"]["api-key"] == "test-api-key"
    assert captured["timeout"] == 10.0
    assert isinstance(captured["verify"], truststore.SSLContext)
    assert captured["payload"]["sender"] == {
        "name": "DocuMind Test",
        "email": "sender@example.com",
    }
    assert captured["payload"]["to"] == [{"email": "recipient@example.com"}]
    assert "https://example.test/reset?token=opaque" in captured["payload"]["textContent"]


def test_send_password_reset_email_includes_clickable_frontend_reset_url(monkeypatch):
    captured = {}

    def mock_post(url, *, headers, json, timeout, verify):
        captured["payload"] = json
        return httpx.Response(201, json={"messageId": "mock-message-id"}, request=httpx.Request("POST", url))

    monkeypatch.setattr(email_service.httpx, "post", mock_post)
    monkeypatch.setattr(email_service.settings, "brevo_api_key", "test-api-key")
    monkeypatch.setattr(email_service.settings, "brevo_sender_email", "sender@example.com")
    monkeypatch.setattr(email_service.settings, "frontend_url", "https://app.example.test/")

    reset_link = build_reset_link("test-token")
    email_service.send_password_reset_email("recipient@example.com", reset_link)

    expected_link = "https://app.example.test/reset-password?token=test-token"
    assert reset_link == expected_link
    assert f'href="{expected_link}"' in captured["payload"]["htmlContent"]
    assert expected_link in captured["payload"]["textContent"]


def test_send_password_reset_email_sanitizes_brevo_http_errors(monkeypatch):
    def mock_post(url, **kwargs):
        return httpx.Response(401, json={"message": "Unauthorized"}, request=httpx.Request("POST", url))

    monkeypatch.setattr(email_service.httpx, "post", mock_post)
    monkeypatch.setattr(email_service.settings, "brevo_api_key", "never-log-this-key")
    monkeypatch.setattr(email_service.settings, "brevo_sender_email", "sender@example.com")

    with pytest.raises(RuntimeError, match="Brevo email API returned HTTP 401") as exc_info:
        email_service.send_password_reset_email("recipient@example.com", "https://example.test/reset")

    assert "never-log-this-key" not in str(exc_info.value)


def test_send_password_reset_email_sanitizes_timeouts(monkeypatch):
    def mock_post(url, **kwargs):
        request = httpx.Request("POST", url)
        raise httpx.ConnectTimeout("request timed out", request=request)

    monkeypatch.setattr(email_service.httpx, "post", mock_post)
    monkeypatch.setattr(email_service.settings, "brevo_api_key", "test-api-key")
    monkeypatch.setattr(email_service.settings, "brevo_sender_email", "sender@example.com")

    with pytest.raises(RuntimeError, match="Brevo email request timed out"):
        email_service.send_password_reset_email("recipient@example.com", "https://example.test/reset")


def test_send_password_reset_email_requires_configuration(monkeypatch):
    def unexpected_post(*args, **kwargs):
        pytest.fail("HTTP request should not be made without Brevo configuration")

    monkeypatch.setattr(email_service.httpx, "post", unexpected_post)
    monkeypatch.setattr(email_service.settings, "brevo_api_key", "")
    monkeypatch.setattr(email_service.settings, "brevo_sender_email", "sender@example.com")

    with pytest.raises(RuntimeError, match="Brevo email delivery is not configured"):
        email_service.send_password_reset_email("recipient@example.com", "https://example.test/reset")
