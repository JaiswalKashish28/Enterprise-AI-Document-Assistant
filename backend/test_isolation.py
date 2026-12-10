import chromadb
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.databases.database import Base, get_db
import app.models  # noqa: F401
from app.main import app
from app.models.document import Document
from app.models.user import User
from app.services.jwt_service import create_access_token
from app.services.password_service import hash_password
from app.services.vector_store import VectorStore


@pytest.fixture
def isolation_database():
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

    session = session_factory()
    user_a = User(email="owner-a@example.com", hashed_password=hash_password("StrongPassword1!"))
    user_b = User(email="owner-b@example.com", hashed_password=hash_password("StrongPassword1!"))
    session.add_all([user_a, user_b])
    session.commit()
    session.refresh(user_a)
    session.refresh(user_b)

    yield session_factory, user_a, user_b

    app.dependency_overrides.clear()
    session.close()
    engine.dispose()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def ephemeral_vector_store(monkeypatch):
    monkeypatch.setattr(
        "app.services.vector_store.chromadb.PersistentClient",
        lambda path: chromadb.EphemeralClient(),
    )
    return VectorStore()


def test_chroma_cross_user_isolation(ephemeral_vector_store):
    chunks = [{
        "chunk_id": 1,
        "document_name": "secret.txt",
        "page_number": 1,
        "text": "Only owner A may read this secret.",
    }]

    assert ephemeral_vector_store.add_documents(chunks, [[1.0, 0.0]], owner_id=101) == 1

    assert ephemeral_vector_store.search([1.0, 0.0], top_k=3, owner_id=101)
    assert ephemeral_vector_store.search([1.0, 0.0], top_k=3, owner_id=202) == []
    assert ephemeral_vector_store.list_documents(owner_id=202) == []
    assert ephemeral_vector_store.get_document("secret.txt", owner_id=202) is None
    assert ephemeral_vector_store.delete_document("secret.txt", owner_id=202) == 0

    assert ephemeral_vector_store.get_document("secret.txt", owner_id=101) is not None
    assert ephemeral_vector_store.delete_document("secret.txt", owner_id=101) == 1


def test_unowned_legacy_chroma_chunks_are_hidden(ephemeral_vector_store):
    chunks = [{
        "chunk_id": 1,
        "document_name": "legacy.txt",
        "page_number": None,
        "text": "Legacy unowned content.",
    }]

    ephemeral_vector_store.collection.upsert(
        ids=["legacy.txt_1"],
        embeddings=[[1.0, 0.0]],
        documents=["Legacy unowned content."],
        metadatas=[{"document_name": "legacy.txt", "chunk_id": 1}],
    )

    assert ephemeral_vector_store.search([1.0, 0.0], top_k=3, owner_id=101) == []
    assert ephemeral_vector_store.list_documents(owner_id=101) == []
    assert ephemeral_vector_store.get_document("legacy.txt", owner_id=101) is None


def test_document_processing_status_requires_authentication(client, isolation_database):
    response = client.get("/api/documents/private.txt/status")

    assert response.status_code == 401


def test_document_processing_status_is_isolated_by_user(client, isolation_database):
    session_factory, user_a, user_b = isolation_database
    session = session_factory()
    session.add(Document(
        user_id=user_a.id,
        name="private.txt",
        total_chunks=2,
        status="processing",
    ))
    session.commit()

    headers_a = {
        "Authorization": f"Bearer {create_access_token(user_a.id)}"
    }
    headers_b = {
        "Authorization": f"Bearer {create_access_token(user_b.id)}"
    }
    response_a = client.get("/api/documents/private.txt/status", headers=headers_a)
    response_b = client.get("/api/documents/private.txt/status", headers=headers_b)
    session.close()

    assert response_a.status_code == 200
    assert response_a.json()["status"] == "processing"
    assert response_a.json()["total_chunks"] == 2
    assert response_b.status_code == 404
    assert response_b.json()["detail"] == "Document not found."


def test_conversation_cross_user_isolation(client, isolation_database):
    session_factory, user_a, user_b = isolation_database

    token_a = __import__("app.services.jwt_service", fromlist=["create_access_token"]).create_access_token(user_a.id)
    token_b = __import__("app.services.jwt_service", fromlist=["create_access_token"]).create_access_token(user_b.id)

    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    created = client.post("/api/conversations", json={"title": "Owner A conversation"}, headers=headers_a)
    assert created.status_code == 201
    conversation_id = created.json()["id"]

    assert client.get("/api/conversations", headers=headers_a).status_code == 200
    assert len(client.get("/api/conversations", headers=headers_a).json()) == 1
    assert client.get("/api/conversations", headers=headers_b).json() == []

    assert client.get(f"/api/conversations/{conversation_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/conversations/{conversation_id}", headers=headers_b).status_code == 404

    assert client.get(f"/api/conversations/{conversation_id}", headers=headers_a).status_code == 200
    assert client.delete(f"/api/conversations/{conversation_id}", headers=headers_a).status_code == 204
