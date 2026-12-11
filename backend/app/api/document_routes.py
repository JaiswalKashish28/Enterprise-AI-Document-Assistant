import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import settings
from app.databases.database import get_db
from app.models.document import Document, DocumentStatus
from app.models.user import User
from app.services.document_loader import (
    DocumentOCRError,
    DocumentValidationError,
    UnsupportedDocumentTypeError,
    load_document,
)
from app.services.text_splitter import split_document
from app.services.embedding_service import EmbeddingService
from app.services.vector_store import DocumentReplacementError, VectorStore

router = APIRouter(
    prefix="/api/documents",
    tags=["Documents"]
)

embedding_service = EmbeddingService()
vector_store = VectorStore()
logger = logging.getLogger(__name__)
_ALLOWED_DOCUMENT_EXTENSIONS = {".pdf", ".docx", ".txt"}
_DOCUMENT_MEDIA_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
}


def _safe_document_name(filename: str | None) -> str:
    if not filename:
        raise HTTPException(status_code=400, detail="Filename is required.")
    document_name = filename.replace("\\", "/").rsplit("/", 1)[-1]
    if (
        document_name in {"", ".", ".."}
        or len(document_name) > 255
        or any(ord(character) < 32 or ord(character) == 127 for character in document_name)
    ):
        raise HTTPException(status_code=400, detail="Filename is invalid.")
    return document_name


def _storage_root() -> Path:
    storage_root = Path(settings.document_storage_dir).expanduser()
    if not storage_root.is_absolute():
        storage_root = Path(__file__).resolve().parents[2] / storage_root
    return storage_root.resolve()


def _user_storage_directory(user_id: int, create: bool = False) -> Path:
    storage_root = _storage_root()
    user_directory = (storage_root / str(user_id)).resolve()
    if not user_directory.is_relative_to(storage_root):
        raise RuntimeError("Document storage path is outside the configured directory.")
    if create:
        user_directory.mkdir(parents=True, exist_ok=True)
        user_directory = user_directory.resolve()
        if not user_directory.is_relative_to(storage_root):
            raise RuntimeError("Document storage path is outside the configured directory.")
    return user_directory


def _stored_file_path(
    file_path: str | None,
    document_name: str,
    user_id: int,
    require_exists: bool = True,
) -> Path | None:
    if not file_path:
        return None

    user_directory = _user_storage_directory(user_id)
    resolved_path = Path(file_path).resolve()
    extension = Path(document_name).suffix.lower()
    if (
        resolved_path.parent != user_directory
        or extension not in _ALLOWED_DOCUMENT_EXTENSIONS
        or resolved_path.suffix.lower() != extension
    ):
        raise HTTPException(status_code=404, detail="Original document not found.")
    if require_exists and not resolved_path.is_file():
        raise HTTPException(status_code=404, detail="Original document not found.")
    return resolved_path


def _remove_stored_file(file_path: str | None, document_name: str, user_id: int) -> None:
    path = _stored_file_path(
        file_path,
        document_name,
        user_id,
        require_exists=False,
    )
    if path is not None and path.exists():
        path.unlink()


def _write_upload_to_disk(file: UploadFile, destination: Path, max_bytes: int) -> None:
    bytes_written = 0
    chunk_size = 64 * 1024
    with destination.open("wb") as output:
        while True:
            chunk = file.file.read(chunk_size)
            if not chunk:
                break
            bytes_written += len(chunk)
            if bytes_written > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"File exceeds the maximum upload size of {max_bytes} bytes.",
                )
            output.write(chunk)

    if bytes_written == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")


def _save_document_status(
    db: Session,
    user_id: int,
    document_name: str,
    status: str,
    error_message: str | None = None,
) -> Document:
    document = db.scalar(select(Document).where(
        Document.user_id == user_id,
        Document.name == document_name,
    ))
    if document is None:
        document = Document(
            user_id=user_id,
            name=document_name,
            total_chunks=0,
            status=status,
            error_message=error_message,
        )
        db.add(document)
    else:
        document.status = status
        document.error_message = error_message
    db.commit()
    return document


