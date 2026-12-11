import logging
import tempfile

from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from pathlib import Path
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
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required.")

    document_name = file.filename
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

        allowed_extensions = {".pdf", ".docx", ".txt"}
        extension = Path(document_name).suffix.lower()
        if extension not in allowed_extensions:
            raise HTTPException(status_code=415, detail="Only PDF, DOCX and TXT are supported.")

        max_upload_size = settings.document_max_upload_size_bytes
        if file.size is not None and file.size > max_upload_size:
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds the maximum upload size of {max_upload_size} bytes.",
            )

        with tempfile.TemporaryDirectory() as temp_dir:
            file_path = Path(temp_dir) / f"uploaded{extension}"
            _write_upload_to_disk(file, file_path, max_upload_size)
            pages = load_document(str(file_path))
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
                    document.total_chunks = stored_count
                    document.status = DocumentStatus.COMPLETED.value
                    document.error_message = None

                db.flush()
                vector_snapshot = vector_store.replace_document(
                    chunks,
                    embeddings,
                    owner_id=current_user.id,
                )
                vector_updated = True
                db.commit()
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
    deleted_count = vector_store.delete_document(document_name, owner_id=current_user.id)
    if deleted_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    record = db.scalar(select(Document).where(
        Document.user_id == current_user.id,
        Document.name == document_name,
    ))
    if record is not None:
        db.delete(record)
        db.commit()

    return {
        "message": "Document deleted successfully.",
        "document_name": document_name,
        "deleted_count": deleted_count,
    }
