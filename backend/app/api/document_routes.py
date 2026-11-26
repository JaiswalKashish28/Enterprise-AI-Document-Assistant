from fastapi import APIRouter, UploadFile, File, HTTPException
from pathlib import Path 
import tempfile

from app.services.document_loader import load_document
from app.services.text_splitter import split_document
from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStore

router= APIRouter(
    prefix="/api/documents",
    tags=["Documents"]
)

embedding_service = EmbeddingService()
vector_store = VectorStore()

@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):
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
            chunks = split_document(pages= pages, document_name=file.filename)
            
            if not chunks:
                raise HTTPException(
                    status_code= 400,
                    detail="No text found in the document."
                )
            
            texts =[chunk["text"] for chunk in chunks]
            embeddings = embedding_service.generate_embeddings(texts)
            stored_count = vector_store.add_documents(chunks, embeddings)
        return {
            "message": "Document uploaded and proceed successfully.",
            "document_name": file.filename,
            "total_chunks": stored_count
        }

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Document processing failed: {str(exc)}"
        ) from exc

@router.get("/")
def list_uploaded_documents():
    """List all uploaded documents."""
    try:
        documents = vector_store.list_documents()
        return { "total_documents": len(documents), "documents": documents}

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to retrieve documents: {str(exc)}"
        )

@router.get("/{document_name}")
def get_document_details(document_name: str):
    """ Retrieve details of a specific document."""
    try:
        document = vector_store.get_document(document_name)
        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found."
            )
        return document
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to retrieve document: {str(exc)}"
        )

@router.delete("/{document_name}")
def delete_uploaded_document(document_name: str):
    """ Delete a document and its stored vectors."""
    try:
        deleted_count = vector_store.delete_document(document_name)
        if deleted_count == 0:
            raise HTTPException(
                status_code=404,
                detail="Document not found."
            )
        return {
            "message": "Document deleted succesfully.",
            "document_name": document_name,
            "deleted_count": deleted_count
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to delete document: {str(exc)}"
        )