def _safe_processing_error(error: Exception) -> str:
    if isinstance(error, HTTPException):
        if error.status_code == 413:
            return "The document exceeds the configured upload size limit."
        if error.status_code == 415:
            return "The document type is unsupported or does not match its file contents."
        if error.status_code == 400:
            if error.detail == "Uploaded file is empty.":
                return "The uploaded file is empty."
            return "The uploaded document is invalid or unreadable."
        if "rollback was incomplete" in str(error.detail).lower():
            return "Replacement failed and the previous version could not be fully restored. Contact support."
        if "previous data was restored" in str(error.detail).lower():
            return "Replacement failed. The previous version was restored."
    if isinstance(error, UnsupportedDocumentTypeError):
        return "The document type is unsupported or does not match its file contents."
    if isinstance(error, DocumentOCRError):
        return "Azure OpenAI vision text extraction failed. Verify the configured deployment and try again."
    if isinstance(error, DocumentValidationError):
        return "The uploaded document is malformed or contains no extractable text."
    if isinstance(error, DocumentReplacementError):
        if "could not be restored" in str(error).lower():
            return "Replacement failed and the previous version could not be fully restored. Contact support."
        return "Replacement failed. The previous version was restored."
    return "Document processing failed. Please try again."


def _record_document_failure(
    db: Session,
    user_id: int,
    document_name: str,
    error: Exception,
) -> None:
    try:
        db.rollback()
        _save_document_status(
            db,
            user_id,
            document_name,
            DocumentStatus.FAILED.value,
            _safe_processing_error(error),
        )
    except Exception as status_error:
        db.rollback()
        logger.exception("Unable to persist the document processing failure status.")
        raise HTTPException(
            status_code=500,
            detail="Document processing failed and its status could not be saved.",
        ) from status_error


