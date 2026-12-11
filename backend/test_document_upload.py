from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from threading import Event
from types import SimpleNamespace
import uuid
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
        self.documents = []
        self.status_history = []
        self.committed_state = None

    def scalar(self, statement):
        params = statement.compile().params
        requested_user = params.get("user_id_1")
        requested_name = params.get("name_1")
        for document in self.documents:
            if requested_user is not None and requested_user != document.user_id:
                continue
            if requested_name is not None and requested_name != document.name:
                continue
            return document
        return None

    def scalars(self, statement):
        requested_user = statement.compile().params.get("user_id_1")
        documents = [
            document for document in self.documents
            if requested_user is None or requested_user == document.user_id
        ]
        return SimpleNamespace(all=lambda: documents)

    def add(self, record):
        self.added.append(record)
        self.document = record
        if record not in self.documents:
            self.documents.append(record)

    def delete(self, record):
        if self.document is record:
            self.document = None
        if record in self.documents:
            self.documents.remove(record)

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
            self.committed_state = {
                "status": self.document.status,
                "error_message": self.document.error_message,
                "total_chunks": self.document.total_chunks,
                "file_path": self.document.file_path,
            }

    def rollback(self):
        self.rollbacks += 1
        if self.document is not None and self.committed_state is not None:
            for name, value in self.committed_state.items():
                setattr(self.document, name, value)


class FakeEmbeddingService:
    def generate_embeddings(self, texts):
        return [[float(index), 1.0] for index, _ in enumerate(texts)]


class FakeVectorStore:
    def __init__(self):
        self.calls = []
        self.restores = []
        self.fail_restore = False
        self.fail_replace = False
        self.delete_calls = []
        self.documents = []
        self.list_calls = []

    def replace_document(self, chunks, embeddings, owner_id):
        self.calls.append((chunks, embeddings, owner_id))
        if self.fail_replace:
            raise RuntimeError("simulated internal replacement failure")
        return {"previous": "snapshot"}

    def restore_document(self, document_name, owner_id, snapshot):
        self.restores.append((document_name, owner_id, snapshot))
        if self.fail_restore:
            raise RuntimeError("simulated ChromaDB restoration failure")

    def delete_document(self, document_name, owner_id):
        self.delete_calls.append((document_name, owner_id))
        return 1 if owner_id == 731 else 0

    def list_documents(self, owner_id):
        self.list_calls.append(owner_id)
        return [
            document for document in self.documents
            if document.get("user_id", document.get("owner_id", owner_id)) == owner_id
        ]


@pytest.fixture
def upload_api(monkeypatch, tmp_path):
    database = FakeDatabase()
    vector_store = FakeVectorStore()
    previous_overrides = app.dependency_overrides.copy()

    def override_get_db():
        yield database

    monkeypatch.setattr(document_routes, "embedding_service", FakeEmbeddingService())
    monkeypatch.setattr(document_routes, "vector_store", vector_store)
    monkeypatch.setattr(
        document_routes.settings,
        "document_storage_dir",
        tmp_path / "permanent-documents",
    )
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=731)
    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            yield client, vector_store, database
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


def test_dashboard_uses_owned_database_statuses_and_vector_chunk_counts(upload_api):
    client, vector_store, database = upload_api
    now = datetime.now(timezone.utc)
    database.documents.extend([
        SimpleNamespace(
            id=1,
            user_id=731,
            name="ready.txt",
            status="completed",
            created_at=now - timedelta(hours=2),
        ),
        SimpleNamespace(
            id=2,
            user_id=731,
            name="failed.txt",
            status="failed",
            created_at=now - timedelta(hours=3),
        ),
        SimpleNamespace(
            id=3,
            user_id=999,
            name="private.txt",
            status="completed",
            created_at=now,
        ),
    ])
    vector_store.documents.extend([
        {
            "document_name": "ready.txt",
            "user_id": 731,
            "total_chunks": 3,
            "created_at": (now - timedelta(hours=2)).isoformat(),
        },
        {
            "document_name": "legacy.txt",
            "user_id": 731,
            "total_chunks": 2,
            "created_at": (now - timedelta(hours=1)).isoformat(),
        },
        {
            "document_name": "private.txt",
            "user_id": 999,
            "total_chunks": 50,
            "created_at": now.isoformat(),
        },
    ])

    response = client.get("/api/documents/dashboard")

    assert response.status_code == 200
    dashboard = response.json()
    assert dashboard["total_documents"] == 3
    assert dashboard["processed_documents"] == 2
    assert dashboard["knowledge_chunks"] == 5
    assert dashboard["recent_activity_count"] == 3
    assert [item["document_name"] for item in dashboard["recent_documents"]] == [
        "legacy.txt",
        "ready.txt",
        "failed.txt",
    ]
    assert dashboard["recent_activity"][-1]["status"] == "failed"
    assert all(
        item["document_name"] != "private.txt"
        for item in dashboard["recent_documents"] + dashboard["recent_activity"]
    )
    assert vector_store.list_calls == [731]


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
    original_path = Path(database.document.file_path)
    assert original_path.is_file()
    assert original_path.parent.name == "731"
    assert original_path.name != filename
    assert uuid.UUID(original_path.stem)
    assert original_path.suffix == Path(filename).suffix
    assert database.commits == 3
    assert database.document.status == "completed"
    assert database.status_history == ["pending", "processing", "completed"]

    status_response = client.get(f"/api/documents/{filename}/status")
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "completed"


