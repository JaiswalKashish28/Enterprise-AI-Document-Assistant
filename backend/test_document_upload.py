from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import app.api.document_routes as document_routes
from app.api.dependencies import get_current_user
from app.databases.database import get_db
from app.main import app
from app.services.document_loader import DocumentOCRError


SAMPLE_DOCUMENTS = Path(__file__).parent / "sample_documents"


class FakeDatabase:
    def __init__(self):
        self.added = []
        self.commits = 0
        self.rollbacks = 0
        self.fail_commit = False
        self.commit_attempts = 0
        self.document = None
        self.status_history = []

    def scalar(self, _statement):
        return self.document

    def add(self, record):
        self.added.append(record)
        self.document = record

    def flush(self):
        pass

    def commit(self):
        self.commit_attempts += 1
        if self.fail_commit and self.commit_attempts == 3:
            raise RuntimeError("simulated database commit failure")
        self.commits += 1
        if self.document is not None:
            if self.document.id is None:
                self.document.id = 1
            if self.document.created_at is None:
                self.document.created_at = datetime.now(timezone.utc)
            self.status_history.append(self.document.status)

    def rollback(self):
        self.rollbacks += 1


class FakeEmbeddingService:
    def generate_embeddings(self, texts):
        return [[float(index), 1.0] for index, _ in enumerate(texts)]


class FakeVectorStore:
    def __init__(self):
        self.calls = []
        self.restores = []
        self.fail_restore = False
        self.fail_replace = False

    def replace_document(self, chunks, embeddings, owner_id):
        self.calls.append((chunks, embeddings, owner_id))
        if self.fail_replace:
            raise RuntimeError("simulated internal replacement failure")
        return {"previous": "snapshot"}

    def restore_document(self, document_name, owner_id, snapshot):
        self.restores.append((document_name, owner_id, snapshot))
        if self.fail_restore:
            raise RuntimeError("simulated ChromaDB restoration failure")


@pytest.fixture
def upload_api(monkeypatch):
    database = FakeDatabase()
    vector_store = FakeVectorStore()
    previous_overrides = app.dependency_overrides.copy()

    def override_get_db():
        yield database

    monkeypatch.setattr(document_routes, "embedding_service", FakeEmbeddingService())
    monkeypatch.setattr(document_routes, "vector_store", vector_store)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=731)
    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            yield client, vector_store, database
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