@router.post("/upload")
def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document_name = _safe_document_name(file.filename)
    staging_path = None
    stored_file_path = None
    replacement_committed = False
    previous_file_path = None
    try:
        _save_document_status(
            db,
            current_user.id,
            document_name,
            DocumentStatus.PENDING.value,
        )
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Unable to start document processing.") from exc

    try:
        processing_document = _save_document_status(
            db,
            current_user.id,
            document_name,
            DocumentStatus.PROCESSING.value,
        )

        extension = Path(document_name).suffix.lower()
        if extension not in _ALLOWED_DOCUMENT_EXTENSIONS:
            raise HTTPException(status_code=415, detail="Only PDF, DOCX and TXT are supported.")

        max_upload_size = settings.document_max_upload_size_bytes
        if file.size is not None and file.size > max_upload_size:
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds the maximum upload size of {max_upload_size} bytes.",
            )

        user_directory = _user_storage_directory(current_user.id, create=True)
        staging_path = user_directory / f".{uuid.uuid4().hex}.staging{extension}"
        stored_file_path = user_directory / f"{uuid.uuid4().hex}{extension}"
        _write_upload_to_disk(file, staging_path, max_upload_size)
        pages = load_document(str(staging_path))
        chunks = split_document(
            pages=pages,
            document_name=document_name,
            document_id=processing_document.id,
            user_id=current_user.id,
            filename=document_name,
            created_at=(
                processing_document.created_at.isoformat()
                if processing_document.created_at is not None
                else None
            ),
        )

        if not chunks:
            raise HTTPException(status_code=400, detail="No text found in the document.")

        embeddings = embedding_service.generate_embeddings([chunk["text"] for chunk in chunks])
        stored_count = len(chunks)
        vector_snapshot = None
        vector_updated = False

        try:
            document = db.scalar(select(Document).where(
                Document.user_id == current_user.id,
                Document.name == document_name,
            ))
            if document is None:
                document = Document(
                    user_id=current_user.id,
                    name=document_name,
                    total_chunks=stored_count,
                    status=DocumentStatus.COMPLETED.value,
                    error_message=None,
                )
                db.add(document)
            else:
                previous_file_path = document.file_path
                document.total_chunks = stored_count
                document.status = DocumentStatus.COMPLETED.value
                document.error_message = None

            os.replace(staging_path, stored_file_path)
            staging_path = None
            document.file_path = str(stored_file_path.resolve())
            db.flush()
            vector_snapshot = vector_store.replace_document(
                chunks,
                embeddings,
                owner_id=current_user.id,
            )
            vector_updated = True
            db.commit()
            replacement_committed = True
        except Exception as replacement_error:
            rollback_errors = []
            try:
                db.rollback()
            except Exception as rollback_error:
                rollback_errors.append(rollback_error)

            if vector_updated:
                try:
                    vector_store.restore_document(
                        document_name,
                        current_user.id,
                        vector_snapshot,
                    )
                except Exception as rollback_error:
                    rollback_errors.append(rollback_error)

            if rollback_errors:
                raise HTTPException(
                    status_code=500,
                    detail=(
                        "Document replacement failed and rollback was incomplete; "
                        "database and vector consistency may be uncertain."
                    ),
                ) from rollback_errors[0]
            if isinstance(replacement_error, DocumentReplacementError):
                raise HTTPException(status_code=500, detail=str(replacement_error)) from replacement_error
            raise HTTPException(
                status_code=500,
                detail="Document replacement failed; previous data was restored.",
            ) from replacement_error

        if previous_file_path and previous_file_path != str(stored_file_path.resolve()):
            try:
                _remove_stored_file(previous_file_path, document_name, current_user.id)
            except (OSError, HTTPException):
                logger.exception("Unable to remove the replaced original document file.")

        return {
            "message": "Document uploaded successfully.",
            "document_name": document_name,
            "total_chunks": stored_count,
        }
    except HTTPException as exc:
        _record_document_failure(db, current_user.id, document_name, exc)
        raise
    except UnsupportedDocumentTypeError as exc:
        _record_document_failure(db, current_user.id, document_name, exc)
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except DocumentOCRError as exc:
        _record_document_failure(db, current_user.id, document_name, exc)
        raise HTTPException(status_code=500, detail=_safe_processing_error(exc)) from exc
    except DocumentValidationError as exc:
        _record_document_failure(db, current_user.id, document_name, exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        _record_document_failure(db, current_user.id, document_name, exc)
        raise HTTPException(status_code=500, detail="Document processing failed.") from exc
    finally:
        for path in (staging_path, stored_file_path if not replacement_committed else None):
            if path is not None and path.exists():
                try:
                    path.unlink()
                except OSError:
                    logger.exception("Unable to clean up an uncommitted uploaded document file.")

@router.get("/")
def list_uploaded_documents(
    current_user: User = Depends(get_current_user),
):
    try:
        documents = vector_store.list_documents(owner_id=current_user.id)
        return {"total_documents": len(documents), "documents": documents}
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve documents."
        ) from exc


@router.get("/dashboard")
def get_documents_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        database_documents = db.scalars(
            select(Document).where(Document.user_id == current_user.id)
        ).all()
        vector_documents = vector_store.list_documents(owner_id=current_user.id)

        def as_utc(value):
            if isinstance(value, str):
                try:
                    value = datetime.fromisoformat(value)
                except ValueError:
                    return None
            if not isinstance(value, datetime):
                return None
            if value.tzinfo is None:
                return value.replace(tzinfo=timezone.utc)
            return value.astimezone(timezone.utc)

        vector_by_name = {
            item.get("document_name") or item.get("filename"): item
            for item in vector_documents
            if item.get("document_name") or item.get("filename")
        }
        documents_by_name = {}
        processed_names = set()

        for document in database_documents:
            vector_document = vector_by_name.get(document.name, {})
            created_at = as_utc(document.created_at)
            status = document.status
            documents_by_name[document.name] = {
                "document_name": document.name,
                "status": status,
                "created_at": created_at.isoformat() if created_at else None,
                "total_chunks": int(vector_document.get("total_chunks") or 0),
            }
            if status == DocumentStatus.COMPLETED.value:
                processed_names.add(document.name)

        for name, vector_document in vector_by_name.items():
            if name in documents_by_name:
                continue
            created_at = as_utc(vector_document.get("created_at"))
            documents_by_name[name] = {
                "document_name": name,
                "status": DocumentStatus.COMPLETED.value,
                "created_at": created_at.isoformat() if created_at else None,
                "total_chunks": int(vector_document.get("total_chunks") or 0),
            }
            processed_names.add(name)

        def sort_time(document):
            return as_utc(document["created_at"]) or datetime.min.replace(tzinfo=timezone.utc)

        ordered_documents = sorted(
            documents_by_name.values(),
            key=lambda item: (sort_time(item), item["document_name"].casefold()),
            reverse=True,
        )
        activity_cutoff = datetime.now(timezone.utc) - timedelta(days=7)
        recent_activity = [
            {
                "document_name": document["document_name"],
                "status": document["status"],
                "created_at": document["created_at"],
            }
            for document in ordered_documents[:5]
        ]

        return {
            "total_documents": len(documents_by_name),
            "processed_documents": len(processed_names),
            "knowledge_chunks": sum(
                int(document.get("total_chunks") or 0)
                for document in vector_by_name.values()
            ),
            "recent_activity_count": sum(
                1 for document in ordered_documents
                if (created_at := sort_time(document)) >= activity_cutoff
            ),
            "recent_activity": recent_activity,
            "recent_documents": ordered_documents[:5],
        }
    except Exception as exc:
        logger.exception("Unable to retrieve document dashboard data.")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve document dashboard data.",
        ) from exc


