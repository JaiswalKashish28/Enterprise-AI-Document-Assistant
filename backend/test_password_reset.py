from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.databases.database import Base, get_db
import app.models  # noqa: F401
from app.main import app
from app.models.password_reset_token import PasswordResetToken
from app.models.user import User
from app.services.password_reset_service import hash_reset_token
from app.services.password_service import hash_password, verify_password


@pytest.fixture
def reset_database():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    session = session_factory()
    user = User(email="reset@example.com", hashed_password=hash_password("OldPassword1!"), is_active=True)
    session.add(user)
    session.commit()
    session.close()

    yield session_factory

    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def client():
    return TestClient(app)


def issue_reset_token(client, monkeypatch):
    sent = {}

    def capture_email(recipient, reset_link):
        sent["recipient"] = recipient
        sent["link"] = reset_link

    monkeypatch.setattr(
        "app.services.password_reset_service.settings.frontend_url",
        "https://app.example.test/",
    )
    monkeypatch.setattr("app.api.auth_routes.send_password_reset_email", capture_email)
    response = client.post("/api/auth/forgot-password", json={"email": "reset@example.com"})
    assert response.status_code == 200
    return sent


def token_from_link(link):
    return parse_qs(urlparse(link).query)["token"][0]


def test_forgot_password_is_generic_for_existing_and_unknown_email(client, reset_database, monkeypatch):
    sent = issue_reset_token(client, monkeypatch)
    existing = client.post("/api/auth/forgot-password", json={"email": "reset@example.com"})
    unknown = client.post("/api/auth/forgot-password", json={"email": "missing@example.com"})

    assert existing.status_code == unknown.status_code == 200
    assert existing.json() == unknown.json()
    assert sent["recipient"] == "reset@example.com"
    assert sent["link"].startswith("https://app.example.test/reset-password?token=")
    assert token_from_link(sent["link"])


def test_only_reset_token_hash_is_stored(client, reset_database, monkeypatch):
    sent = issue_reset_token(client, monkeypatch)
    raw_token = token_from_link(sent["link"])

    session = reset_database()
    try:
        reset_record = session.scalar(select(PasswordResetToken))
        assert reset_record is not None
        assert reset_record.token_hash == hash_reset_token(raw_token)
        assert reset_record.token_hash != raw_token
        assert len(reset_record.token_hash) == 64
        expires_at = reset_record.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        assert expires_at <= datetime.now(timezone.utc) + timedelta(minutes=16)
        assert expires_at >= datetime.now(timezone.utc) + timedelta(minutes=14)
    finally:
        session.close()


def test_failed_retry_keeps_previous_reset_token_usable(client, reset_database, monkeypatch, caplog):
    sent = issue_reset_token(client, monkeypatch)
    previous_token = token_from_link(sent["link"])

    def fail_email_delivery(recipient, reset_link):
        raise RuntimeError("Brevo email API returned HTTP 503")

    monkeypatch.setattr("app.api.auth_routes.send_password_reset_email", fail_email_delivery)
    response = client.post("/api/auth/forgot-password", json={"email": "reset@example.com"})

    assert response.status_code == 200
    assert response.json() == {
        "message": "If an account exists for that email, password reset instructions will be sent."
    }
    assert "Password reset email delivery failed (RuntimeError)" in caplog.text
    assert previous_token not in caplog.text

    reset_response = client.post(
        "/api/auth/reset-password",
        json={"token": previous_token, "new_password": "NewSecurePassword2!"},
    )
    assert reset_response.status_code == 200

    reused = client.post(
        "/api/auth/reset-password",
        json={"token": previous_token, "new_password": "AnotherSecurePassword3!"},
    )
    assert reused.status_code == 400


def test_successful_retry_invalidates_previous_token(client, reset_database, monkeypatch):
    sent = issue_reset_token(client, monkeypatch)
    previous_token = token_from_link(sent["link"])
    replacement = {}

    def capture_email(recipient, reset_link):
        replacement["link"] = reset_link

    monkeypatch.setattr("app.api.auth_routes.send_password_reset_email", capture_email)
    response = client.post("/api/auth/forgot-password", json={"email": "reset@example.com"})

    assert response.status_code == 200
    replacement_token = token_from_link(replacement["link"])
    assert client.post(
        "/api/auth/reset-password",
        json={"token": previous_token, "new_password": "NewSecurePassword2!"},
    ).status_code == 400
    assert client.post(
        "/api/auth/reset-password",
        json={"token": replacement_token, "new_password": "NewSecurePassword2!"},
    ).status_code == 200


def test_valid_token_resets_password_and_is_single_use(client, reset_database, monkeypatch):
    sent = issue_reset_token(client, monkeypatch)
    raw_token = token_from_link(sent["link"])
    response = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "NewSecurePassword2!"},
    )

    assert response.status_code == 200
    assert response.json() == {"message": "Password reset successfully."}

    session = reset_database()
    try:
        user = session.scalar(select(User).where(User.email == "reset@example.com"))
        reset_record = session.scalar(select(PasswordResetToken))
        assert verify_password("NewSecurePassword2!", user.hashed_password)
        assert reset_record.used_at is not None
    finally:
        session.close()

    reused = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "AnotherSecurePassword3!"},
    )
    assert reused.status_code == 400


def test_invalid_token_is_rejected(client, reset_database):
    response = client.post(
        "/api/auth/reset-password",
        json={"token": "x" * 43, "new_password": "NewSecurePassword2!"},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid or expired reset token."}


def test_expired_token_is_rejected(client, reset_database, monkeypatch):
    sent = issue_reset_token(client, monkeypatch)
    raw_token = token_from_link(sent["link"])
    session = reset_database()
    try:
        reset_record = session.scalar(select(PasswordResetToken))
        reset_record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        session.commit()
    finally:
        session.close()

    response = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "NewSecurePassword2!"},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid or expired reset token."}


def test_reset_rejects_weak_password(client, reset_database, monkeypatch):
    sent = issue_reset_token(client, monkeypatch)
    response = client.post(
        "/api/auth/reset-password",
        json={"token": token_from_link(sent["link"]), "new_password": "weak"},
    )

    assert response.status_code == 422
