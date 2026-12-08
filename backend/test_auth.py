from datetime import timedelta

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.databases.database import Base, get_db
import app.models  # noqa: F401
from app.main import app
from app.models.user import User
from app.services.password_service import hash_password, verify_password
from app.services.jwt_service import create_access_token, decode_access_token


@pytest.fixture
def auth_database():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield session_factory
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def client():
    return TestClient(app)


def test_password_hash_and_verification():
    password = "StrongPassword1!"
    hashed = hash_password(password)

    assert hashed != password
    assert hashed.startswith("$argon2")
    assert verify_password(password, hashed) is True
    assert verify_password("WrongPassword1!", hashed) is False
    assert verify_password(password, "not-a-valid-argon2-hash") is False


def test_register_user_api(client, auth_database):
    response = client.post(
        "/api/auth/register",
        json={"email": "  User@Example.COM  ", "password": "StrongPassword1!"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["message"] == "User registered successfully."
    assert body["user"]["email"] == "user@example.com"
    assert body["user"]["is_active"] is True
    assert "id" in body["user"]
    assert "created_at" in body["user"]
    assert "hashed_password" not in body["user"]

    session = auth_database()
    try:
        user = session.query(User).filter_by(email="user@example.com").one()
        assert verify_password("StrongPassword1!", user.hashed_password) is True
    finally:
        session.close()


def test_duplicate_registration_api(client, auth_database):
    payload = {"email": "duplicate@example.com", "password": "StrongPassword1!"}

    first = client.post("/api/auth/register", json=payload)
    second = client.post("/api/auth/register", json=payload)

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json() == {"detail": "An account with this email already exists."}


@pytest.mark.parametrize("password", [
    "short1!A",
    "lowercaseonly1!",
    "UPPERCASEONLY1!",
    "NoSpecialCharacter1",
    "NoNumber!Password",
])
def test_password_strength_validation(client, auth_database, password):
    response = client.post(
        "/api/auth/register",
        json={"email": "validation@example.com", "password": password},
    )

    assert response.status_code == 422


def test_invalid_email_validation(client, auth_database):
    response = client.post(
        "/api/auth/register",
        json={"email": "not-an-email", "password": "StrongPassword1!"},
    )

    assert response.status_code == 422


def test_successful_login_api(client, auth_database):
    register = client.post(
        "/api/auth/register",
        json={"email": "login@example.com", "password": "StrongPassword1!"},
    )
    assert register.status_code == 201

    response = client.post(
        "/api/auth/login",
        json={"email": "LOGIN@EXAMPLE.COM", "password": "StrongPassword1!"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str)

    payload = decode_access_token(body["access_token"])
    assert payload["type"] == "access"
    assert payload["sub"].isdigit()


def test_invalid_login_password_api(client, auth_database):
    client.post(
        "/api/auth/register",
        json={"email": "invalid-password@example.com", "password": "StrongPassword1!"},
    )

    response = client.post(
        "/api/auth/login",
        json={"email": "invalid-password@example.com", "password": "WrongPassword1!"},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid email or password."}


def test_missing_token_is_unauthorized(client, auth_database):
    response = client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required."


def test_valid_bearer_token_access(client, auth_database):
    register = client.post(
        "/api/auth/register",
        json={"email": "token@example.com", "password": "StrongPassword1!"},
    )
    user_id = register.json()["user"]["id"]
    token = create_access_token(user_id)

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    assert response.json()["email"] == "token@example.com"


def test_expired_token_is_rejected(client, auth_database):
    register = client.post(
        "/api/auth/register",
        json={"email": "expired@example.com", "password": "StrongPassword1!"},
    )
    user_id = register.json()["user"]["id"]
    token = create_access_token(user_id, expires_delta=timedelta(seconds=-1))

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Access token has expired."


def test_malformed_token_is_rejected(client, auth_database):
    response = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid access token."


def test_inactive_user_is_forbidden(client, auth_database):
    register = client.post(
        "/api/auth/register",
        json={"email": "inactive@example.com", "password": "StrongPassword1!"},
    )
    user_id = register.json()["user"]["id"]

    session = auth_database()
    try:
        user = session.query(User).filter_by(id=user_id).one()
        user.is_active = False
        session.commit()
    finally:
        session.close()

    token = create_access_token(user_id)
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 403
    assert response.json()["detail"] == "User account is inactive."