@pytest.mark.parametrize("filename,media_type", [
    ("company_policy.pdf", "application/pdf"),
    (
        "company_policy.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    ("company_policy.txt", "text/plain"),
])
def test_original_documents_can_be_viewed_and_downloaded(upload_api, filename, media_type):
    client, _vector_store, _database = upload_api
    content = (SAMPLE_DOCUMENTS / filename).read_bytes()
    upload_response = client.post(
        "/api/documents/upload",
        files={"file": (filename, content, media_type)},
    )
    assert upload_response.status_code == 200

    view_response = client.get(f"/api/documents/{filename}/view")
    download_response = client.get(f"/api/documents/{filename}/download")

    assert view_response.status_code == 200
    assert download_response.status_code == 200
    if filename.endswith(".docx"):
        assert view_response.headers["content-type"].startswith("text/plain")
        assert b"COMPANY LEAVE POLICY" in view_response.content
    else:
        assert view_response.headers["content-type"].startswith(media_type)
        assert "inline" in view_response.headers["content-disposition"]
        assert view_response.content == content
    assert download_response.content == content
    assert "attachment" in download_response.headers["content-disposition"]
    assert filename in download_response.headers["content-disposition"]


def test_original_document_routes_enforce_user_ownership(upload_api):
    client, vector_store, database = upload_api
    filename = "company_policy.txt"
    content = (SAMPLE_DOCUMENTS / filename).read_bytes()
    client.post(
        "/api/documents/upload",
        files={"file": (filename, content, "text/plain")},
    )
    original_path = Path(database.document.file_path)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=732)

    assert client.get(f"/api/documents/{filename}/view").status_code == 404
    assert client.get(f"/api/documents/{filename}/download").status_code == 404
    assert client.delete(f"/api/documents/{filename}").status_code == 404
    assert original_path.is_file()
    assert vector_store.delete_calls == [(filename, 732)]


def test_original_document_routes_reject_paths_outside_user_storage(upload_api, tmp_path):
    client, _vector_store, database = upload_api
    filename = "company_policy.txt"
    content = (SAMPLE_DOCUMENTS / filename).read_bytes()
    client.post(
        "/api/documents/upload",
        files={"file": (filename, content, "text/plain")},
    )
    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("must not be served", encoding="utf-8")
    database.document.file_path = str(outside_file)

    response = client.get(f"/api/documents/{filename}/download")

    assert response.status_code == 404
    assert outside_file.read_text(encoding="utf-8") == "must not be served"


def test_reupload_replaces_original_file_without_leaving_orphans(upload_api):
    client, _vector_store, database = upload_api
    filename = "company_policy.txt"
    content = (SAMPLE_DOCUMENTS / filename).read_bytes()

    first_response = client.post(
        "/api/documents/upload",
        files={"file": (filename, content, "text/plain")},
    )
    assert first_response.status_code == 200
    first_path = Path(database.document.file_path)
    second_response = client.post(
        "/api/documents/upload",
        files={"file": (filename, content, "text/plain")},
    )
    assert second_response.status_code == 200
    second_path = Path(database.document.file_path)

    user_directory = Path(document_routes.settings.document_storage_dir) / "731"
    files = list(user_directory.iterdir())
    assert first_path != second_path
    assert not first_path.exists()
    assert len(files) == 1
    assert files[0] == second_path
    assert files[0].is_file()


def test_failed_reupload_keeps_previous_original_and_removes_staged_file(upload_api):
    client, vector_store, database = upload_api
    filename = "company_policy.txt"
    content = (SAMPLE_DOCUMENTS / filename).read_bytes()
    first_response = client.post(
        "/api/documents/upload",
        files={"file": (filename, content, "text/plain")},
    )
    assert first_response.status_code == 200
    previous_path = Path(database.document.file_path)
    vector_store.fail_replace = True

    failed_response = client.post(
        "/api/documents/upload",
        files={"file": (filename, content, "text/plain")},
    )

    assert failed_response.status_code == 500
    assert Path(database.document.file_path) == previous_path
    assert previous_path.is_file()
    assert list(previous_path.parent.iterdir()) == [previous_path]


def test_invalid_upload_does_not_leave_a_persisted_original(upload_api):
    client, _vector_store, _database = upload_api

    response = client.post(
        "/api/documents/upload",
        files={"file": ("invalid.txt", b"\x00", "text/plain")},
    )

    assert response.status_code == 415
    user_directory = Path(document_routes.settings.document_storage_dir) / "731"
    assert list(user_directory.iterdir()) == []


def test_delete_removes_original_file_and_document_record(upload_api):
    client, vector_store, database = upload_api
    filename = "company_policy.txt"
    content = (SAMPLE_DOCUMENTS / filename).read_bytes()
    client.post(
        "/api/documents/upload",
        files={"file": (filename, content, "text/plain")},
    )
    original_path = Path(database.document.file_path)

    response = client.delete(f"/api/documents/{filename}")

    assert response.status_code == 200
    assert not original_path.exists()
    assert database.document is None
    assert vector_store.delete_calls == [(filename, 731)]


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
