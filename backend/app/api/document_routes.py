from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session
import tempfile

from app.api.dependencies import get_current_user
from app.databases.database import get_db
from app.models.document import Document
from app.models.user import User
from app.services.document_loader import load_document
from app.services.text_splitter import split_document
from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStore

router = APIRouter(
    prefix="/api/documents",
    tags=["Documents"]
)

embedding_service = EmbeddingService()
vector_store = VectorStore()

@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_extensions = {".pdf", ".docx", ".txt"}
    try:
        if not file.filename:
            raise HTTPException(
                status_code=400,
                detail="Filename is required."
            )
        extension = Path(file.filename).suffix.lower()
        if extension not in allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail="Only PDF, DOCX and TXT are supported."
            )

        content = await file.read()
        if not content:
            raise HTTPException(
                status_code=400,
                detail="Uploaded file is empty."
            )

        with tempfile.TemporaryDirectory() as temp_dir:
            file_path = Path(temp_dir) / f"uploaded{extension}"
            file_path.write_bytes(content)
            pages = load_document(str(file_path))
            chunks = split_document(pages=pages, document_name=file.filename)

            if not chunks:
                raise HTTPException(
                    status_code=400,
                    detail="No text found in the document."
                )

            embeddings = embedding_service.generate_embeddings([chunk["text"] for chunk in chunks])
            stored_count = vector_store.add_documents(chunks, embeddings, owner_id=current_user.id)

        existing = db.scalar(select(Document).where(
            Document.user_id == current_user.id,
            Document.name == file.filename,
        ))
        if existing is None:
            db.add(Document(user_id=current_user.id, name=file.filename, total_chunks=stored_count))
        else:
            existing.total_chunks = stored_count
        db.commit()

        return {
            "message": "Document uploaded successfully.",
            "document_name": file.filename,
            "total_chunks": stored_count,
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Document processing failed."
        ) from exc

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