@router.get("/{document_name}/status")
def get_document_processing_status(
    document_name: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document = db.scalar(select(Document).where(
        Document.user_id == current_user.id,
        Document.name == document_name,
    ))
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    return {
        "document_name": document.name,
        "status": document.status,
        "error_message": document.error_message,
        "total_chunks": document.total_chunks,
    }


def _get_owned_original(
    document_name: str,
    user_id: int,
    db: Session,
) -> tuple[Document, Path]:
    document = db.scalar(select(Document).where(
        Document.user_id == user_id,
        Document.name == document_name,
    ))
    if document is None:
        raise HTTPException(status_code=404, detail="Original document not found.")
    path = _stored_file_path(document.file_path, document.name, user_id)
    if path is None:
        raise HTTPException(status_code=404, detail="Original document not found.")
    return document, path


@router.get("/{document_name}/view")
def view_original_document(
    document_name: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document, path = _get_owned_original(document_name, current_user.id, db)
    extension = Path(document.name).suffix.lower()
    if extension == ".docx":
        try:
            pages = load_document(str(path))
        except DocumentValidationError as exc:
            raise HTTPException(
                status_code=500,
                detail="Stored document preview could not be generated.",
            ) from exc
        return PlainTextResponse("\n\n".join(page["text"] for page in pages))

    return FileResponse(
        path,
        filename=document.name,
        media_type=_DOCUMENT_MEDIA_TYPES[extension],
        content_disposition_type="inline",
    )


@router.get("/{document_name}/download")
def download_original_document(
    document_name: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document, path = _get_owned_original(document_name, current_user.id, db)
    extension = Path(document.name).suffix.lower()
    return FileResponse(
        path,
        filename=document.name,
        media_type=_DOCUMENT_MEDIA_TYPES[extension],
        content_disposition_type="attachment",
    )


@router.get("/{document_name}")
def get_document_details(
    document_name: str,
    current_user: User = Depends(get_current_user),
):
    document = vector_store.get_document(document_name, owner_id=current_user.id)
    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )
    return document

@router.delete("/{document_name}")
def delete_uploaded_document(
    document_name: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.scalar(select(Document).where(
        Document.user_id == current_user.id,
        Document.name == document_name,
    ))
    original_path = (
        _stored_file_path(
            record.file_path,
            record.name,
            current_user.id,
            require_exists=False,
        )
        if record is not None
        else None
    )
    deleted_count = vector_store.delete_document(document_name, owner_id=current_user.id)
    if deleted_count == 0 and record is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    if record is not None:
        db.delete(record)
        db.commit()
    if original_path is not None and original_path.exists():
        try:
            original_path.unlink()
        except OSError as exc:
            logger.exception("Unable to remove the deleted original document file.")
            raise HTTPException(
                status_code=500,
                detail="Document was deleted but its original file could not be removed.",
            ) from exc

    return {
        "message": "Document deleted successfully.",
        "document_name": document_name,
        "deleted_count": deleted_count,
    }