@pytest.mark.parametrize("filename,media_type", [
    ("company_policy.pdf", "application/pdf"),
    (
        "company_policy.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    ("company_policy.txt", "text/plain"),
])
def test_upload_accepts_valid_supported_documents(upload_api, filename, media_type):
    client, vector_store, database = upload_api
    content = (SAMPLE_DOCUMENTS / filename).read_bytes()

    response = client.post(
        "/api/documents/upload",
        files={"file": (filename, content, media_type)},
    )

    assert response.status_code == 200
    assert response.json()["document_name"] == filename
    assert response.json()["total_chunks"] > 0
    assert vector_store.calls[0][2] == 731
    stored_chunks = vector_store.calls[0][0]
    assert all(chunk["document_id"] == database.document.id for chunk in stored_chunks)
    assert all(chunk["user_id"] == 731 for chunk in stored_chunks)
    assert all(chunk["filename"] == filename for chunk in stored_chunks)
    assert all(chunk["chunk_index"] == chunk["chunk_id"] for chunk in stored_chunks)
    assert all(chunk["created_at"] == database.document.created_at.isoformat() for chunk in stored_chunks)
    assert database.commits == 3
    assert database.document.status == "completed"
    assert database.status_history == ["pending", "processing", "completed"]

    status_response = client.get(f"/api/documents/{filename}/status")
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "completed"


def test_upload_rejects_files_over_configured_limit(upload_api, monkeypatch):
    client, vector_store, _database = upload_api
    monkeypatch.setattr(document_routes.settings, "document_max_upload_size_bytes", 8)

    response = client.post(
        "/api/documents/upload",
        files={"file": ("large.txt", b"123456789", "text/plain")},
    )

    assert response.status_code == 413
    assert "maximum upload size" in response.json()["detail"]
    assert vector_store.calls == []


def test_streaming_writer_enforces_limit_when_file_size_is_unknown(tmp_path):
    class UnknownSizeUpload:
        size = None

        def __init__(self, content):
            self.file = BytesIO(content)

    destination = tmp_path / "oversized.txt"
    with pytest.raises(HTTPException) as error:
        document_routes._write_upload_to_disk(
            UnknownSizeUpload(b"123456789"),
            destination,
            max_bytes=8,
        )

    assert error.value.status_code == 413
    assert destination.stat().st_size == 0


@pytest.mark.parametrize("filename,content", [
    ("mismatch.pdf", b"plain text, not a PDF"),
    ("mismatch.docx", b"plain text, not a DOCX"),
    ("mismatch.txt", b"PK\x03\x04\x00\x01"),
    ("unsupported.exe", b"anything"),
])
def test_upload_rejects_wrong_or_unsupported_file_types(upload_api, filename, content):
    client, vector_store, _database = upload_api

    response = client.post(
        "/api/documents/upload",
        files={"file": (filename, content, "application/octet-stream")},
    )

    assert response.status_code == 415
    assert vector_store.calls == []


def test_upload_rejects_empty_file(upload_api):
    client, vector_store, _database = upload_api

    response = client.post(
        "/api/documents/upload",
        files={"file": ("empty.txt", b"", "text/plain")},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Uploaded file is empty."
    assert vector_store.calls == []


@pytest.mark.parametrize("filename,content", [
    ("malformed.pdf", b"%PDF-1.7\nnot a valid PDF"),
    ("malformed.docx", b"PK\x03\x04not a valid ZIP archive"),
    ("malformed.txt", b"\xff\xfe"),
])
def test_upload_rejects_malformed_files(upload_api, filename, content):
    client, vector_store, _database = upload_api

    response = client.post(
        "/api/documents/upload",
        files={"file": (filename, content, "application/octet-stream")},
    )

    assert response.status_code == 400
    assert response.json()["detail"]
    assert vector_store.calls == []


def test_upload_rejects_docx_archive_without_ooxml_parts(upload_api):
    client, vector_store, _database = upload_api
    contents = BytesIO()
    with ZipFile(contents, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("not-a-docx.txt", "not a Word document")

    response = client.post(
        "/api/documents/upload",
        files={"file": ("malformed.docx", contents.getvalue(), "application/octet-stream")},
    )

    assert response.status_code == 415
    assert vector_store.calls == []


def test_database_failure_restores_previous_vector_snapshot(upload_api):
    client, vector_store, database = upload_api
    database.fail_commit = True
    filename = "company_policy.txt"
    content = (SAMPLE_DOCUMENTS / filename).read_bytes()

    response = client.post(
        "/api/documents/upload",
        files={"file": (filename, content, "text/plain")},
    )

    assert response.status_code == 500
    assert "previous data was restored" in response.json()["detail"]
    assert database.rollbacks == 2
    assert vector_store.restores == [(filename, 731, {"previous": "snapshot"})]
    assert database.document.status == "failed"


def test_database_failure_reports_incomplete_vector_rollback(upload_api):
    client, vector_store, database = upload_api
    database.fail_commit = True
    vector_store.fail_restore = True
    filename = "company_policy.txt"
    content = (SAMPLE_DOCUMENTS / filename).read_bytes()

    response = client.post(
        "/api/documents/upload",
        files={"file": (filename, content, "text/plain")},
    )

    assert response.status_code == 500
    assert "rollback was incomplete" in response.json()["detail"]
    assert "consistency may be uncertain" in response.json()["detail"]


def test_processing_failure_persists_safe_failed_status(upload_api):
    client, vector_store, database = upload_api
    vector_store.fail_replace = True
    filename = "company_policy.txt"
    content = (SAMPLE_DOCUMENTS / filename).read_bytes()

    response = client.post(
        "/api/documents/upload",
        files={"file": (filename, content, "text/plain")},
    )

    assert response.status_code == 500
    assert database.document.status == "failed"
    assert database.document.error_message == "Replacement failed. The previous version was restored."
    assert "simulated internal" not in database.document.error_message
    status_response = client.get(f"/api/documents/{filename}/status")
    assert status_response.json()["status"] == "failed"
    assert status_response.json()["error_message"] == database.document.error_message


def test_azure_vision_failure_persists_safe_failed_status(upload_api, monkeypatch):
    client, _vector_store, database = upload_api

    def fail_vision(_file_path):
        raise DocumentOCRError("sensitive Azure response details")

    monkeypatch.setattr(document_routes, "load_document", fail_vision)
    content = (SAMPLE_DOCUMENTS / "company_policy.txt").read_bytes()

    response = client.post(
        "/api/documents/upload",
        files={"file": ("scanned.txt", content, "text/plain")},
    )

    assert response.status_code == 500
    assert "Azure OpenAI vision text extraction failed" in response.json()["detail"]
    assert database.document.status == "failed"
    assert "sensitive Azure response" not in database.document.error_message


def test_processing_status_is_available_while_upload_is_running(upload_api, monkeypatch):
    client, _vector_store, _database = upload_api
    processing_started = Event()
    continue_processing = Event()

    class BlockingEmbeddingService:
        def generate_embeddings(self, texts):
            processing_started.set()
            if not continue_processing.wait(timeout=5):
                raise RuntimeError("test processing wait timed out")
            return [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(document_routes, "embedding_service", BlockingEmbeddingService())
    filename = "company_policy.txt"
    content = (SAMPLE_DOCUMENTS / filename).read_bytes()

    with ThreadPoolExecutor(max_workers=1) as executor:
        upload_future = executor.submit(
            client.post,
            "/api/documents/upload",
            files={"file": (filename, content, "text/plain")},
        )
        try:
            assert processing_started.wait(timeout=5)
            status_response = client.get(f"/api/documents/{filename}/status")
        finally:
            continue_processing.set()

        assert status_response.status_code == 200
        assert status_response.json()["status"] == "processing"
        assert upload_future.result(timeout=10).status_code == 200
